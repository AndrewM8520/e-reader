"""Read, simplify and write EPUB files.

The reader runs on an ESP32-S3, so every book is rewritten into a small, predictable
subset before it is synced:

- publisher CSS, fonts, scripts and anything else the reader can't use are dropped
- chapters keep only a handful of tags (paragraphs, headings, emphasis, lists, images)
  and lose every attribute except an image's src/alt
- images become 1-bit dithered PNGs (or greyscale baseline JPEGs) that fit the 680x920 screen
- the OPF is regenerated, keeping the original file paths so the table of contents still points at
  the right chapters (links inside the text are dropped)
"""

from __future__ import annotations

import html.entities
import io
import posixpath
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from lxml import etree
from lxml import html as lxml_html
from PIL import Image

NS = {
    "c": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "xhtml": "http://www.w3.org/1999/xhtml",
    "svg": "http://www.w3.org/2000/svg",
    "xlink": "http://www.w3.org/1999/xlink",
}

XHTML_TYPES = {"application/xhtml+xml", "text/html"}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/bmp"}
NCX_TYPE = "application/x-dtbncx+xml"

# Tags kept as they are. Everything else is unwrapped (children kept) or dropped.
KEEP_TAGS = {
    "p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "ul", "ol", "li",
    "hr", "br", "img", "em", "i", "strong", "b", "sup", "sub", "pre",
}
DROP_TAGS = {"script", "style", "link", "meta", "head", "title", "noscript", "iframe",
             "object", "embed", "video", "audio", "form", "input", "button", "math"}
BLOCK_CONTAINERS = {"div", "section", "article", "aside", "header", "footer", "main",
                    "figure", "figcaption", "nav", "body", "table", "tr", "td", "th",
                    "tbody", "thead", "dl", "dt", "dd"}
BLOCK_TAGS = KEEP_TAGS - {"em", "i", "strong", "b", "sup", "sub", "br", "img"} | BLOCK_CONTAINERS

XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}

MAX_TOTAL_UNCOMPRESSED = 500 * 1024 * 1024  # refuse zip bombs
COVER_SIZE = (120, 180)


class EpubError(Exception):
    """The file isn't a usable EPUB."""


@dataclass
class ManifestItem:
    id: str
    href: str          # path inside the zip, already resolved against the OPF folder
    media_type: str
    properties: str = ""


@dataclass
class BookInfo:
    title: str
    author: str
    language: str = "en"
    identifier: str = ""
    opf_path: str = ""
    manifest: dict[str, ManifestItem] = field(default_factory=dict)
    spine: list[str] = field(default_factory=list)
    cover_id: str | None = None
    toc_id: str | None = None


@dataclass
class SimplifyResult:
    title: str
    author: str
    cover_jpeg: bytes | None   # greyscale, for the web page
    chapters: int
    images: int
    cover_bw: bytes | None = None  # 1-bit dithered PNG, for the reader's library screen


# ---------------------------------------------------------------- reading

def _safe_name(name: str) -> str | None:
    """Normalise a zip member name; None if it tries to escape the archive."""
    if name.startswith("/") or "\\" in name:
        return None
    norm = posixpath.normpath(name)
    if norm.startswith("..") or norm == ".":
        return None
    return norm


def _resolve(base_dir: str, href: str) -> str:
    href = href.split("#", 1)[0]
    from urllib.parse import unquote
    return posixpath.normpath(posixpath.join(base_dir, unquote(href)))


def _relative(from_dir: str, target: str) -> str:
    return posixpath.relpath(target, from_dir or ".")


def open_zip(path: str) -> zipfile.ZipFile:
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise EpubError("Not a valid EPUB (bad zip file)") from exc
    total = sum(i.file_size for i in zf.infolist())
    if total > MAX_TOTAL_UNCOMPRESSED:
        zf.close()
        raise EpubError("EPUB is too large once unpacked")
    return zf


def read_info(zf: zipfile.ZipFile) -> BookInfo:
    try:
        container = etree.fromstring(zf.read("META-INF/container.xml"))
    except KeyError as exc:
        raise EpubError("Missing META-INF/container.xml") from exc
    rootfile = container.find(".//c:rootfile", NS)
    if rootfile is None:
        raise EpubError("container.xml has no rootfile")
    opf_path = _safe_name(rootfile.get("full-path", ""))
    if not opf_path:
        raise EpubError("Bad OPF path")
    try:
        opf = etree.fromstring(numeric_entities(zf.read(opf_path)), etree.XMLParser(recover=True))
    except KeyError as exc:
        raise EpubError(f"OPF file {opf_path} is missing") from exc
    opf_dir = posixpath.dirname(opf_path)

    def dc(tag: str) -> str:
        el = opf.find(f".//dc:{tag}", NS)
        return (el.text or "").strip() if el is not None and el.text else ""

    info = BookInfo(
        title=dc("title") or "Untitled",
        author=dc("creator") or "Unknown",
        language=dc("language") or "en",
        identifier=dc("identifier"),
        opf_path=opf_path,
    )
    for item in opf.findall(".//opf:manifest/opf:item", NS):
        href = item.get("href")
        iid = item.get("id")
        if not href or not iid:
            continue
        resolved = _safe_name(_resolve(opf_dir, href))
        if not resolved:
            continue
        info.manifest[iid] = ManifestItem(iid, resolved, item.get("media-type", ""),
                                          item.get("properties", ""))
    spine = opf.find(".//opf:spine", NS)
    if spine is not None:
        info.toc_id = spine.get("toc")
        info.spine = [ref.get("idref") for ref in spine.findall("opf:itemref", NS)
                      if ref.get("idref") in info.manifest]
    # cover: EPUB3 properties, then EPUB2 <meta name="cover">
    for item in info.manifest.values():
        if "cover-image" in item.properties.split():
            info.cover_id = item.id
    if info.cover_id is None:
        meta = opf.find(".//opf:metadata/opf:meta[@name='cover']", NS)
        if meta is not None and meta.get("content") in info.manifest:
            info.cover_id = meta.get("content")
    if not info.spine:
        raise EpubError("EPUB has no readable chapters")
    return info


# ---------------------------------------------------------------- cleaning

def numeric_entities(data: bytes) -> bytes:
    """Turn named entities (&nbsp;, &mdash;) into numeric ones (&#160;, &#8212;).

    XML itself only knows amp, lt, gt, quot and apos. The rest come from the XHTML DTD, which isn't
    loaded, so without this they are lost or end up undefined in the output.
    """
    def numeric(m: re.Match) -> bytes:
        name = m.group(1).decode()
        chars = None if name in XML_ENTITIES else html.entities.html5.get(name + ";")
        return "".join(f"&#{ord(c)};" for c in chars).encode() if chars else m.group(0)
    return re.sub(rb"&([A-Za-z][A-Za-z0-9]*);", numeric, data)


def _parse_chapter(data: bytes) -> etree._Element:
    """Parse XHTML leniently; fall back to the HTML parser for broken markup."""
    data = numeric_entities(data)
    try:
        root = etree.fromstring(data, etree.XMLParser(recover=True, resolve_entities=False,
                                                      no_network=True, huge_tree=False))
        if root is not None:
            return root
    except etree.XMLSyntaxError:
        pass
    return lxml_html.document_fromstring(data)


def _local(tag) -> str:
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1].lower()


def _has_block_child(el) -> bool:
    return any(_local(c.tag) in BLOCK_TAGS for c in el)


def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag and _local(el.tag) not in ("svg", "image"):
            el.tag = _local(el.tag)
    etree.cleanup_namespaces(root)


def clean_body(root, image_map: dict[str, str], chapter_dir: str) -> etree._Element:
    """Return a new <body> holding only the tags the reader understands.

    image_map maps an original image path (resolved, inside the zip) to its new path.
    Images not in the map are removed.
    """
    body = None
    for el in root.iter():
        if _local(el.tag) == "body":
            body = el
            break
    if body is None:
        body = root

    # svg-wrapped cover images: <svg><image xlink:href="..."/></svg> -> <img src>
    for svg in [e for e in body.iter() if _local(e.tag) == "svg"]:
        img_el = next((e for e in svg.iter() if _local(e.tag) == "image"), None)
        href = None
        if img_el is not None:
            href = img_el.get(f"{{{NS['xlink']}}}href") or img_el.get("href")
        if href:
            new = etree.Element("img", src=href)
            new.tail = svg.tail
            svg.getparent().replace(svg, new)
        else:
            _drop(svg)

    _strip_ns(body)

    # an Entity left here is one the book defined itself; the new chapter has no definition for it
    for node in list(body.iter(etree.Comment, etree.ProcessingInstruction, etree.Entity)):
        _drop(node)

    for el in list(body.iter()):
        if el is not body and _local(el.tag) in DROP_TAGS:
            _drop(el)

    # bottom-up so children are settled before their parents decide
    for el in reversed(list(body.iter())):
        if el is body or not isinstance(el.tag, str):
            continue
        tag = _local(el.tag)
        if tag == "img":
            src = el.get("src", "")
            resolved = _resolve(chapter_dir, src) if src else ""
            new_path = image_map.get(resolved)
            if not new_path:
                _drop(el)
                continue
            alt = el.get("alt", "")
            el.attrib.clear()
            el.set("src", _relative(chapter_dir, new_path))
            el.set("alt", alt)
            continue
        if tag in KEEP_TAGS:
            el.attrib.clear()
            continue
        if tag in BLOCK_CONTAINERS and (el.text or "").strip() and not _has_block_child(el):
            el.tag = "p"
            el.attrib.clear()
            continue
        _unwrap(el)

    # empty paragraphs/headings add nothing on a small screen
    for el in list(body.iter()):
        if _local(el.tag) in {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "blockquote"} \
                and not "".join(el.itertext()).strip() and el.find(".//img") is None:
            _drop(el)
    body.attrib.clear()
    return body


def _drop(el):
    parent = el.getparent()
    if parent is None:
        return
    tail = el.tail
    if tail:
        prev = el.getprevious()
        if prev is not None:
            prev.tail = (prev.tail or "") + tail
        else:
            parent.text = (parent.text or "") + tail
    parent.remove(el)


def _unwrap(el):
    parent = el.getparent()
    if parent is None:
        return
    idx = parent.index(el)
    prev = el.getprevious()
    text = el.text or ""
    if text:
        if prev is not None:
            prev.tail = (prev.tail or "") + text
        else:
            parent.text = (parent.text or "") + text
    children = list(el)
    for i, child in enumerate(children):
        parent.insert(idx + i, child)
    tail = el.tail or ""
    if tail:
        if children:
            children[-1].tail = (children[-1].tail or "") + tail
        else:
            prev = parent[idx - 1] if idx > 0 else None
            if prev is not None:
                prev.tail = (prev.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail
    parent.remove(el)


def chapter_xhtml(title: str, body: etree._Element, lang: str = "en") -> bytes:
    inner = (escape(body.text) if body.text else "") + "".join(
        etree.tostring(child, encoding="unicode", method="xml") for child in body)
    # children inherit the default namespace from <html>; repeating it on every tag is noise
    inner = inner.replace(' xmlns="http://www.w3.org/1999/xhtml"', "")
    # leftover prefixed declarations (xmlns:epub etc.) — no element uses them after cleaning
    inner = re.sub(r' xmlns:[A-Za-z0-9_-]+="[^"]*"', "", inner)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{escape(lang)}">'
        f'<head><title>{escape(title)}</title></head>'
        f'<body>{inner}</body></html>'
    ).encode("utf-8")


# ---------------------------------------------------------------- images

def _load_grey(data: bytes, max_w: int, max_h: int) -> Image.Image:
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
            bg.alpha_composite(im)
            im = bg
        im = im.convert("L")
        im.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        return im


def to_reader_jpeg(data: bytes, max_w: int, max_h: int, quality: int = 80) -> bytes:
    """Greyscale, fit inside max_w x max_h, baseline JPEG (ESP32 decoders dislike progressive)."""
    out = io.BytesIO()
    _load_grey(data, max_w, max_h).save(out, "JPEG", quality=quality, progressive=False,
                                         optimize=True)
    return out.getvalue()


def to_reader_bw_png(data: bytes, max_w: int, max_h: int) -> bytes:
    """1-bit Floyd-Steinberg dithered PNG for black-and-white panels. Dithering on the NAS
    means the ESP32 only copies bits to the screen."""
    out = io.BytesIO()
    _load_grey(data, max_w, max_h).convert("1").save(out, "PNG", optimize=True)
    return out.getvalue()


IMAGE_MODES = {
    # mode: (converter, extension, media type)
    "bw": (to_reader_bw_png, ".png", "image/png"),
    "gray": (to_reader_jpeg, ".jpg", "image/jpeg"),
}


# ---------------------------------------------------------------- writing

CONTAINER_XML = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
    '<rootfiles><rootfile full-path="{opf}" media-type="application/oebps-package+xml"/>'
    '</rootfiles></container>'
)


def build_opf(info: BookInfo, items: list[ManifestItem], spine: list[str],
              cover_id: str | None, toc_id: str | None) -> bytes:
    opf_dir = posixpath.dirname(info.opf_path)
    ident = info.identifier or f"urn:uuid:{uuid.uuid4()}"
    manifest = []
    for it in items:
        props = f' properties="{escape(it.properties)}"' if it.properties else ""
        href = escape(_relative(opf_dir, it.href), {'"': "&quot;"})
        manifest.append(f'<item id="{escape(it.id)}" href="{href}" '
                        f'media-type="{escape(it.media_type)}"{props}/>')
    cover_meta = f'<meta name="cover" content="{escape(cover_id)}"/>' if cover_id else ""
    toc_attr = f' toc="{escape(toc_id)}"' if toc_id else ""
    spine_xml = "".join(f'<itemref idref="{escape(i)}"/>' for i in spine)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">'
        '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        f'<dc:identifier id="bookid">{escape(ident)}</dc:identifier>'
        f'<dc:title>{escape(info.title)}</dc:title>'
        f'<dc:creator>{escape(info.author)}</dc:creator>'
        f'<dc:language>{escape(info.language)}</dc:language>'
        f'{cover_meta}</metadata>'
        f'<manifest>{"".join(manifest)}</manifest>'
        f'<spine{toc_attr}>{spine_xml}</spine></package>'
    ).encode("utf-8")


def write_epub(dst: str, files: dict[str, bytes], opf_path: str) -> None:
    """Write files into an EPUB zip. mimetype goes first and uncompressed, as the spec needs."""
    with zipfile.ZipFile(dst, "w") as zf:
        zf.writestr(zipfile.ZipInfo("mimetype"), b"application/epub+zip",
                    compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/container.xml", CONTAINER_XML.format(opf=opf_path),
                    compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            zf.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)


# ---------------------------------------------------------------- the pipeline

def simplify_epub(src: str, dst: str, max_w: int = 680, max_h: int = 920,
                  image_mode: str = "bw") -> SimplifyResult:
    convert_image, image_ext, image_type = IMAGE_MODES[image_mode]
    with open_zip(src) as zf:
        info = read_info(zf)
        names = {n for n in (_safe_name(i) for i in zf.namelist()) if n}

        def read(path: str) -> bytes | None:
            return zf.read(path) if path in names else None

        # 1. images
        image_map: dict[str, str] = {}
        new_items: list[ManifestItem] = []
        files: dict[str, bytes] = {}
        cover_jpeg: bytes | None = None
        for item in info.manifest.values():
            if item.media_type not in IMAGE_TYPES:
                continue
            data = read(item.href)
            if data is None:
                continue
            try:
                converted = convert_image(data, max_w, max_h)
            except Exception:  # unreadable image: leave it out, keep the book
                continue
            new_href = posixpath.splitext(item.href)[0] + image_ext
            if new_href in files:  # e.g. both fig.png and fig.gif in the source
                new_href = posixpath.splitext(item.href)[0] + f"-{item.id}{image_ext}"
            image_map[item.href] = new_href
            files[new_href] = converted
            new_items.append(ManifestItem(item.id, new_href, image_type,
                                          "cover-image" if item.id == info.cover_id else ""))
            if item.id == info.cover_id:
                cover_jpeg = data

        # 2. chapters
        spine: list[str] = []
        chapters = 0
        first_image: str | None = None
        for idref in info.spine:
            item = info.manifest[idref]
            if item.media_type not in XHTML_TYPES:
                continue
            data = read(item.href)
            if data is None:
                continue
            chapter_dir = posixpath.dirname(item.href)
            body = clean_body(_parse_chapter(data), image_map, chapter_dir)
            if first_image is None:
                img = body.find(".//img")
                if img is not None:
                    first_image = _resolve(chapter_dir, img.get("src"))
            files[item.href] = chapter_xhtml(info.title, body, info.language)
            new_items.append(ManifestItem(item.id, item.href, "application/xhtml+xml"))
            spine.append(item.id)
            chapters += 1
        if not chapters:
            raise EpubError("No chapters could be read")

        # 3. navigation: keep the EPUB2 NCX and the EPUB3 nav, links included. A nav that is also a
        # page of the book was cleaned above and lost its links, so the original goes in beside it.
        toc_id = None
        if info.toc_id and info.toc_id in info.manifest:
            ncx = info.manifest[info.toc_id]
            data = read(ncx.href)
            if data is not None:
                files[ncx.href] = numeric_entities(data)
                new_items.append(ManifestItem(ncx.id, ncx.href, NCX_TYPE))
                toc_id = ncx.id
        for item in info.manifest.values():
            if "nav" in item.properties.split():
                data = read(item.href)
                if data is not None:
                    nav_id, nav_href = item.id, item.href
                    while nav_id in spine or nav_href in files:
                        stem, ext = posixpath.splitext(nav_href)
                        nav_id, nav_href = f"{nav_id}-toc", f"{stem}-toc{ext}"
                    files[nav_href] = numeric_entities(data)
                    new_items.append(ManifestItem(nav_id, nav_href, "application/xhtml+xml", "nav"))

        # 4. cover fallback: the first image in the book. The chapters already point at the
        # converted file (pic.jpg became pic.png in bw mode), so map back to the original.
        original_of = {new: old for old, new in image_map.items()}
        if cover_jpeg is None and first_image in original_of:
            cover_jpeg = read(original_of[first_image])
        cover_id = next((i.id for i in new_items if "cover-image" in i.properties), None)

        files[info.opf_path] = build_opf(info, new_items, spine, cover_id, toc_id)
        write_epub(dst, files, info.opf_path)

    cover = to_reader_jpeg(cover_jpeg, *COVER_SIZE) if cover_jpeg else None
    cover_bw = to_reader_bw_png(cover_jpeg, *COVER_SIZE) if cover_jpeg else None
    return SimplifyResult(info.title, info.author, cover, chapters, len(image_map), cover_bw)


BLOCK_KINDS = {"h1", "h2", "h3", "p", "em_p", "small"}


def blocks_to_epub(dst: str, title: str, author: str,
                   chapters: list[tuple[str, list[tuple[str, str]]]], lang: str = "en",
                   identifier: str = "") -> None:
    """Build an EPUB from (chapter title, [(kind, text), ...]) lists.

    kinds: h1, h2, h3, p, em_p (an italic paragraph), small (a paragraph in <small>).
    Text is always escaped, so it's safe for anything fetched from the web.
    """
    opf_path = "OEBPS/content.opf"
    info = BookInfo(title=title, author=author or "Unknown", language=lang,
                    identifier=identifier, opf_path=opf_path)
    items, spine, files = [], [], {}
    for n, (chapter_title, blocks) in enumerate(chapters, start=1):
        body = etree.Element("body")
        for kind, text in blocks:
            text = (text or "").strip()
            if not text or kind not in BLOCK_KINDS:
                continue
            if kind == "em_p":
                el = etree.SubElement(etree.SubElement(body, "p"), "em")
            elif kind == "small":
                el = etree.SubElement(etree.SubElement(body, "p"), "small")
            else:
                el = etree.SubElement(body, kind)
            el.text = text
        item = ManifestItem(f"ch{n}", f"OEBPS/chapter{n}.xhtml", "application/xhtml+xml")
        files[item.href] = chapter_xhtml(chapter_title, body, lang)
        items.append(item)
        spine.append(item.id)
    files[opf_path] = build_opf(info, items, spine, None, None)
    write_epub(dst, files, opf_path)


def text_to_epub(dst: str, title: str, author: str, paragraphs: list[str],
                 lang: str = "en") -> None:
    """Build a one-chapter EPUB from plain paragraphs (used for web articles)."""
    blocks = [("h1", title)] + [("p", p) for p in paragraphs]
    blocks_to_epub(dst, title, author, [(title, blocks)], lang)
