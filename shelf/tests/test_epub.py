import io
import zipfile

import pytest
from lxml import etree
from PIL import Image

from app import epub
from tests.conftest import make_messy_epub


def _members(path):
    with zipfile.ZipFile(path) as zf:
        return {i.filename: i for i in zf.infolist()}, {n: zf.read(n) for n in zf.namelist()}


def test_output_is_a_valid_epub_container(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out))
    infos, _ = _members(out)
    first = next(iter(infos.values()))
    assert first.filename == "mimetype"
    assert first.compress_type == zipfile.ZIP_STORED
    assert "META-INF/container.xml" in infos


def test_metadata_and_counts(messy_epub, tmp_path):
    res = epub.simplify_epub(messy_epub, str(tmp_path / "out.epub"))
    assert res.title == "The Test Book"
    assert res.author == "A. Writer"
    assert res.chapters == 2
    assert res.images == 2


def test_css_fonts_and_scripts_are_gone(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out))
    infos, data = _members(out)
    assert not any(n.endswith((".css", ".otf")) for n in infos)
    ch1 = data["OEBPS/text/ch1.xhtml"].decode()
    for banned in ("<style", "<script", "<link", "class=", "style=", "<span", "<a ", "<div",
                   "evil()", "alert("):
        assert banned not in ch1, banned


def test_text_and_structure_survive(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out))
    _, data = _members(out)
    root = etree.fromstring(data["OEBPS/text/ch1.xhtml"])
    ns = {"x": "http://www.w3.org/1999/xhtml"}
    assert root.find(".//x:h1", ns) is not None
    assert "".join(root.find(".//x:h1", ns).itertext()) == "Chapter One"
    paras = ["".join(p.itertext()) for p in root.findall(".//x:p", ns)]
    assert "It was a dark night." in paras
    assert "Second paragraph here." in paras
    assert root.find(".//x:em", ns).text == "dark"
    # the whitespace-only paragraph is dropped
    assert all(p.strip() for p in paras if not p.startswith("Missing"))


def test_images_become_dithered_1bit_pngs_by_default(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out), max_w=680, max_h=920)
    _, data = _members(out)
    img = Image.open(io.BytesIO(data["OEBPS/images/fig1.png"]))
    assert img.format == "PNG"
    assert img.mode == "1"
    assert img.width <= 680 and img.height <= 920
    ch1 = data["OEBPS/text/ch1.xhtml"].decode()
    assert 'src="../images/fig1.png"' in ch1
    assert 'alt="A figure"' in ch1
    assert "nope.png" not in ch1  # missing image removed
    opf = data["OEBPS/content.opf"].decode()
    assert 'href="images/fig1.png" media-type="image/png"' in opf


def test_gray_mode_gives_small_baseline_jpegs(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out), max_w=540, max_h=960, image_mode="gray")
    _, data = _members(out)
    img = Image.open(io.BytesIO(data["OEBPS/images/fig1.jpg"]))
    assert img.format == "JPEG"
    assert img.mode == "L"
    assert img.width <= 540 and img.height <= 960
    assert "progressive" not in img.info
    assert 'src="../images/fig1.jpg"' in data["OEBPS/text/ch1.xhtml"].decode()


def test_bw_cover_thumbnail_returned(messy_epub, tmp_path):
    res = epub.simplify_epub(messy_epub, str(tmp_path / "out.epub"))
    thumb = Image.open(io.BytesIO(res.cover_bw))
    assert thumb.mode == "1"
    assert thumb.width <= 120 and thumb.height <= 180


def test_blocks_to_epub_escapes_and_structures(tmp_path):
    out = tmp_path / "b.epub"
    epub.blocks_to_epub(str(out), "T", "A", [
        ("One", [("h1", "Big <news>"), ("p", "A & B"), ("em_p", "why"), ("small", "src"),
                 ("script", "alert(1)"), ("p", "   ")]),
        ("Two", [("h2", "Second")]),
    ])
    _, data = _members(out)
    ch1 = data["OEBPS/chapter1.xhtml"].decode()
    assert "<h1>Big &lt;news&gt;</h1>" in ch1
    assert "<p>A &amp; B</p>" in ch1
    assert "<p><em>why</em></p>" in ch1 and "<p><small>src</small></p>" in ch1
    assert "alert" not in ch1 and ch1.count("<p>") == 3
    res = epub.simplify_epub(str(out), str(tmp_path / "again.epub"))
    assert res.chapters == 2


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_no_namespace_declarations_left_on_chapter_tags(tmp_path):
    # Gutenberg EPUB3s declare xmlns:epub on <html>; it used to leak onto every <p>
    src = make_messy_epub(tmp_path / "ns.epub")
    with zipfile.ZipFile(src, "a") as zf:
        zf.writestr("OEBPS/text/ch1.xhtml", (
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
            '<body><section epub:type="chapter"><p>One</p><p>Two</p></section></body></html>'))
    out = tmp_path / "out.epub"
    epub.simplify_epub(src, str(out))
    _, data = _members(out)
    body = data["OEBPS/text/ch1.xhtml"].decode().split("<body>", 1)[1]
    assert "xmlns" not in body
    assert "<p>One</p><p>Two</p>" in body


def test_svg_wrapped_cover_page_becomes_plain_img(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out))
    _, data = _members(out)
    cover = data["OEBPS/text/cover.xhtml"].decode()
    assert "<svg" not in cover
    assert 'src="../images/cover.png"' in cover


def test_cover_thumbnail_returned(messy_epub, tmp_path):
    res = epub.simplify_epub(messy_epub, str(tmp_path / "out.epub"))
    thumb = Image.open(io.BytesIO(res.cover_jpeg))
    assert thumb.mode == "L"
    assert thumb.width <= 120 and thumb.height <= 180


def test_opf_lists_only_what_exists(messy_epub, tmp_path):
    out = tmp_path / "out.epub"
    epub.simplify_epub(messy_epub, str(out))
    infos, data = _members(out)
    opf = etree.fromstring(data["OEBPS/content.opf"])
    ns = {"o": "http://www.idpf.org/2007/opf"}
    for item in opf.findall(".//o:item", ns):
        assert "OEBPS/" + item.get("href") in infos
    assert [r.get("idref") for r in opf.findall(".//o:itemref", ns)] == ["coverpage", "ch1"]
    assert opf.find(".//o:spine", ns).get("toc") == "ncx"


def test_simplified_book_can_be_simplified_again(messy_epub, tmp_path):
    once = tmp_path / "once.epub"
    twice = tmp_path / "twice.epub"
    epub.simplify_epub(messy_epub, str(once))
    res = epub.simplify_epub(str(once), str(twice))
    assert res.chapters == 2


def test_path_traversal_members_are_ignored(tmp_path):
    src = make_messy_epub(tmp_path / "evil.epub",
                          extra_members={"../../etc/evil.txt": b"x"})
    out = tmp_path / "out.epub"
    epub.simplify_epub(src, str(out))
    infos, _ = _members(out)
    assert not any(".." in n for n in infos)


def test_not_a_zip_raises_epub_error(tmp_path):
    bad = tmp_path / "bad.epub"
    bad.write_bytes(b"this is not a zip")
    with pytest.raises(epub.EpubError):
        epub.simplify_epub(str(bad), str(tmp_path / "o.epub"))


def test_zip_without_container_raises(tmp_path):
    bad = tmp_path / "bad.epub"
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("hello.txt", "hi")
    with pytest.raises(epub.EpubError):
        epub.simplify_epub(str(bad), str(tmp_path / "o.epub"))


def test_text_to_epub_round_trips(tmp_path):
    out = tmp_path / "article.epub"
    epub.text_to_epub(str(out), "An <Article>", "Someone", ["First para.", "", "Second & last."])
    res = epub.simplify_epub(str(out), str(tmp_path / "again.epub"))
    assert res.title == "An <Article>"
    _, data = _members(out)
    ch = data["OEBPS/chapter1.xhtml"].decode()
    assert "Second &amp; last." in ch
    assert ch.count("<p>") == 2


def _book_without_declared_cover(path, fmt, ext, media_type):
    img = io.BytesIO()
    Image.new("RGB", (300, 400), (200, 30, 30)).save(img, fmt)
    opf = f"""<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="2.0">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>T</dc:title></metadata>
<manifest><item id="pic" href="pic.{ext}" media-type="{media_type}"/>
<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/></manifest>
<spine><itemref idref="c1"/></spine></package>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml",
                    '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                    '<rootfiles><rootfile full-path="content.opf"/></rootfiles></container>')
        zf.writestr("content.opf", opf)
        zf.writestr("c1.xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Hi</p>'
                                f'<img src="pic.{ext}"/></body></html>')
        zf.writestr(f"pic.{ext}", img.getvalue())
    return str(path)


@pytest.mark.parametrize("fmt, ext, media_type", [("JPEG", "jpg", "image/jpeg"), ("PNG", "png", "image/png")])
@pytest.mark.parametrize("mode", ["bw", "gray"])
def test_first_image_is_the_cover_when_none_is_declared(tmp_path, fmt, ext, media_type, mode):
    # Most books are JPEG, and in "bw" mode their images are renamed to .png, so the fallback has
    # to follow the converted path back to the original file.
    src = _book_without_declared_cover(tmp_path / "b.epub", fmt, ext, media_type)
    res = epub.simplify_epub(src, str(tmp_path / "out.epub"), image_mode=mode)
    assert res.cover_jpeg is not None and res.cover_bw is not None


XHTML11 = ('<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
           '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">')


def _epub3(path, chapters, title="T"):
    """chapters: (id, manifest properties, file contents), all of them in the spine."""
    manifest = "".join(f'<item id="{i}" href="{i}.xhtml" media-type="application/xhtml+xml" '
                       f'properties="{props}"/>' for i, props, _ in chapters)
    spine = "".join(f'<itemref idref="{i}"/>' for i, _, _ in chapters)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml",
                    '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                    '<rootfiles><rootfile full-path="content.opf"/></rootfiles></container>')
        zf.writestr("content.opf", (
            '<package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{title}</dc:title></metadata>'
            f'<manifest>{manifest}</manifest><spine>{spine}</spine></package>'))
        for i, _, body in chapters:
            zf.writestr(f"{i}.xhtml", body)
    return str(path)


def _page(body, doctype=""):
    return f'{doctype}<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>'


@pytest.mark.parametrize("doctype", ["", "<!DOCTYPE html>", XHTML11])
def test_named_entities_become_characters(tmp_path, doctype):
    src = _epub3(tmp_path / "b.epub", title="Caf&eacute;", chapters=[
        ("c1", "", _page("<p>Wait&nbsp;here&mdash;it&rsquo;s 1 &lt; 2 &amp; fine</p>", doctype))])
    res = epub.simplify_epub(src, str(tmp_path / "out.epub"))
    _, data = _members(tmp_path / "out.epub")
    root = etree.fromstring(data["c1.xhtml"])  # strict: an undefined entity would raise
    assert "".join(root.find(".//{*}p").itertext()) == "Wait\u00a0here\u2014it\u2019s 1 < 2 & fine"
    assert res.title == "Caf\u00e9"


def test_entities_defined_by_the_book_do_not_break_the_chapter(tmp_path):
    src = _epub3(tmp_path / "b.epub", [
        ("c1", "", _page("<p>One &pub; two</p>", '<!DOCTYPE html [<!ENTITY pub "Press">]>'))])
    epub.simplify_epub(src, str(tmp_path / "out.epub"))
    _, data = _members(tmp_path / "out.epub")
    assert etree.fromstring(data["c1.xhtml"]).find(".//{*}p").text.startswith("One ")


def test_contents_page_in_the_spine_keeps_a_working_nav(tmp_path):
    nav = ('<nav epub:type="toc" xmlns:epub="http://www.idpf.org/2007/ops"><ol>'
           '<li><a href="c1.xhtml">One</a></li></ol></nav>')
    src = _epub3(tmp_path / "b.epub", [("nav", "nav", _page(nav)), ("c1", "", _page("<p>Hi</p>"))])
    once, twice = tmp_path / "once.epub", tmp_path / "twice.epub"
    epub.simplify_epub(src, str(once))
    epub.simplify_epub(str(once), str(twice))
    for out in (once, twice):
        _, data = _members(out)
        opf = etree.fromstring(data["content.opf"])
        navs = [i for i in opf.findall(".//{*}item") if i.get("properties") == "nav"]
        assert len(navs) == 1
        assert b'href="c1.xhtml"' in data[navs[0].get("href")]
        assert [r.get("idref") for r in opf.findall(".//{*}itemref")] == ["nav", "c1"]
        assert b"<a " not in data["nav.xhtml"]  # the page itself is still simplified
