#!/usr/bin/env python3
"""
readaloud.py - prepare a text (book, article, script) for narrate.sh

Produces from a PDF or from the output of `pdf_to_text.py --clean --page-markers`
a read-aloud text <name>_readaloud.txt that narrate.sh reads cleanly. narrate.sh
calls this itself for PDFs; run it on its own only to check the read-aloud text first.

Usage:
    .venv/bin/python tools/readaloud.py script.pdf            # -> script_readaloud.txt
    .venv/bin/python tools/readaloud.py script.pdf -o read.txt
    ./narrate.sh script_readaloud.txt                          # narrate afterwards

Ported from hoerfassung.py 1.5.0 of Stimmwerk, which was tried on German non-fiction
with numbered sections. The rules here are written for English text. Beside the sample PDF
in tests/, seven public English PDFs (papers, two NIST documents, a court opinion) were
compared with the previous version on 2026-12-24.

What happens:
    - One line per section; headings and paragraphs end with punctuation.
    - Left out: tables of contents, glossary, bibliography, footnotes, page markers,
      URLs. Of the cover page the title lines stay.
    - Written out: abbreviations ("e.g.", "cf.", "pp.", "No. 4", "§ 2"), dates and
      ordinals, slashes, arrows. Every abbreviation period would otherwise be a
      sentence pause.
    - Spelled: acronyms the voice would read as a word ("IT" as "it").
    - Tables as sentences ("Term: ... Explanation: ..."), margin notes as "Note: ...".
    - List items end with a sentence pause; a conjunction at the end ("…, and")
      moves to the start of the next item. After every sentence end there is a
      capital letter.
    - Number ranges with "to" ("pages 8 to 15", "letters a to m").
    - Roman numerals after "Part", "Chapter", "Volume", "Annex" and the like as a
      number word ("Part III" as "Part three").

Checking the result: transcribe the MP3 back with Whisper and compare it with the
spoken text; a speech recognizer often writes back the right spelling even when a word
only sounds roughly right, so listen as well.

Version: 1.1.0
Date: 2026-12-24

Changelog:
    v1.1.0 (2026-12-24): changes of hoerfassung.py 1.5.0 (Stimmwerk v0.56.0): a footnote or
                         sentence with "1 …" no longer counts as the first chapter, an entry
                         "Glossary" in the table of contents no longer ends the text; what is
                         left out before and after the main part and as footnotes stands on
                         stderr. Boxes made of one table row and headings before "Figure 3
                         shows …" stay. The file is written whole or not at all
    v1.0.0 (2026-11-28): English port of hoerfassung.py 1.3.0 (Stimmwerk v0.16.2);
                         German rules (gender forms, case endings, German law codes) and
                         the Piper branch left out, see PORTING.md
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

PDF_TO_TXT = Path(__file__).resolve().parent / "pdf_to_text.py"

# --- Number words ------------------------------------------------------------

_ORD = {1: "first", 2: "second", 3: "third", 4: "fourth", 5: "fifth", 6: "sixth",
        7: "seventh", 8: "eighth", 9: "ninth", 10: "tenth", 11: "eleventh", 12: "twelfth",
        13: "thirteenth", 14: "fourteenth", 15: "fifteenth", 16: "sixteenth",
        17: "seventeenth", 18: "eighteenth", 19: "nineteenth", 20: "twentieth",
        21: "twenty-first", 22: "twenty-second", 23: "twenty-third",
        24: "twenty-fourth", 25: "twenty-fifth", 26: "twenty-sixth",
        27: "twenty-seventh", 28: "twenty-eighth", 29: "twenty-ninth",
        30: "thirtieth", 31: "thirty-first"}
_ADVERB = {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth",
           6: "Sixth", 7: "Seventh", 8: "Eighth", 9: "Ninth", 10: "Tenth"}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"]
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8,
          "ix": 9, "x": 10}
_NUMWORD = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six",
            7: "seven", 8: "eight", 9: "nine", 10: "ten"}


def ordinal(n: int, written: str) -> str:
    """Ordinal as a word; the written form unchanged beyond _ORD."""
    return _ORD.get(n, written)


# --- Replacements --------------------------------------------------------------

# Abbreviations with a period: the period would otherwise cause a pause as a sentence end.
# Order: multi-part before single-part.
_ABBREVIATIONS = [
    (r"e\.\s?g\.", "for example"),
    (r"E\.\s?g\.", "For example"),
    (r"i\.\s?e\.", "that is"),
    (r"I\.\s?e\.", "That is"),
    (r"et al\.", "and others"),
    (r"cf\.", "compare"),
    (r"Cf\.", "Compare"),
    (r"etc\.", "et cetera"),
    (r"vs\.", "versus"),
    (r"approx\.", "approximately"),
    (r"Approx\.", "Approximately"),
    (r"pp\.\s?(?=\d)", "pages "),
    (r"p\.\s?(?=\d)", "page "),
    (r"Nos?\.\s?(?=\d)", "number "),
    (r"ch\.\s?(?=\d)", "chapter "),
    (r"Ch\.\s?(?=\d)", "Chapter "),
    (r"sec\.\s?(?=\d)", "section "),
    (r"Sec\.\s?(?=\d)", "Section "),
    (r"fig\.\s?(?=\d)", "figure "),
    (r"Fig\.\s?(?=\d)", "Figure "),
    (r"vol\.\s?(?=\d)", "volume "),
    (r"Vol\.\s?(?=\d)", "Volume "),
    (r"Art\.\s?(?=\d)", "Article "),
    (r"ed\.", "edition"),
    (r"Dr\.", "Doctor"),
    (r"Prof\.", "Professor"),
    (r"Mr\.", "Mister"),
    (r"Mrs\.", "Missus"),
]

# Acronyms the voice would read as a word ("IT" as "it", "US" as "us"): spell them.
# Unchecked by listening so far; the list grows from listening tests.
_SPELL = {"IT", "US"}

# Compound abbreviations that sound better written out
_EXPAND = [
    (r"\bU\.S\.A\.", "USA"),
    (r"\bU\.S\.", "US"),
    (r"\bU\.K\.", "UK"),
    (r"\bE\.U\.", "EU"),
    (r"\b(\d{1,2})(st|nd|rd|th) c\.", r"\1\2 century"),
    (r"\bTWh\b", "terawatt hours"),
    (r"\bkWh\b", "kilowatt hours"),
    (r"\bR&D\b", "research and development"),
    (r"\bS&P\b", "S and P"),
    (r"\bEUR\s?(\d[\d,.]*)", r"\1 euros"),  # "EUR 50": the amount first, as spoken
    (r"\bEUR\b", "euros"),
    (r"\bUSD\b", "dollars"),
    (r"\bSaaS\b", "software as a service"),
    (r"\bArt (?=\d)", "Art. "),  # period missing in the source
]

_URL_RE = re.compile(r"(?:https?://|www\.)\S+")
_FOOTREF_RE = re.compile(r"\[\d{1,4}(?:\s*[,–-]\s*\d{1,4})*\]")
_HEADING_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2})*)\s+([A-Z\"“].*)$")
_BACK_MATTER_RE = re.compile(
    r"^(Glossary(?:[ :][^.!?]{1,60})?|Bibliography|References|Works Cited|Index|"
    r"List of Abbreviations|Table of Cases)$")
# Caption: a colon or a title after the number. "Figure 3 shows that …" is running text, the
# heading before it has to stay.
_CAPTION_RE = re.compile(r"^(Figure|Table) \d+(:\s|\s+[^a-z\s])")


def _spell_if_listed(word: str) -> str:
    """Spell an acronym if it is in _SPELL."""
    if word not in _SPELL:
        return word
    return _spell(word)


def _spell(word: str) -> str:
    return "-".join(word)


def _date(m: re.Match[str]) -> str:
    year, month, day = m.group(1), int(m.group(2)), int(m.group(3))
    if not (1 <= month <= 12 and 1 <= day <= 31):
        return m.group(0)
    return f"{_MONTHS[month - 1]} {day}, {year}"


def _ordinals(text: str) -> str:
    """Write out ordinals with months and ordinals like "3rd"."""
    months = "|".join(_MONTHS)

    def day_month(m: re.Match[str]) -> str:
        # "3 October" -> "the third of October"
        n = int(m.group(1))
        return f"the {_ORD[n]} of {m.group(3)}" if n in _ORD else m.group(0)
    text = re.sub(rf"(?<![\w.,])(\d{{1,2}})(st|nd|rd|th)? ({months})\b", day_month, text)

    def month_day(m: re.Match[str]) -> str:
        # "October 3", "January 1st" -> "October third", "January first"
        n = int(m.group(2))
        return f"{m.group(1)} {ordinal(n, m.group(2) + (m.group(3) or ''))}"
    text = re.sub(rf"\b({months}) (\d{{1,2}})(st|nd|rd|th)?(?!\d|[:.]\d)", month_day, text)

    def suffixed(m: re.Match[str]) -> str:
        # "3rd edition", "19th century" -> "third edition", "nineteenth century"
        return ordinal(int(m.group(1)), m.group(0))
    return re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", suffixed, text)


_ROMAN_DIGITS = {"I": 1, "V": 5, "X": 10}
_NUMWORD_TEENS = {11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen",
                  16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}
_ROMAN_UNIT = r"(?=[IVX])(?:XX|X?(?:IX|IV|V?I{0,3}))(?![\w-])"
_ROMAN_AFTER = re.compile(
    r"\b(Annex(?:es)?|Appendix|Appendices|Chapters?|Parts?|Volumes?|Books?|Titles?"
    r"|Sections?|Class(?:es)?|Phase|Stage|Act|World War)"
    rf"((?:\s*(?:,|and|to|or)?\s+{_ROMAN_UNIT})+)")


def _roman_value(r: str) -> int:
    vals = [_ROMAN_DIGITS[c] for c in r]
    return sum(-v if i + 1 < len(vals) and v < vals[i + 1] else v for i, v in enumerate(vals))


def _roman_numerals(text: str) -> str:
    """Roman numeral after "Part", "Chapter" and the like as a number word: "Part I" would
    otherwise be read as the pronoun or as a letter."""
    def numword(m: re.Match[str]) -> str:
        n = _roman_value(m.group(0))
        return _NUMWORD.get(n) or _NUMWORD_TEENS.get(n) or m.group(0)

    def repl(m: re.Match[str]) -> str:
        return m.group(1) + re.sub(rf"(?<!\w){_ROMAN_UNIT}", numword, m.group(2))
    return _ROMAN_AFTER.sub(repl, text)


def _arrows(text: str) -> str:
    text = text.replace("\U0000f0e8", " → ").replace("\U0000f0e7", " compared with ")
    # An arrow after a sentence end is an outline mark: leave it out
    text = re.sub(r"([.!?][“\"”)]?)\s*→\s*", r"\1 ", text)
    # Between two single words: "input → output" -> "input to output"
    text = re.sub(r"(?<=\w) → (?=\w+[\s),.;:])(?=(\w+)(?![\w-]))", " to ", text)
    text = re.sub(r"(^|[.!?:]\s+)→\s*", r"\1It follows: ", text)
    return re.sub(r"\s*→\s*", ", so ", text)


def speakable(text: str) -> str:
    """Turn a paragraph into text that can be read aloud."""
    t = _FOOTREF_RE.sub("", text)
    t = re.sub(r"\b(pp|p|No|ch|Ch|Art|Sec)\.(\d)", r"\1. \2", t)  # "p.8"
    t = re.sub(r"(\d)([A-Z][a-z])", r"\1 \2", t)  # "3Section"
    t = _URL_RE.sub("", t)
    t = re.sub(r"\b(available|accessible)\s+(at|here|from)?\s*:?\s*(?=[,.;)]|$)", "", t)
    # Bullets in the middle of a paragraph: read like a comma, after a sentence end and a
    # conjunction ("… oversight and • a …") they fall away
    t = re.sub(r"(?<=[.:;!?])\s*[•◦▪➢►✓]\s+", " ", t)
    t = re.sub(r"\b(and|or)\s+[•◦▪➢►✓]\s+", r"\1 ", t)
    t = re.sub(r",?\s*[•◦▪➢►✓]\s+", ", ", t)
    t = t.replace("*", "")
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", _date, t)
    for pat, rep in _EXPAND:
        t = re.sub(pat, rep, t)
    # "Art. 26ff.", "p. 5 f.": also without a space at the number
    t = re.sub(r"(?<=\d)\s?ff\.", " and following", t)
    t = re.sub(r"(?<=\d)\s?f\.(?=[\s,;)]|$)", " and the next", t)
    for pat, rep in _ABBREVIATIONS:
        t = re.sub(rf"(?<![\w.]){pat}", rep, t)
    t = re.sub(r"\b(AND|OR|NOT|AND NOT)\b", lambda m: m.group(1).lower(), t)
    t = t.replace("\U00002011", "-")
    t = re.sub(r"§§\s*", "sections ", t)
    t = re.sub(r"§\s*", "section ", t)
    # Spell acronyms, also as part of compounds ("US-based")
    t = re.sub(r"(?<![\w-])([A-Z]{2,5})(?=$|[^\w])",
               lambda m: _spell_if_listed(m.group(1)), t)
    t = re.sub(r"(?<![\w])([A-Z]{2,5})(?=-\w)",
               lambda m: _spell_if_listed(m.group(1)), t)
    t = re.sub(r"(?<=-)([A-Z]{2,5})(?=$|[^\w])",
               lambda m: _spell_if_listed(m.group(1)), t)
    # Ordinals, formulas, characters
    t = _roman_numerals(t)
    t = _ordinals(t)
    t = re.sub(r"\(?10\^\{?(\d+)\}?\)?", r"10 to the power of \1", t)
    t = re.sub(r"10([⁰¹²³⁴⁵⁶⁷⁸⁹]+)",
               lambda m: "10 to the power of "
               + m.group(1).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")), t)
    t = re.sub(r"(?<=\d) / (?=\d)", " of ", t)  # "quiz 1 / 4"
    # Ranges with a hyphen or en dash: "pages 8-15", "letters a-m"
    t = re.sub(r"(?<=\d)\s?[–-]\s?(?=\d)", " to ", t)
    t = re.sub(r"\b(letters?) ([a-z])\s?[–-]\s?([a-z])\b", r"\1 \2 to \3", t)
    t = re.sub(r"(?<=\d)\s*/\s*(?=\d)", " slash ", t)
    t = re.sub(r"\bModule (\d+)", lambda m: "Module " + " ".join(m.group(1)), t)
    t = re.sub(r"(\w)-\s*/\s*(\w)", r"\1- or \2", t)
    t = re.sub(r"(\w)\s*/\s*-(\w)", r"\1 or -\2", t)
    t = re.sub(r"\band\s*/\s*or\b", "and or", t)
    t = re.sub(r"\b([A-Z][\w-]*)\s*/\s*(?=[A-Z])", r"\1 and ", t)  # "Russell/Norvig"
    t = re.sub(r"(?<=\w)\s*/\s*(?=\w)", " or ", t)
    t = re.sub(r"\s/\s", " or ", t)
    # List in running text: "or b. known" -> "or letter b: known"
    t = re.sub(r"(\b(?:and|or)|[,;])\s+([a-z])\.\s", r"\1 letter \2: ", t)
    t = _arrows(t)
    t = re.sub(r"\s+=\s+", " means ", t)
    t = re.sub(r"\s+\+\s+", " plus ", t)
    t = re.sub(r"€\s?(\d[\d,.]*)", r"\1 euros", t)
    t = re.sub(r"\$\s?(\d[\d,.]*)", r"\1 dollars", t)
    t = t.replace("&", " and ").replace("€", " euros").replace("™", "")
    t = re.sub(r"\[([^\]]*)\]", r"\1", t)  # insertions in quotes
    t = re.sub(r"[\x00-\x1f|#~^{}\U0000f000-\U0000f0ff…]", " ", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = re.sub(r"\s+([,.;:!?)])", r"\1", t)
    t = re.sub(r"([,;:])\1+", r"\1", t)
    t = re.sub(r",\s*\.", ".", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def _list_marker(p: str) -> str:
    """Make bullets and outline marks at the start of a paragraph speakable."""
    p = re.sub(r"^[•◦▪➢►✓–-]\s+", "", p)
    m = re.match(r"^(\d{1,2})\.\s+(?=\S)", p)
    if m:
        n = int(m.group(1))
        return f"{_ADVERB.get(n, f'Number {n}')}: " + p[m.end():]
    m = re.match(r"^\(?([ivx]{1,4})\)\s+", p)
    if m and m.group(1) in _ROMAN:
        return f"Item {_NUMWORD[_ROMAN[m.group(1)]]}: " + p[m.end():]
    m = re.match(r"^\(?([a-z]{1,2})[.)]\s+", p)
    if m:
        return f"Letter {m.group(1)}: " + p[m.end():]
    return p


def _item_end(text: str) -> tuple[str, str]:
    """
    List items end with a sentence pause in the read-aloud text. A conjunction at the end
    ("…, and") moves to the start of the next item ("And the …"), otherwise a sentence of
    hundreds of words without a pause would result.
    Returns (text_with_sentence_end, conjunction_for_next_item).
    """
    m = re.search(r"[,;]?\s+(and|or|as well as)$", text)
    if m and m.start() > 0 and not re.match(r"^(\w+: )?(and|or|as well as)$", text, re.IGNORECASE):
        return text[:m.start()].rstrip(",; ") + ".", m.group(1).capitalize()
    return re.sub(r"[,;]$", ".", text), ""


def _ends_sentence(p: str) -> bool:
    return bool(re.search(r"[.!?:;“\"”)]$", p))


def _terminate(p: str) -> str:
    p = p.rstrip()
    if not p:
        return p
    if p.endswith(":"):
        return p[:-1] + "."
    # List item in the middle of a sentence ("…, and" / "…;"): read on without a period
    if re.search(r"([,;]|\b(and|or|as well as|respectively))$", p):
        return p
    return p if re.search(r"[.!?]$", p) or re.search(r"[.!?][“\"”)]$", p) else p + "."


# --- Tables ------------------------------------------------------------------------

def _parse_table(block: str) -> tuple[list[str], list[list[str]]]:
    rows = [[c.strip() for c in ln.strip().strip("|").split("|")]
            for ln in block.splitlines() if ln.strip() and not re.match(r"^\|[-|]+\|$", ln)]
    header, body = rows[0], rows[1:]
    # Header row that the table detection split ("Interpreta-" / "tion")
    if body and any(re.search(r"[^\W\d_]-$", h) for h in header):
        header = [_join_hyphenated(h, c) for h, c in zip(header, body[0], strict=False)]
        body = body[1:]
    return header, body


def _join_hyphenated(left: str, right: str) -> str:
    """Resolve hyphenation between two cell fragments ("AI-" + "Act" stays)."""
    if not right:
        return left
    if re.search(r"[^\W\d_]-$", left):
        return left[:-1] + right if right[:1].islower() else left + right
    return f"{left} {right}".strip()


def _table_text(header: list[str], rows: list[list[str]]) -> str:
    if not rows:
        # Notice box: only one row, the table detection takes it for the header. Without a
        # word these are numbers from a chart, which fall away.
        if not any(re.search(r"[^\W\d_]{3,}", c) for c in header):
            return ""
        return " ".join(_terminate(speakable(c)) for c in header if c)
    sentences = []
    for row in rows:
        parts = []
        for h, c in zip(header, row, strict=False):
            if not c:
                continue
            c = _terminate(speakable(c))
            parts.append(f"{speakable(h)}: {c}" if h else c)
        if parts:
            sentences.append(" ".join(parts))
    return " ".join(sentences)


# --- Sentence starts -----------------------------------------------------------

def _sentence_case(line: str) -> str:
    """Every sentence starts with a capital letter; list items often start in lower case."""
    return " ".join(s[:1].upper() + s[1:] for s in re.split(r"(?<=[.!?])\s+", line))


# --- Document ------------------------------------------------------------------

def _toc_line(p: str) -> bool:
    return bool(re.search(r"(\.{2,}|…)\s*[\dIVXivx]+$|\s\d+$", p))


def _chapter_title(p: str, num: str) -> bool:
    """Heading "<num> Title", no entry in the table of contents and no whole sentence."""
    return (re.match(rf"^{re.escape(num)}\s+[A-Z]", p) is not None and len(p) < 220
            and not re.search(r"[.!]$", p) and not _toc_line(p))


def _main_part(flat: list[tuple[int, str]]) -> tuple[int | None, int]:
    """
    Limits of the main part in the paragraphs (page, text): start or None, end.

    It starts with "1 Title" if "1.1 Title" follows or, after some text, "2 Title".
    Otherwise "1 …" can also be a footnote or a sentence ("1 May 1950 was …"; two footnotes
    stand directly below each other), and the text stays whole. It ends with the glossary,
    the index or another directory. Without numbered chapters a directory in the first
    quarter does not count: there it stands before the text, and the whole book would fall
    away with it.
    """
    start = next((k for k, (pi, p) in enumerate(flat)
                  if pi > 0 and _chapter_title(p, "1")
                  and (any(_chapter_title(q, "1.1") for _, q in flat[k + 1:])
                       or any(_chapter_title(q, "2") for _, q in flat[k + 2:]))),
                 None)
    total = sum(len(p) for _, p in flat)
    seen = 0
    for k, (_, p) in enumerate(flat):
        if (k > (start or 0) and _BACK_MATTER_RE.match(p) and not _toc_line(p)
                and (start is not None or 4 * seen >= total)):
            return start, k
        seen += len(p)
    return start, len(flat)


def _report_skipped(flat: list[tuple[int, str]], start: int, end: int, labels: list[str]) -> None:
    """Name on stderr what falls away before and after the main part, with the words of the original."""
    def words(part: list[tuple[int, str]]) -> int:
        return sum(len(p.split()) for _, p in part)

    def place(k: int) -> str:
        pi, p = flat[k]
        return f'"{p[:60]}"' + (f" ({labels[pi]})" if labels else "")

    if start:
        print(f"Left out before {place(start)}: {words(flat[:start])} words, "
              "the title of the cover page stays", file=sys.stderr)
    if end < len(flat):
        print(f"Left out from {place(end)} on: {words(flat[end:])} words", file=sys.stderr)


def convert(source: str) -> str:
    """Turn text from `pdf_to_text.py --clean --page-markers` into the read-aloud text."""
    labels = re.findall(r"^\[((?:PDF page|Page) [^\]]+)\]\s*$", source, flags=re.M)
    has_markers = bool(labels)
    pages = re.split(r"^\[(?:PDF page|Page) [^\]]+\]\s*$", source, flags=re.M)
    pages = [[p.strip() for p in pg.split("\n\n") if p.strip()] for pg in pages]
    if has_markers:
        if pages[0]:
            labels.insert(0, "before the first page marker")
        else:
            pages = pages[1:]

    # Cut off footnotes (from the footnote rule on)
    bodies = []
    footnote_pages = footnote_words = 0
    for pg in pages:
        cut = next((k for k, p in enumerate(pg) if re.match(r"^_{5,}$", p)), len(pg))
        bodies.append(pg[:cut])
        if cut < len(pg):
            footnote_pages += 1
            footnote_words += sum(len(p.split()) for p in pg[cut + 1:])
    if footnote_pages:
        print(f"Left out as footnotes: {footnote_words} words on {footnote_pages} "
              f"{'page' if footnote_pages == 1 else 'pages'}", file=sys.stderr)

    flat = [(pi, p) for pi, pg in enumerate(bodies) for p in pg]
    # Without page markers or numbered sections: the whole text, no cover page
    start, end = _main_part(flat)
    cover = bodies[0] if has_markers and start is not None else []
    start = start or 0
    _report_skipped(flat, start, end, labels)
    body = flat[start:end]

    # Join paragraphs, tables and margin notes across page breaks
    items: list[dict[str, Any]] = []
    for pi, p in body:
        if p.startswith("|"):
            header, rows = _parse_table(p)
            prev = items[-1] if items else None
            if prev and prev["kind"] == "table" and prev["header"] == header:
                for row in rows:  # continuation on a new page
                    if row and not row[0] and prev["rows"]:
                        prev["rows"][-1] = [f"{a} {b}".strip()
                                            for a, b in zip(prev["rows"][-1], row, strict=False)]
                    else:
                        prev["rows"].append(row)
            else:
                items.append({"kind": "table", "header": header, "rows": rows, "page": pi})
            continue
        if _CAPTION_RE.match(p):
            # Labels from the figure itself ("Deep", "Input Layer"): short paragraphs
            # without punctuation right before the caption fall away
            while (items and items[-1]["kind"] == "para" and items[-1]["page"] == pi
                   and len(items[-1]["text"]) <= 60
                   and not re.search(r"[.!?:;“\")]$", items[-1]["text"])
                   and _list_marker(items[-1]["text"]) == items[-1]["text"]):
                items.pop()
            p = re.sub(r"^(.{10,}?)\s+\1$", r"\1", p)  # caption extracted twice
            items.append({"kind": "caption", "text": p, "page": pi})
            continue
        if p.startswith("[Margin note:"):
            items.append({"kind": "note", "text": p[len("[Margin note:"):-1].strip(), "page": pi})
            continue
        m = _HEADING_RE.match(p)
        if m and len(p) < 220 and not re.search(r"[.!?]$", p) and int(m.group(1).split(".")[0]) <= 20:
            items.append({"kind": "heading", "num": m.group(1), "text": m.group(2), "page": pi})
            continue
        # Paragraph across pages: predecessor without a sentence end on the previous page
        last_para = next((it for it in reversed(items) if it["kind"] == "para"), None)
        between = items[items.index(last_para) + 1:] if last_para else []
        if (last_para and last_para["page"] < pi and not _ends_sentence(last_para["text"])
                and all(it["kind"] in ("note", "caption") for it in between)):
            prev = last_para["text"]
            if re.search(r"[^\W\d_]-$", prev) and p[:1].islower() and \
                    not re.match(r"(and|or|as well as)\b", p):
                last_para["text"] = prev[:-1] + p
            else:
                last_para["text"] = prev + " " + p
            last_para["page"] = pi
            continue
        items.append({"kind": "para", "text": p, "page": pi})

    # Output: one line per section
    carry = ""  # conjunction from the end of a list item for the next one
    lines: list[list[str]] = [[_terminate(". ".join(speakable(c) for c in cover))] if cover else []]
    for it in items:
        if it["kind"] == "heading":
            level = it["num"].count(".")
            label = "Chapter" if level == 0 else "Section"
            title = _terminate(speakable(_FOOTREF_RE.sub("", it["text"])))
            lines.append([f"{label} {it['num']}: {title}"])
        elif it["kind"] == "caption":
            lines[-1].append(_terminate(speakable(it["text"])))
        elif it["kind"] == "note":
            lines[-1].append(_terminate(f"Note: {speakable(it['text'])}"))
        elif it["kind"] == "table":
            lines[-1].append(_table_text(it["header"], it["rows"]))
        else:
            is_item = _list_marker(it["text"]) != it["text"]
            text = speakable(_list_marker(it["text"]))
            if carry and text:
                text = f"{carry} {text[0].lower()}{text[1:]}"
                carry = ""
            if not text:
                continue
            if is_item:
                text, carry = _item_end(text)
                if not carry and text.lower().endswith((" and", " or", " as well as")):
                    lines[-1].append(text)  # list item only "And": read on
                    continue
            lines[-1].append(_terminate(text))
    return "\n".join(_sentence_case(" ".join(x for x in ln if x))
                     for ln in lines if ln) + "\n"


def _source_text(path: Path) -> str:
    """Input text; PDFs go through pdf_to_text.py --clean --page-markers first."""
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / (path.stem + ".txt")
        subprocess.run([sys.executable, str(PDF_TO_TXT), str(path), "--clean", "--page-markers", "-q",
                        "--lang", "eng",  # OCR of scans in English
                        "-o", str(out)], check=True)
        return out.read_text(encoding="utf-8")


def _write_whole(target: Path, text: str) -> None:
    """
    Write whole or not at all: narrate.sh goes on using an existing read-aloud text without
    looking at it, half a one would give an audiobook that ends in the middle of the text.
    """
    if target.exists() and not target.is_file():  # /dev/stdout: nothing to rename
        target.write_text(text, encoding="utf-8")
        return
    part = target.with_name(f"{target.name}.{os.getpid()}.tmp")
    try:
        part.write_text(text, encoding="utf-8")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Prepare a text (PDF or pdf_to_text --clean) for narrate.sh",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s script.pdf                 # -> script_readaloud.txt
  %(prog)s script.txt                 # input from pdf_to_text.py --clean --page-markers
  %(prog)s script.pdf -o read.txt     # own output path
  %(prog)s scripts/*/*.pdf            # batch
  ./narrate.sh script_readaloud.txt   # narrate afterwards
""")
    ap.add_argument("sources", type=Path, nargs="+", metavar="file",
                    help="PDF or text from pdf_to_text.py --clean --page-markers")
    ap.add_argument("-o", "--output", type=Path,
                    help="output file (only with exactly one input; default <name>_readaloud.txt)")
    ap.add_argument("--version", action="version", version="%(prog)s 1.1.0")
    args = ap.parse_args()

    if args.output and len(args.sources) > 1:
        ap.error("-o/--output is only allowed with exactly one input file")

    rc = 0
    for source in args.sources:
        if not source.is_file():
            print(f"Error: file not found: {source}", file=sys.stderr)
            rc = 1
            continue
        target = args.output or source.with_name(source.stem + "_readaloud.txt")
        try:
            out = convert(_source_text(source))
            _write_whole(target, out)
        except (subprocess.CalledProcessError, OSError, UnicodeDecodeError) as e:
            print(f"Error ({source.name}): {e}", file=sys.stderr)
            rc = 1
            continue
        print(f"{target}: {len(out.splitlines())} lines, {len(out.split())} words",
              file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
