import io
import zipfile

import pytest
from PIL import Image


def _png(w: int, h: int, colour=(200, 30, 30, 255)) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (w, h), colour).save(out, "PNG")
    return out.getvalue()


def make_messy_epub(path, *, title="The Test Book", author="A. Writer",
                    extra_members: dict[str, bytes] | None = None) -> str:
    """An EPUB the way publishers ship them: CSS, fonts, scripts, wrapper divs, inline styles,
    a big colour PNG cover referenced via <meta name="cover">, an SVG-wrapped cover page."""
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">isbn-123</dc:identifier>
    <dc:title>{title}</dc:title>
    <dc:creator>{author}</dc:creator>
    <dc:language>en</dc:language>
    <meta name="cover" content="cover-img"/>
  </metadata>
  <manifest>
    <item id="css" href="styles/book.css" media-type="text/css"/>
    <item id="font" href="fonts/Fancy.otf" media-type="application/vnd.ms-opentype"/>
    <item id="cover-img" href="images/cover.png" media-type="image/png"/>
    <item id="fig1" href="images/fig1.png" media-type="image/png"/>
    <item id="coverpage" href="text/cover.xhtml" media-type="application/xhtml+xml"/>
    <item id="ch1" href="text/ch1.xhtml" media-type="application/xhtml+xml"/>
    <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>
  </manifest>
  <spine toc="ncx">
    <itemref idref="coverpage"/>
    <itemref idref="ch1"/>
  </spine>
</package>"""
    cover_page = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Cover</title>
<link rel="stylesheet" href="../styles/book.css"/></head>
<body><div class="cover"><svg xmlns="http://www.w3.org/2000/svg"
 xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1200 1800">
<image width="1200" height="1800" xlink:href="../images/cover.png"/></svg></div></body></html>"""
    ch1 = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>One</title>
<style>p { color: red }</style><script>alert(1)</script></head>
<body class="x" style="margin:0">
<div class="chapter"><h1 class="ct" id="c1">Chapter <span class="num">One</span></h1>
<div class="para" style="text-indent:1em">It was a <em class="i">dark</em> night.</div>
<p class="noindent" style="font-family:Fancy">Second <a href="#c1">paragraph</a> here.</p>
<p>   </p>
<div class="fig"><img src="../images/fig1.png" alt="A figure" class="f" width="900"/></div>
<p>Missing image <img src="../images/nope.png"/> is removed.</p>
<script>evil()</script>
</div></body></html>"""
    ncx = """<?xml version="1.0" encoding="utf-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><navMap>
<navPoint id="n1" playOrder="1"><navLabel><text>One</text></navLabel>
<content src="text/ch1.xhtml"/></navPoint></navMap></ncx>"""
    container = """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
</rootfiles></container>"""
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("META-INF/container.xml", container)
        zf.writestr("OEBPS/content.opf", opf)
        zf.writestr("OEBPS/styles/book.css", "p { color: red }")
        zf.writestr("OEBPS/fonts/Fancy.otf", b"\x00" * 1000)
        zf.writestr("OEBPS/images/cover.png", _png(1200, 1800))
        zf.writestr("OEBPS/images/fig1.png", _png(1600, 400, (10, 120, 200, 255)))
        zf.writestr("OEBPS/text/cover.xhtml", cover_page)
        zf.writestr("OEBPS/text/ch1.xhtml", ch1)
        zf.writestr("OEBPS/toc.ncx", ncx)
        for name, data in (extra_members or {}).items():
            zf.writestr(name, data)
    return str(path)


@pytest.fixture
def messy_epub(tmp_path):
    return make_messy_epub(tmp_path / "messy.epub")
