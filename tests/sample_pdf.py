"""
sample_pdf.py - produce the test PDF for the read-aloud text

A short script in the layout of a structured non-fiction text: cover page,
table of contents, header with page number,
chapters, footnote, list, a paragraph across the page break, table and
bibliography. The text is made up and contains the cases that the read-aloud
text should rewrite, leave out or join.

The PDF is created anew on every test run, so that the content stays readable in the repo.
PyMuPDF is pinned in requirements.txt; the same version sets the text the same way.

Usage:
    .venv/bin/python tests/sample_pdf.py target.pdf
"""

import sys
from pathlib import Path

import fitz

WIDTH, HEIGHT = fitz.paper_size("a4")
LEFT, RIGHT = 70, WIDTH - 70
TEXT_AREA = fitz.Rect(LEFT, 90, RIGHT, 700)

CSS = """
* { font-family: sans-serif; font-size: 11pt; line-height: 1.4; }
h1 { font-size: 15pt; font-weight: bold; margin: 0 0 8pt 0; }
h2 { font-size: 13pt; font-weight: bold; margin: 12pt 0 8pt 0; }
p, li { margin: 0 0 12pt 0; }
ul { margin: 0 0 12pt 0; }
table { border-collapse: collapse; margin: 0 0 12pt 0; }
td, th { border: 1px solid black; padding: 3pt; text-align: left; }
.title { font-size: 22pt; font-weight: bold; margin-bottom: 16pt; }
"""

COVER = """
<p class="title">Sample Script Media Archive</p>
<p>Working notes for the narration team</p>
<p>Status: 2026-10-01</p>
"""

CONTENTS = """
<h1>Contents</h1>
<p>1 Introduction ................................................. 3</p>
<p>2 From Text to Audiobook ...................................... 3</p>
<p>Bibliography ................................................. 4</p>
"""

PAGE_3 = """
<h1>1 Introduction</h1>
<p>Since 2018-05-25 the media archive has collected talks and books from across
the EU.<sup>1</sup> Many exist only as text, e.g. as a transcript of a talk or
as a PDF of an out-of-print book. The booklet is meant for everyone on the
team.</p>
<h1>2 From Text to Audiobook</h1>
<h2>2.1 Choosing the Texts</h2>
<p>Under § 2 of the statutes in conjunction with No. 4 of the archive rules,
the so-called editorial board decides on the selection (cf. pp. 8-15). The
general meeting confirmed this on 3 October. The cut-off date is January 1st,
2027.</p>
<ul>
<li>Speakers get the text from the editors in advance, and</li>
<li>the editorial board listens to every recording.</li>
</ul>
<p>The notes from Part III of the guide apply to all texts that the archive
wants to publish as an audiobook</p>
"""

PAGE_4 = """
<p>or pass on to partners.</p>
<table>
<tr><th>Term</th><th>Explanation</th></tr>
<tr><td>Read-aloud text</td><td>Text prepared for reading aloud</td></tr>
<tr><td>Chunk</td><td>Section the AI voice reads in one go</td></tr>
</table>
<p>The principle of clarity applies throughout (“a script is written for the
ear, not for the eye”). For speakers/listeners the rules from Ch. 3 ff. also
apply; the LIBRIVOX collection shows how far this reaches.</p>
<h1>Bibliography</h1>
<p>Doe, Reading Aloud and Narrating, 3rd ed. 2025.</p>
"""


def _header(page: fitz.Page, number: int) -> None:
    page.insert_text((LEFT, 50), "Sample Script Media Archive", fontsize=9)
    page.insert_text((RIGHT - 10, 50), str(number), fontsize=9)


def _footnote(page: fitz.Page, text: str) -> None:
    page.insert_text((LEFT, 740), "_" * 20, fontsize=9)
    page.insert_text((LEFT, 756), text, fontsize=9)


def generate(target: Path) -> None:
    pdf = fitz.open()
    for number, html in enumerate([COVER, CONTENTS, PAGE_3, PAGE_4], start=1):
        page = pdf.new_page(width=WIDTH, height=HEIGHT)
        if number > 1:
            _header(page, number)
        page.insert_htmlbox(TEXT_AREA, html, css=CSS)
        if number == 3:
            _footnote(page, "1 See www.example.org/archive and ch. 1.")
    pdf.save(target, garbage=4, deflate=True)
    pdf.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    generate(Path(sys.argv[1]))
