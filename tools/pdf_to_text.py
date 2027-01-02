#!/usr/bin/env python3
"""
pdf_to_text.py - PDF to text conversion

Extracts text from PDF files with PyMuPDF (primary), pypdf (fallback)
and Tesseract OCR (automatically for scanned PDFs).

Usage:
    pdf_to_text.py input.pdf                  # whole PDF -> STDOUT
    pdf_to_text.py input.pdf -o output.txt    # whole PDF -> file
    pdf_to_text.py *.pdf                       # batch: <name>.txt next to each source
    pdf_to_text.py *.pdf -o txt/               # batch: into directory txt/
    pdf_to_text.py input.pdf --pages 1-5      # pages 1-5
    pdf_to_text.py input.pdf --pages 3        # page 3 only
    pdf_to_text.py input.pdf --pages 5-       # from page 5 to the end
    pdf_to_text.py input.pdf --lang deu       # OCR in German
    pdf_to_text.py input.pdf --no-ocr         # disable the OCR fallback
    pdf_to_text.py input.pdf --clean          # clean up the layout (running text)
    pdf_to_text.py input.pdf --clean --page-markers  # plus [Page N] per page

Version: 1.4.0
Date: 2026-12-31

Changelog:
    v1.4.0 (2026-12-31): prepare_selected_text() resolves line wraps and hyphenation in
        text without coordinates (speak.sh --selected); nothing changes in the output
        for PDFs
    v1.3.1 (2026-12-24): --clean keeps text beside a table and the last lines of a
        page with footnotes (their numbers counted as page numbers); if Tesseract
        fails, a message names the pages without text and the reason, also with -q;
        a footnote rule drawn as a line counts like one made of underscores
    v1.3.0 (2026-10-07): clean-up mode --clean, page markers
        - --clean rebuilds running text from the line coordinates:
          headers and footers (anchored on page numbers) removed, lines joined
          into paragraphs, hyphenation resolved (hyphens and URL dashes decided
          by the vocabulary of the document), superscript footnote digits as [n],
          footnotes as "[n] text", bullets and chapter numbers joined with their
          line, tables as Markdown, margin notes as "[Margin note: ...]" (words
          wrapped without a hyphen in narrow boxes are joined again via word
          frequency and vocabulary)
        - --page-markers puts "[Page N]" before every page (with --clean the
          printed page number, otherwise the PDF label or "PDF page N")
        - Tesseract no longer runs on truly blank pages
        - pypdf structure warnings ("parsing for Object Streams") suppressed
    v1.2.0 (2026-07-14): batch mode, extraction per page, higher OCR DPI
        - Several files per call (nargs); -o becomes the output directory,
          without -o <name>.txt is created next to every source
        - Fallback chain per page: scanned pages in otherwise digital PDFs
          are completed by OCR instead of silently dropped (hybrid fix)
        - OCR renders at ~300 DPI (before ~144 DPI) for better recognition
        - which(1) subprocess replaced by shutil.which
    v1.1.0 (2026-05-25): Tesseract OCR as automatic fallback
        - Auto-detection of scanned PDFs (< 50 characters per page on average)
        - Tesseract OCR as stage 3 of the fallback chain
        - --lang for the Tesseract language (default: eng)
        - --no-ocr to disable the OCR fallback
    v1.0.1 (2025-12-02): move to macOS
        - Shebang adjusted for the venv on macOS
    v1.0.0 (2025-11-28): Initial version
        - PyMuPDF as primary extractor
        - pypdf as fallback
        - page range support (--pages)
"""

import argparse
import collections
import contextlib
import io
import itertools
import logging
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

OCR_CHARS_PER_PAGE_THRESHOLD = 50

# OCR render resolution: the PDF base is 72 DPI, factor 300/72 gives ~300 DPI
# (Tesseract recommendation for reliable recognition; 2x/144 DPI was too low).
OCR_ZOOM = 300 / 72


def parse_page_range(page_spec: str, total_pages: int) -> list[int]:
    """
    Parse page range specification.

    Formats:
        "3"     -> [2]           (page 3, 0-indexed = 2)
        "1-5"   -> [0,1,2,3,4]   (pages 1-5)
        "5-"    -> [4,5,6,...]   (from page 5 to the end)

    Returns list of 0-indexed page numbers. Empty list on invalid input.
    """
    try:
        page_spec = page_spec.strip()

        if '-' in page_spec:
            parts = page_spec.split('-', 1)
            start = int(parts[0]) - 1 if parts[0] else 0
            end = int(parts[1]) if parts[1] else total_pages

            start = max(0, start)
            end = min(end, total_pages)

            if start >= end:
                return []
            return list(range(start, end))
        page_num = int(page_spec) - 1
        if 0 <= page_num < total_pages:
            return [page_num]
        return []
    except ValueError:
        return []


def _pages_pymupdf(pdf_path: Path, page_indices: list[int]) -> list[str] | None:
    """
    Text per page via PyMuPDF (fitz).

    Returns a list aligned to page_indices (empty string for pages without
    a text layer), or None if PyMuPDF is unavailable or fails.
    """
    try:
        import fitz
    except ImportError:
        return None

    try:
        pdf = fitz.open(str(pdf_path))
        total_pages = len(pdf)
        out = [pdf[i].get_text() if 0 <= i < total_pages else "" for i in page_indices]
        pdf.close()
        return out
    except Exception as e:
        print(f"PyMuPDF error: {e}", file=sys.stderr)
        return None


def _pages_pypdf(pdf_path: Path, page_indices: list[int]) -> list[str] | None:
    """Text per page via pypdf (fallback for pages PyMuPDF did not deliver)."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return None

    # pypdf reports harmless structure notes ("parsing for Object Streams") as warnings
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = PdfReader(str(pdf_path))
        total_pages = len(reader.pages)
        out = []
        for i in page_indices:
            text = reader.pages[i].extract_text() if 0 <= i < total_pages else ""
            out.append(text or "")
        return out
    except Exception as e:
        print(f"pypdf error: {e}", file=sys.stderr)
        return None


def _pages_tesseract(
    pdf_path: Path,
    page_indices: list[int],
    lang: str = "eng",
    quiet: bool = False,
) -> list[str] | None:
    """
    OCR per page via Tesseract, for scanned pages without a text layer.

    Renders every requested page via PyMuPDF as PNG (OCR_ZOOM ~= 300 DPI)
    and processes it with Tesseract. Returns a list aligned to page_indices,
    or None if OCR is unavailable.
    """
    try:
        import fitz
    except ImportError:
        print("Tesseract OCR: PyMuPDF not available (needed to render pages).",
              file=sys.stderr)
        return None

    if shutil.which("tesseract") is None:
        print("Tesseract OCR: tesseract not found. Install: brew install tesseract "
              "(Linux: apt install tesseract-ocr)", file=sys.stderr)
        return None

    try:
        pdf = fitz.open(str(pdf_path))
        total_pages = len(pdf)

        # Truly blank pages (without image or vector content) need no OCR
        page_indices = [i if 0 <= i < total_pages and _page_needs_ocr(pdf[i]) else -1
                        for i in page_indices]
        if all(i < 0 for i in page_indices):
            pdf.close()
            return [""] * len(page_indices)

        if not quiet:
            print(f"Scanned pages detected, Tesseract OCR (language: {lang})...",
                  file=sys.stderr)

        out = []
        failed: list[int] = []
        reason = ""
        mat = fitz.Matrix(OCR_ZOOM, OCR_ZOOM)

        with tempfile.TemporaryDirectory() as tmpdir:
            for n, page_num in enumerate(page_indices, 1):
                if not (0 <= page_num < total_pages):
                    out.append("")
                    continue

                if not quiet:
                    print(f"  OCR page {page_num + 1} ({n}/{len(page_indices)})...",
                          end="\r", file=sys.stderr)

                pix = pdf[page_num].get_pixmap(matrix=mat)
                img_path = os.path.join(tmpdir, f"page_{page_num:04d}.png")
                txt_base = os.path.join(tmpdir, f"page_{page_num:04d}")
                pix.save(img_path)

                run = subprocess.run(
                    ["tesseract", img_path, txt_base, "-l", lang, "--psm", "1"],
                    capture_output=True, encoding="utf-8", errors="replace", check=False,
                )
                if run.returncode != 0:
                    failed.append(page_num + 1)
                    reason = run.stderr.strip() or f"exit code {run.returncode}"
                    out.append("")
                    continue

                txt_file = txt_base + ".txt"
                text = ""
                if os.path.exists(txt_file):
                    text = Path(txt_file).read_text(encoding="utf-8", errors="replace").strip()
                out.append(text)

        pdf.close()

        if failed:  # also with -q: these pages are missing in the result
            print(f"Tesseract OCR failed, PDF pages without text: "
                  f"{', '.join(map(str, failed))}. If the language data for \"{lang}\" is missing: "
                  "English comes with tesseract, other languages with brew install tesseract-lang "
                  "(Linux: apt install tesseract-ocr-<language>). "
                  f"Message from Tesseract:\n{reason}", file=sys.stderr)

        if not quiet and page_indices:
            done = sum(1 for t in out if t.strip())
            print(f"  OCR finished ({done}/{len(page_indices)} pages with text).  ",
                  file=sys.stderr)

        return out

    except Exception as e:
        print(f"Tesseract OCR error: {e}", file=sys.stderr)
        return None


def _page_is_thin(text: str) -> bool:
    """
    True if a single page has too little text to count as a text layer
    (candidate for fallback or OCR). Replaces the old document-wide average,
    which swallowed scanned pages in otherwise digital PDFs.
    """
    return len(text.strip()) < OCR_CHARS_PER_PAGE_THRESHOLD


def _page_needs_ocr(page: Any) -> bool:
    """
    True if a thin page has any image content at all. Truly blank pages
    (such as intentionally blank pages) thus get no pointless Tesseract run.
    """
    return bool(page.get_images(full=False)) or len(page.get_drawings()) > 50


# --- Clean-up mode (--clean) -------------------------------------------------
#
# Layout-based reconstruction from the line coordinates of PyMuPDF:
# headers and footers out, lines into paragraphs, hyphenation resolved,
# footnote digits as [n], tables as Markdown. The goal is running text that
# can be searched and processed by language models.

# Page number in a header or footer: "12", "IV", "Page 3", "3 / 100", "3 of 100"
_PAGE_NUMBER_RE = re.compile(
    r"^(?:Page\s+)?(\d{1,4}|[ivxlcdm]{1,7})(?:\s*(?:/|of)\s*\d{1,4})?$",
    re.IGNORECASE,
)
_ROMAN_DIGITS = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100, "d": 500, "m": 1000}
_SUPERSCRIPT_REF_RE = re.compile(r"^\d{1,4}(?:\s*[,–-]\s*\d{1,4})*$")
_NUMBERING_RE = re.compile(r"^(?:\d{1,3}(?:\.\d{1,3})*\.?|[a-zA-Z]\)|\(?[ivxIVX]{1,5}[.)])$")
_DOT_LEADER_RE = re.compile(r"(?:\s*\.){4,}\s*")
_FOOTNOTE_RULE_RE = re.compile(r"^_{5,}$")
_TOC_END_RE = re.compile(r" \.\.\. \S{1,8}$")  # "Chapter ... 12" / "... IV"
_FOOTNOTE_START_RE = re.compile(r"^(\d{1,4})\s+(?=\S)")
# Number at the start of a footnote, alone on its line or before the text; superscript as [n]
_FOOTNOTE_NUMBER_RE = re.compile(r"^(?:\[\d{1,4}\]|\d{1,4}(?=\s|$))")
_URL_TAIL_RE = re.compile(r"(?:https?://|www\.)\S*$")

# Bullets that stand as their own text fragment before the entry.
# Word often sets sub-items as "o" (Courier New), symbol fonts end up in the
# Private Use Area.
_BULLETS = {"•": "•", "·": "•", "▪": "▪", "■": "▪", "◦": "◦", "o": "◦",
            "➢": "➢", "►": "►", "✓": "✓", "-": "-", "–": "–"}

# Words after a suspended hyphen ("pre- and post-war"): here the dash at the
# end of the line is real and stays, together with the space.
_COORDINATING = {"and", "or", "nor", "to", "as", "than", "versus", "vs", "vs."}

# Vocabulary of the current document (set by _pages_clean): if a word appears
# inside a line with a hyphen ("if-then") but nowhere written as one word, the
# hyphen also stays at the end of a line.
_HYPHEN_PAIRS: set[str] = set()   # neighboring parts: "if-then-rules" -> "if-then", "then-rules"
_PLAIN_WORDS: set[str] = set()
_WORD_COUNTS: collections.Counter[str] = collections.Counter()
_JOINED_WORDS: set[str] = set()
_WORD_RE = re.compile(r"\w(?:[\w-]*\w)?")


def _collect_vocabulary(texts: list[str]) -> None:
    """Build the vocabulary for _join_lines from all line texts of the document."""
    _HYPHEN_PAIRS.clear()
    _PLAIN_WORDS.clear()
    for text in texts:
        for word in _WORD_RE.findall(text.lower()):
            parts = word.split("-")
            if len(parts) == 1:
                _PLAIN_WORDS.add(word)
            _HYPHEN_PAIRS.update(f"{x}-{y}" for x, y in itertools.pairwise(parts) if x and y)
    # Only for margin notes: word frequencies and words split across the line end
    # in joined form (separate from _PLAIN_WORDS, which steers hyphenation in the
    # running text and would otherwise lose "if-then")
    _WORD_COUNTS.clear()
    _JOINED_WORDS.clear()
    for text in texts:
        _WORD_COUNTS.update(_WORD_RE.findall(text.lower()))
    for prev, nxt in itertools.pairwise(texts):
        left = re.search(r"([^\W\d_]+)-\s*$", prev)
        right = re.match(r"\s*([^\W\d_]+)", nxt)
        if left and right and right.group(1)[0].islower():
            _JOINED_WORDS.add((left.group(1) + right.group(1)).lower())


def _bullet(text: str) -> str | None:
    """Normalized bullet if text is one on its own."""
    t = text.strip()
    if t in _BULLETS:
        return _BULLETS[t]
    if len(t) == 1 and 0xF000 <= ord(t) <= 0xF0FF:  # Symbol/Wingdings (PUA)
        return "▪" if ord(t) == 0xF0A7 else "•"
    return None


def _join_lines(prev: str, nxt: str, prev_full: bool = True) -> str:
    """
    Join two lines of a paragraph and resolve hyphenation on the way.

    "discus-" + "sed"        -> "discussed"
    "AI-" + "Chatbot"        -> "AI-Chatbot"   (capital letter: real hyphen)
    "pre-" + "and ..."       -> "pre- and"     (suspended hyphen)
    "if-" + "then"           -> "if-then"      (attested in the document)
    URL across a line end    -> without a space; hyphenation ("eu-ropa")
                                falls away, attested dashes ("legal-content")
                                and dashes between digits stay
    """
    prev = prev.rstrip()
    nxt = nxt.lstrip()
    if not prev:
        return nxt
    if not nxt:
        return prev
    in_url = _URL_TAIL_RE.search(prev) is not None
    if prev.endswith("-") and len(prev) > 1 and prev[-2].isalnum():
        first_word = nxt.split(" ", 1)[0]
        # Capital letter: real hyphen ("AI-Chatbot"); in URLs not for words in
        # capitals, which Word hyphenates as well ("STATE-MENT")
        if not nxt[0].islower() and not (in_url and prev[-2].isupper()):
            return prev + nxt
        if not in_url and first_word.rstrip(",;:") in _COORDINATING:
            return prev + " " + nxt
        if _hyphen_is_real(prev[:-1], first_word, in_url):
            return prev + nxt
        return prev[:-1] + nxt
    if in_url and _url_continues(prev, prev_full):
        return prev + nxt
    return prev + " " + nxt


def _hyphen_is_real(left_text: str, right_text: str, in_url: bool) -> bool:
    """
    Decides whether a dash at the end of a line (lower-case continuation)
    belongs to the word or is hyphenation.

    Running text: real only if the document knows the hyphenated form and not
    the joined one. URLs: Word hyphenates there by syllables too; real are
    dashes in IDs ("412d-be4c"), attested forms and dashes in path segments
    that use dashes as word separators anyway ("he-said-what").
    """
    if in_url:
        m = _URL_TAIL_RE.search(left_text)
        left_text = re.sub(r"%[0-9a-fA-F]{2}", " ", m.group(0) if m else left_text)
    left = re.split(r"[^a-z0-9äöüß]+", left_text.lower())[-1]
    right = re.split(r"[^a-z0-9äöüß]+", right_text.lower().lstrip())[0]
    if not left or not right:
        return in_url
    pair, plain = f"{left}-{right}", left + right
    if not in_url:
        return pair in _HYPHEN_PAIRS and plain not in _PLAIN_WORDS

    def is_id(seg: str) -> bool:
        return re.fullmatch(r"[0-9a-f]+", seg) is not None and any(c.isdigit() for c in seg)

    if is_id(left) or is_id(right):
        return True
    if plain in _PLAIN_WORDS:
        return False
    if pair in _HYPHEN_PAIRS:
        return True
    path = left_text.split("://", 1)[-1]
    if "/" not in path:
        return False  # host name: hyphenation ("eu-ropa", "stan-ford")
    right_segment = re.split(r"[/?#\s]", right_text.lstrip(), maxsplit=1)[0]
    return "-" in path.rsplit("/", 1)[-1] or "-" in right_segment


def _url_continues(prev: str, prev_full: bool) -> bool:
    """
    True if prev wraps in the middle of a URL. URLs cannot wrap freely, so the
    line is often short; a dash or slash at the end still shows the
    continuation then.
    """
    if not _URL_TAIL_RE.search(prev):
        return False
    if prev.endswith(("-", "/", "_", "=", "?", "&", "%")):
        return True
    return prev_full and not prev.endswith((".", ",", ";", ")"))


def _line_text(line: dict[str, Any]) -> tuple[str, bool, float]:
    """
    Text of a PyMuPDF line; superscript footnote digits become "[n]".

    Returns (text, starts_with_footnote_mark, prevailing_font_size).
    """
    parts = []
    starts_sup = None
    sizes: collections.Counter[float] = collections.Counter()
    for span in line["spans"]:
        t = span["text"]
        if not t:
            continue
        if not span["flags"] & 1:
            sizes[round(span["size"], 1)] += len(t.strip())
        is_ref = bool(span["flags"] & 1) and _SUPERSCRIPT_REF_RE.match(t.strip())
        if starts_sup is None and t.strip():
            starts_sup = bool(is_ref)
        if is_ref:
            t = t.replace(t.strip(), f"[{t.strip()}]")
        parts.append(t)
    size = sizes.most_common(1)[0][0] if sizes else 0.0
    return "".join(parts), bool(starts_sup), size


def _table_markdown(table: Any) -> str | None:
    """
    Table as Markdown. Word tables often arrive from find_tables() with split
    columns and rows; cells are therefore grouped into logical columns by their
    horizontal position, and continuation rows whose first column is merged
    from above (None) are pulled into the previous row.
    """
    data = table.extract()
    rows = []  # per row: list (x_center, text) and flag "continuation"
    for r_idx, row in enumerate(table.rows):
        cells = []
        for c_idx, bbox in enumerate(row.cells):
            text = data[r_idx][c_idx] if c_idx < len(data[r_idx]) else None
            if bbox is None or not text or not text.strip():
                continue
            lines = [ln for ln in text.split("\n") if ln.strip()]
            joined = ""
            for ln in lines:
                joined = _join_lines(joined, ln, prev_full=False)
            cells.append(((bbox[0] + bbox[2]) / 2, joined.replace("|", "/")))
        if cells:
            rows.append((cells, bool(row.cells) and row.cells[0] is None))

    if not rows:
        return None

    centers = sorted(x for cells, _ in rows for x, _ in cells)
    columns: list[float] = []
    for x in centers:
        if not columns or x - columns[-1] > 20:
            columns.append(x)
    if len(columns) < 2 and len(rows) < 2:
        return None

    def col_of(x: float) -> int:
        return min(range(len(columns)), key=lambda i: abs(columns[i] - x))

    grid: list[list[str]] = []
    for cells, continuation in rows:
        line = [""] * len(columns)
        for x, text in cells:
            j = col_of(x)
            line[j] = _join_lines(line[j], text, prev_full=False) if line[j] else text
        if continuation and grid:
            grid[-1] = [_join_lines(a, b, prev_full=False) if b else a
                        for a, b in zip(grid[-1], line, strict=True)]
        else:
            grid.append(line)

    out = ["| " + " | ".join(grid[0]) + " |",
           "|" + "|".join("---" for _ in columns) + "|"]
    out += ["| " + " | ".join(r) + " |" for r in grid[1:]]
    return "\n".join(out)


def _number_value(text: str) -> int:
    """Value of a page number from _PAGE_NUMBER_RE, Arabic or Roman."""
    if text.isdigit():
        return int(text)
    digits = [_ROMAN_DIGITS[c] for c in text.lower()]
    return sum(-d if d < after else d for d, after in itertools.zip_longest(digits, digits[1:],
                                                                            fillvalue=0))


def _labels_text(ln: dict[str, Any], lines: list[dict[str, Any]]) -> bool:
    """True if text stands close to the right of the number: footnote number, axis, list."""
    middle = (ln["y0"] + ln["y1"]) / 2
    return any(0 <= other["x0"] - ln["x1"] + 1 < 36 and other["y0"] < middle < other["y1"]
               for other in lines if other is not ln)


def _counting_up(
    found: list[tuple[int, dict[str, Any], str]], total: int
) -> list[tuple[int, dict[str, Any], str]]:
    """
    Of the numbers in the page margin (page, line, number) only those that count along with
    the pages.

    A page number grows by one per PDF page, by two with two book pages per PDF page. This has
    to work out on at least three pages (two in short PDFs), otherwise it is a value from a
    table or a chart. Several counts are allowed, such as iv and then 1.
    """
    def series(page: int, number: str) -> list[tuple[int, int]]:
        return [(step, _number_value(number) - step * page) for step in (1, 2)]

    pages_of: dict[tuple[int, int], set[int]] = collections.defaultdict(set)
    for page, _, number in found:
        for key in series(page, number):
            pages_of[key].add(page)
    enough = 3 if total >= 10 else 2
    return [(page, ln, number) for page, ln, number in found
            if any(len(pages_of[key]) >= enough for key in series(page, number))]


def _detect_running_heads(
    pages_lines: list[list[dict[str, Any]]], heights: list[float]
) -> tuple[float | None, float | None, list[str | None]]:
    """
    Determine the header and footer bands for the whole document.

    Anchors are page numbers in the top or bottom margin: if at least 30 % of
    the pages carry one there, everything above (or below) its typical
    position is dropped as header (or footer). This also removes running
    titles that appear on one page only.

    Other numbers in the margin must not be an anchor, otherwise the last lines of text of
    every page fall away. At the bottom a number close before text therefore does not count:
    footnotes stand there. At the top the page number often stands close before the running
    title.

    Returns (top_cut, bottom_cut, printed_page_number_per_page).
    """
    top, bottom = [], []
    for page, (lines, h) in enumerate(zip(pages_lines, heights, strict=True)):
        for ln in lines:
            m = _PAGE_NUMBER_RE.match(ln["text"].strip())
            if not m:
                continue
            if ln["y1"] < 0.12 * h:
                top.append((page, ln, m.group(1)))
            elif ln["y0"] > 0.88 * h and not _labels_text(ln, lines):
                bottom.append((page, ln, m.group(1)))
    top = _counting_up(top, len(pages_lines))
    bottom = _counting_up(bottom, len(pages_lines))

    numbers: list[str | None] = [None] * len(pages_lines)
    for page, _, number in top + bottom:
        numbers[page] = numbers[page] or number

    need = max(2, int(0.3 * len(pages_lines)))
    top_cut = (statistics.median(ln["y1"] for _, ln, _ in top) + 3
               if len({page for page, _, _ in top}) >= need else None)
    bottom_cut = (statistics.median(ln["y0"] for _, ln, _ in bottom) - 3
                  if len({page for page, _, _ in bottom}) >= need else None)
    return top_cut, bottom_cut, numbers


def _rows(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lines at the same height (bullet, chapter number) into rows."""
    rows: list[dict[str, Any]] = []
    for ln in sorted(lines, key=lambda ln: (ln["y0"] + ln["y1"]) / 2):
        if rows:
            r = rows[-1]
            overlap = min(r["y1"], ln["y1"]) - max(r["y0"], ln["y0"])
            if overlap >= 0.5 * min(r["y1"] - r["y0"], ln["y1"] - ln["y0"]):
                r["parts"].append(ln)
                r["y0"], r["y1"] = min(r["y0"], ln["y0"]), max(r["y1"], ln["y1"])
                continue
        rows.append({"y0": ln["y0"], "y1": ln["y1"], "parts": [ln]})

    for r in rows:
        parts = sorted(r["parts"], key=lambda ln: ln["x0"])
        texts = [p["text"].strip() for p in parts]
        bullet = _bullet(texts[0]) if len(texts) > 1 else None
        if bullet:
            texts[0] = bullet
        text = " ".join(t for t in texts if t)
        if not bullet and re.match(r"o\s+[A-ZÄÖÜ„\"]", text):
            text, bullet = "◦" + text[1:], "◦"  # Word sub-item in the same fragment
        r["text"] = re.sub(r"\s+", " ", _DOT_LEADER_RE.sub(" ... ", text)).strip()
        r["x0"] = parts[0]["x0"]
        r["x1"] = max(p["x1"] for p in parts)
        r["sup"] = parts[0]["sup"]
        r["size"] = max(p["size"] for p in parts)
        r["blocks"] = {p["block"] for p in parts}
        r["bullet"] = bullet is not None
    return [r for r in rows if r["text"]]


def _paragraphs(
    rows: list[dict[str, Any]], note_spans: Sequence[tuple[float, float]] = ()
) -> list[tuple[float, str]]:
    """
    Join rows into paragraphs (spacing, indent, short previous line, font
    size). Beside margin notes the text flows around the note; there indent
    and short lines do not count as a paragraph signal.
    Returns (y0, text) per paragraph.
    """
    def beside_note(r: dict[str, Any]) -> bool:
        # The flow-around reaches a little beyond the note box
        return any(min(r["y1"], y1 + 20) - max(r["y0"], y0 - 4) > 0 for y0, y1 in note_spans)

    if not rows:
        return []
    ends = sorted(r["x1"] for r in rows)
    right = ends[int(0.9 * (len(ends) - 1))]
    left = min(r["x0"] for r in rows)
    slack = max(30.0, 0.12 * (right - left))

    paras: list[str] = []
    tops: list[float] = []
    prev = None
    rule_x0 = None  # left edge of the footnote rule; continuation lines are indented
    for r in rows:
        text = r["text"]
        if _FOOTNOTE_RULE_RE.match(text):
            rule_x0 = r["x0"]
        fn_start = (rule_x0 is not None and r["x0"] <= rule_x0 + 2
                    and _FOOTNOTE_START_RE.match(text))
        if fn_start:
            text = _FOOTNOTE_START_RE.sub(r"[\1] ", text, count=1)

        new = prev is None
        if prev is not None:
            height = min(prev["y1"] - prev["y0"], r["y1"] - r["y0"])
            # Hyphenation or a wrapping URL also join short lines
            # (narrow boxes, bibliography)
            prev_full = (
                prev["x1"] >= right - slack
                or (re.search(r"[^\W\d_]-$", prev["text"]) is not None and text[:1].islower())
                or _url_continues(paras[-1], False)
            )
            wrapped = beside_note(prev) or beside_note(r)
            # Same PyMuPDF block: lines of ragged text often end early
            # without a paragraph ending
            same_block = bool(prev["blocks"] & r["blocks"])
            new = (
                r["y0"] - prev["y1"] > 0.75 * height     # paragraph spacing
                or abs(r["size"] - prev["size"]) > 0.5   # heading/running text
                or (r["x0"] < prev["x0"] - 3 and not wrapped)  # outdent
                or (not prev_full and not wrapped and not same_block)  # previous line ends early
                or r["bullet"] or r["sup"] or bool(fn_start)
                or _TOC_END_RE.search(prev["text"]) is not None  # directory entry
                or (" ... " in text and not text.startswith("..."))
                or bool(_FOOTNOTE_RULE_RE.match(text))
                or bool(_FOOTNOTE_RULE_RE.match(prev["text"]))
            )
        if new:
            paras.append(text)
            tops.append(r["y0"])
        else:
            paras[-1] = _join_lines(paras[-1], text, prev_full=True)
        prev = r
    return list(zip(tops, paras, strict=True))


# Selected text from another program (speak.sh --selected) has no coordinates, only lines. Whether
# they are wrapped is shown by their length: running text from PDF and mail wraps between 40 and
# 120 characters, and only the last line of a paragraph is clearly shorter
SELECTED_LINE = (40, 120)
# From this share of the usual length on, the paragraph goes on in the next line
SELECTED_FULL = 0.7
_SELECTED_URL_RE = re.compile(r"<?(?:https?://|www\.)[^\s<>]*[^\s<>.,;:!?)\]}\"'“”»«]>?")
# Beginning of a line that continues a wrapped address. Only such a beginning is appended, and only
# to an address that visibly breaks off (_url_continues): a price, a date or "and/or" would
# otherwise be dropped with the address. If a rest remains, it is merely spoken along
_SELECTED_URL_REST_RE = re.compile(
    r"(?!\d+[.,:]\d|\w+/\w+[.,;:!?]*(?:\s|$))\S*(?:[/=&%_?#]|\w\.\w{2})")
# Without "March" and "May": as verbs they begin entries of a list ("2. May I bring a guest?")
_MONTHS = ("January|February|April|June|July|August|September|October|November|"
           "December")
# Bullet (group mark, is not spoken) or number; "3. January" is none
_SELECTED_ITEM_RE = re.compile(
    rf"(?:(?P<mark>[•·▪■◦➢►✓*–-])|\d{{1,3}}[.)](?!\s*(?:{_MONTHS})\b)|[a-zA-Z]\))\s+(?=\S)")


def _selected_paragraphs(lines: list[str]) -> list[str]:
    """Join the lines of a block without a blank line into paragraphs."""
    lengths = sorted(len(_SELECTED_URL_RE.sub("", ln).strip()) for ln in lines)
    # The 90th percentile as in _paragraphs, but rounded: with two lines the longer one counts
    usual = lengths[round(0.9 * (len(lengths) - 1))]
    wrapped = SELECTED_LINE[0] <= usual <= SELECTED_LINE[1]
    paras: list[str] = []
    full = in_list = False
    for line in lines:
        item = _SELECTED_ITEM_RE.match(line)
        if full and not in_list and not paras[-1].endswith((".", "!", "?", ":", ";")):
            # In the middle of a sentence: "on page\n12. After that" or a dash
            item = None
        hyphenated = (bool(paras) and re.search(r"[^\W\d_]-$", paras[-1]) is not None
                      and line[0].isalpha())
        after_url = bool(paras) and _URL_TAIL_RE.search(paras[-1]) is not None
        rest = (after_url and _SELECTED_URL_REST_RE.match(line) is not None
                and _url_continues(paras[-1], False))
        if item is not None and item["mark"]:
            line = line[item.end():]
        if rest:
            paras[-1] = _join_lines(paras[-1], line)
        elif item is None and after_url and full:
            paras[-1] = f"{paras[-1]} {line}"
        elif item is None and not after_url and (full or hyphenated):
            paras[-1] = _join_lines(paras[-1], line)
        else:
            paras.append(line)
            in_list = item is not None
        full = wrapped and len(line) >= SELECTED_FULL * usual
    return paras


def _selected_without_addresses(para: str) -> str:
    """Leave out web addresses, along with the brackets that held nothing else."""
    without, count = _SELECTED_URL_RE.subn("", para)
    if not count:
        return para
    without = re.sub(r"\(\s*\)", "", without)
    return " ".join(re.sub(r"\s+([.,;:!?])", r"\1", without).split())


def prepare_selected_text(text: str) -> str:
    """
    Prepare text that someone selected in another program for reading aloud: resolve wraps in the
    middle of a sentence and hyphenation at the end of a line, leave out web addresses. Returns
    paragraphs with a blank line between them; without it qwen.read_paragraphs would join lists
    again. If the text consists only of addresses, they stay. A list without bullets whose lines are
    of similar length slips into one paragraph; then only the pause is missing.
    """
    # A soft hyphen at the end of a line joins, otherwise it is dropped like the other invisible
    # characters and the placeholder for an image (U+FFFC); U+2010 is a hyphen
    text = re.sub("\U000000ad[ \t]*\r?\n[ \t]*", "", text).replace("\U00002010", "-")
    text = re.sub("[\U000000ad\U0000200b\U00002060\U0000feff\U0000fffc]", "", text)
    blocks: list[list[str]] = [[]]
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line:
            blocks.append([])
        elif _bullet(line) is None or line == "o":  # a bullet alone: its text follows
            blocks[-1].append(line)
        elif blocks[-1]:
            blocks.append([])
    _collect_vocabulary([ln for block in blocks for ln in block])
    paras = [p for block in blocks if block for p in _selected_paragraphs(block)]
    without = [p for p in map(_selected_without_addresses, paras) if re.search(r"\w", p)]
    return "\n\n".join(without or paras)


def _horizontal_strokes(page: Any) -> list[tuple[float, float, float]]:
    """Horizontal strokes of a page as (x0, x1, y), drawn as a line or a flat rectangle."""
    strokes = []
    for drawing in page.get_drawings():
        for item in drawing["items"]:
            if item[0] == "l":
                (xa, ya), (xb, yb) = item[1], item[2]
            elif item[0] == "re":
                xa, ya, xb, yb = item[1]
            else:
                continue
            if abs(yb - ya) < 2 and xa != xb:
                strokes.append((min(xa, xb), max(xa, xb), (ya + yb) / 2))
    return strokes


def _drawn_footnote_rule(
    page: Any, lines: list[dict[str, Any]], tables: list[tuple[Any, str]]
) -> tuple[float, float, float] | None:
    """
    Drawn footnote rule as (x0, x1, y), otherwise None.

    Everything below it falls away in the read-aloud text. A stroke therefore counts only if
    every feature fits: short and alone at its height (otherwise a table line), below it at its
    left edge a footnote number (otherwise underlined text), and below it only type smaller than
    the type above it (otherwise running text, also that of a second column), and no table.
    """
    strokes = _horizontal_strokes(page)
    for x0, x1, y in sorted(strokes, key=lambda s: s[2]):
        if not 30 <= x1 - x0 <= 0.4 * page.rect.width:
            continue
        if any(abs(other_y - y) < 2 and (a < x0 - 2 or b > x1 + 2) for a, b, other_y in strokes):
            continue
        above, below = [], []
        for ln in lines:
            (below if (ln["y0"] + ln["y1"]) / 2 > y else above).append(ln)
        if not above or not below or any(rect.y1 > y for rect, _ in tables):
            continue
        sizes: collections.Counter[float] = collections.Counter()
        for ln in above:
            sizes[ln["size"]] += len(ln["text"].strip())
        if max(ln["size"] for ln in below) > sizes.most_common(1)[0][0] - 0.5:
            continue
        if any(abs(ln["x0"] - x0) <= 3 and _FOOTNOTE_NUMBER_RE.match(ln["text"].strip())
               for ln in below):
            return x0, x1, y
    return None


def _text_column(pages_lines: list[list[dict[str, Any]]]) -> tuple[float, float]:
    """
    Text area (left edge, right edge) across several pages: most frequent
    line start and 95th percentile of the line ends. Call separately for even
    and odd pages if the layout mirrors.
    """
    lines = [ln for page in pages_lines for ln in page]
    if not lines:
        return 0.0, float("inf")
    left = collections.Counter(round(ln["x0"]) for ln in lines).most_common(1)[0][0]
    ends = sorted(ln["x1"] for ln in lines)
    return left, ends[int(0.95 * (len(ends) - 1))]


_NOTE_FUNCTION_WORDS = {"and", "or", "the", "a", "an", "of", "for", "in", "on", "at", "to",
                        "with", "by", "from", "as", "into", "over", "under", "without",
                        "after", "before", "about", "against", "through"}


def _join_note_lines(prev: str, nxt: str) -> str:
    """
    Join the lines of a margin note. In narrow boxes Word also wraps words
    without a hyphen ("machine-readabilit" / "y"); such fragments are joined
    again via the vocabulary of the document.
    """
    if prev and nxt and not prev.endswith("-"):
        left = re.findall(r"[^\W\d_]+$", prev)
        right = re.match(r"[^\W\d_]+", nxt)
        if left and right and right.group(0)[0].islower():
            a, b = left[0].lower(), right.group(0).lower()
            # A fragment appears only once in the document (in the note itself)
            fragment = _WORD_COUNTS[a] <= 1
            if (len(b) <= 2
                    or (a + b in _PLAIN_WORDS | _JOINED_WORDS and fragment)
                    or (fragment and _WORD_COUNTS[b] <= 1 and b not in _NOTE_FUNCTION_WORDS)):
                return prev + nxt
    return _join_lines(prev, nxt, prev_full=False)


def _split_margin_notes(
    lines: list[dict[str, Any]], column: tuple[float, float]
) -> tuple[list[dict[str, Any]], list[tuple[float, float, str]]]:
    """
    Separate margin notes (marginalia, Word text boxes beside the text area)
    from the running text. Criterion: a separate, narrow text block that
    reaches left or right beyond the text area of the document.

    Returns (running-text lines, [(y0, y1, "[Margin note: ...]")]).
    """
    left, right = column

    blocks: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    for ln in lines:
        blocks[ln["block"]].append(ln)

    notes, note_blocks = [], set()
    for bid, blines in blocks.items():
        bx0 = min(ln["x0"] for ln in blines)
        bx1 = max(ln["x1"] for ln in blines)
        text = " ".join(ln["text"].strip() for ln in sorted(blines, key=lambda ln: ln["y0"]))
        if len(text) < 4 or _bullet(text) or _NUMBERING_RE.match(text):
            continue
        narrow = bx1 - bx0 < 0.4 * (right - left)
        if narrow and (bx0 < left - 10 or bx1 > right + 10):
            joined = ""
            for ln in sorted(blines, key=lambda ln: ln["y0"]):
                joined = _join_note_lines(joined, ln["text"].strip())
            notes.append((min(ln["y0"] for ln in blines), max(ln["y1"] for ln in blines),
                          f"[Margin note: {joined}]"))
            note_blocks.add(bid)
    return [ln for ln in lines if ln["block"] not in note_blocks], notes


def _pages_clean(
    pdf_path: Path, page_indices: list[int]
) -> tuple[list[str], dict[int, str | None]] | None:
    """
    Cleaned-up text per page via PyMuPDF layout data (see the section head).

    Returns (texts aligned to page_indices, page label per index) or None
    without PyMuPDF. The label is the PDF page label or the detected printed
    page number.
    """
    try:
        import fitz
    except ImportError:
        return None

    flags = fitz.TEXTFLAGS_DICT & ~fitz.TEXT_PRESERVE_LIGATURES & ~fitz.TEXT_PRESERVE_IMAGES
    try:
        pdf = fitz.open(str(pdf_path))
        total = len(pdf)
        valid = [i for i in page_indices if 0 <= i < total]

        # Detect headers for the whole document, not just the requested page range
        all_lines: list[list[dict[str, Any]]] = []
        heights: list[float] = []
        for page in pdf:
            lines = []
            for bid, block in enumerate(page.get_text("dict", flags=flags)["blocks"]):
                for line in block.get("lines", []):
                    text, sup, size = _line_text(line)
                    text = text.replace("­", "").replace(" ", " ")
                    if text.strip():
                        x0, y0, x1, y1 = line["bbox"]
                        lines.append({"x0": x0, "y0": y0, "x1": x1, "y1": y1,
                                      "text": text, "sup": sup, "size": size,
                                      "block": bid})
            all_lines.append(lines)
            heights.append(page.rect.height)

        top_cut, bottom_cut, numbers = _detect_running_heads(all_lines, heights)
        body = [[ln for ln in lines
                 if not (top_cut is not None and ln["y1"] <= top_cut)
                 and not (bottom_cut is not None and ln["y0"] >= bottom_cut)]
                for lines in all_lines]
        columns = (_text_column(body[0::2]), _text_column(body[1::2]))
        _collect_vocabulary([ln["text"] for lines in all_lines for ln in lines])

        out_by_page: dict[int, str] = {}
        for i in valid:
            page = pdf[i]
            lines = body[i]

            # Tables: replace the lines in the table area by a Markdown block
            tables: list[tuple[Any, str]] = []
            if page.get_drawings():
                with contextlib.redirect_stdout(io.StringIO()):
                    found = page.find_tables().tables
                for t in found:
                    if t.row_count >= 2 and t.col_count >= 2:
                        md = _table_markdown(t)
                        if md:
                            tables.append((fitz.Rect(t.bbox), md))

            def in_table(ln: dict[str, Any], tables: list[tuple[Any, str]] = tables) -> bool:
                cx, cy = (ln["x0"] + ln["x1"]) / 2, (ln["y0"] + ln["y1"]) / 2
                return any(rect.contains(fitz.Point(cx, cy)) for rect, _ in tables)

            flow, notes = _split_margin_notes([ln for ln in lines if not in_table(ln)],
                                              columns[i % 2])
            note_spans = [(y0, y1) for y0, y1, _ in notes]
            rule = _drawn_footnote_rule(page, flow, tables)

            # Set the running text section by section between the tables
            items: list[tuple[float, str]] = []
            cursor = float("-inf")
            for rect, md in [*sorted(tables, key=lambda t: t[0].y0), (None, None)]:
                y_end = rect.y0 if rect is not None else float("inf")
                chunk = [ln for ln in flow if cursor <= (ln["y0"] + ln["y1"]) / 2 < y_end]
                if rule is not None and cursor <= rule[2] < y_end:
                    # like a rule of underscores, which _paragraphs and readaloud.py know
                    x0, x1, y = rule
                    stroke = {"x0": x0, "x1": x1, "y0": y, "y1": y, "text": "_" * 20,
                              "sup": False, "size": 0.0, "blocks": set(), "bullet": False}
                    rows = [*_rows([ln for ln in chunk if (ln["y0"] + ln["y1"]) / 2 <= y]), stroke,
                            *_rows([ln for ln in chunk if (ln["y0"] + ln["y1"]) / 2 > y])]
                else:
                    rows = _rows(chunk)
                items += _paragraphs(rows, note_spans)
                if rect is not None and md is not None:
                    items.append((rect.y0, md))
                    # Top edge, not bottom edge: lines beside the table belong to the next
                    # section, those inside the table are already removed by in_table
                    cursor = rect.y0

            # Margin note before the paragraph beside whose start or middle it stands
            for y, _, note in sorted(notes, reverse=True):
                pos = max((k for k, (top, _) in enumerate(items) if top <= y + 2), default=0)
                items.insert(pos, (y, note))
            out_by_page[i] = "\n\n".join(text for _, text in items)

        labels = {i: (pdf[i].get_label() or numbers[i]) for i in valid}
        pdf.close()
        return [out_by_page.get(i, "") for i in page_indices], labels
    except Exception as e:
        print(f"PyMuPDF (clean) error: {e}", file=sys.stderr)
        return None


def extract_text(
    pdf_path: Path,
    pages: list[int] | None = None,
    ocr: bool = True,
    lang: str = "eng",
    quiet: bool = False,
    clean: bool = False,
    page_markers: bool = False,
) -> str:
    """
    Extracts text from a PDF, page by page, so that scanned pages in otherwise
    digital PDFs (hybrid documents) are not lost.

    Per page:
      1. PyMuPDF: fast, precise
      2. pypdf: fallback, only for pages PyMuPDF did not deliver
      3. Tesseract OCR: only for pages that are still (nearly) empty

    OCR text replaces a page only if it delivers more than the text layer,
    so a sparsely written but real page loses nothing to weaker OCR.

    clean=True replaces stage 1 by the layout reconstruction (_pages_clean),
    page_markers=True puts a line "[Page N]" before every page.

    Raises:
        RuntimeError: if no text at all could be extracted
    """
    total = get_total_pages(pdf_path)
    page_indices = pages if pages is not None else list(range(total))

    labels: dict[int, str | None] = {}
    per_page = None
    if clean:
        result = _pages_clean(pdf_path, page_indices)
        if result is not None:
            per_page, labels = result
    if per_page is None:
        per_page = _pages_pymupdf(pdf_path, page_indices)
    if per_page is None:
        per_page = [""] * len(page_indices)

    # pypdf fallback only for thin pages (taken over only if it delivers more)
    if any(_page_is_thin(t) for t in per_page):
        pypdf_pages = _pages_pypdf(pdf_path, page_indices)
        if pypdf_pages is not None:
            for i, t in enumerate(per_page):
                if _page_is_thin(t) and len(pypdf_pages[i].strip()) > len(t.strip()):
                    per_page[i] = pypdf_pages[i]

    # OCR only for pages that are still thin (scanned or without a text layer)
    if ocr:
        thin = [i for i, t in enumerate(per_page) if _page_is_thin(t)]
        if thin:
            ocr_pages = _pages_tesseract(
                pdf_path, [page_indices[i] for i in thin], lang=lang, quiet=quiet
            )
            if ocr_pages is not None:
                for slot, ocr_text in zip(thin, ocr_pages, strict=True):
                    if len(ocr_text.strip()) > len(per_page[slot].strip()):
                        per_page[slot] = ocr_text

    if page_markers:
        parts = []
        for idx, t in zip(page_indices, per_page, strict=True):
            label = labels.get(idx) or _page_label(pdf_path, idx)
            marker = f"[Page {label}]" if label else f"[PDF page {idx + 1}]"
            parts.append(f"{marker}\n\n{t.strip()}" if t.strip() else marker)
        if any(t.strip() for t in per_page):
            return "\n\n".join(parts)
    else:
        parts = [t for t in per_page if t.strip()]
        if parts:
            return "\n\n".join(parts)

    raise RuntimeError(
        "All PDF extractors failed. "
        "Is the file readable? For scanned PDFs: brew install tesseract "
        "(Linux: apt install tesseract-ocr)"
    )


def _page_label(pdf_path: Path, idx: int) -> str | None:
    """PDF page label of a page (such as "iv"), if the document defines any."""
    try:
        import fitz
        with fitz.open(str(pdf_path)) as pdf:
            return pdf[idx].get_label() or None
    except Exception:
        return None


def get_total_pages(pdf_path: Path) -> int:
    """Get total number of pages in PDF."""
    try:
        import fitz
        pdf = fitz.open(str(pdf_path))
        count = len(pdf)
        pdf.close()
        return count
    except ImportError:
        pass

    try:
        from pypdf import PdfReader
        reader = PdfReader(str(pdf_path))
        return len(reader.pages)
    except ImportError:
        pass

    raise RuntimeError("Neither PyMuPDF nor pypdf installed. Please activate the venv.")


def _resolve_output(pdf_path: Path, output: Path | None, batch: bool) -> Path | None:
    """
    Determine the target path for a file.

    Single file: -o (file) or None (STDOUT).
    Batch: -o is taken as the output directory; without -o <name>.txt is
    created next to the source.
    """
    if not batch:
        return output
    if output is not None:
        output.mkdir(parents=True, exist_ok=True)
        return output / (pdf_path.stem + ".txt")
    return pdf_path.with_suffix(".txt")


def process_pdf(pdf_path: Path, out_path: Path | None, args: argparse.Namespace) -> int:
    """Converts a single PDF. Returns 0 on success, otherwise 1."""
    if not pdf_path.exists():
        print(f"Error: file not found: {pdf_path}", file=sys.stderr)
        return 1

    if pdf_path.suffix.lower() != ".pdf":
        print(f"Warning: file has no .pdf extension: {pdf_path}", file=sys.stderr)

    label = f"[{pdf_path.name}] " if len(args.pdf_paths) > 1 else ""

    try:
        pages = None
        if args.pages:
            total_pages = get_total_pages(pdf_path)
            pages = parse_page_range(args.pages, total_pages)

            if not pages:
                print(f"Error: invalid page range: {args.pages}", file=sys.stderr)
                return 1

            if not args.quiet:
                print(f"{label}Extracting pages {min(pages)+1}-{max(pages)+1} "
                      f"of {total_pages}...", file=sys.stderr)
        elif not args.quiet:
            total_pages = get_total_pages(pdf_path)
            print(f"{label}Extracting {total_pages} pages...", file=sys.stderr)

        text = extract_text(
            pdf_path,
            pages,
            ocr=not args.no_ocr,
            lang=args.lang,
            quiet=args.quiet,
            clean=args.clean,
            page_markers=args.page_markers,
        )

        if out_path is not None:
            out_path.write_text(text, encoding="utf-8")
            if not args.quiet:
                print(f"Text written to: {out_path}", file=sys.stderr)
        else:
            print(text)

        return 0

    except Exception as e:
        print(f"Error ({pdf_path.name}): {e}", file=sys.stderr)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(
        description="PDF to text conversion (with automatic OCR fallback)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s document.pdf                    # whole PDF -> STDOUT
  %(prog)s document.pdf -o output.txt      # whole PDF -> file
  %(prog)s *.pdf                           # batch: <name>.txt next to each source
  %(prog)s *.pdf -o txt/                   # batch: into directory txt/
  %(prog)s document.pdf --pages 1-5        # pages 1-5
  %(prog)s document.pdf --pages 3          # page 3 only
  %(prog)s document.pdf --pages 5-         # from page 5 to the end
  %(prog)s scan.pdf --lang deu             # OCR in German
  %(prog)s document.pdf --no-ocr           # disable the OCR fallback
  %(prog)s script.pdf --clean -o script.txt  # running text without headers/hyphenation
  %(prog)s script.pdf --clean --page-markers # plus [Page N] before every page
        """
    )

    parser.add_argument("pdf_paths", type=Path, nargs="+", metavar="pdf",
                        help="path(s) to the PDF file(s)")
    parser.add_argument("-o", "--output", type=Path,
                        help="single file: output file (default: STDOUT). "
                             "Several files: output directory (default: next to the source).")
    parser.add_argument("--pages", type=str,
                        help='page range (such as "1-5", "3", "5-")')
    parser.add_argument("--lang", type=str, default="eng",
                        help="Tesseract OCR language (default: eng, such as deu, fra)")
    parser.add_argument("--no-ocr", action="store_true",
                        help="disable the Tesseract OCR fallback")
    parser.add_argument("--clean", action="store_true",
                        help="clean up the layout: remove headers and footers, join "
                             "paragraphs, resolve hyphenation, footnote digits as [n], "
                             "tables as Markdown")
    parser.add_argument("--page-markers", action="store_true",
                        help='put a line "[Page N]" before every page '
                             "(with --clean: printed page number)")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="print no status messages")
    parser.add_argument("--version", action="version", version="%(prog)s 1.4.0")

    args = parser.parse_args()

    batch = len(args.pdf_paths) > 1
    exit_code = 0
    for pdf_path in args.pdf_paths:
        out_path = _resolve_output(pdf_path, args.output, batch)
        if process_pdf(pdf_path, out_path, args) != 0:
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
