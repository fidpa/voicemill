"""
test_readaloud.py - read-aloud text and check against expected output

Produces the test PDF (sample_pdf.py), sends it through readaloud.py like narrate.sh
does, then through check.py, and compares both outputs character by character with
tests/expected/. Narration stays out: it needs MLX and about 3 GB of models, the
read-aloud text only PyMuPDF.

Usage:
    .venv/bin/python -m unittest discover -s tests -v
    UPDATE_EXPECTED=1 .venv/bin/python -m unittest discover -s tests

UPDATE_EXPECTED=1 rewrites the expected output after an intended change to the
read-aloud text. Read the difference with git diff afterwards: every changed line
must be exactly that change, otherwise it is a bug.
"""

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from sample_pdf import generate, generate_pages, grid, scan

REPO = Path(__file__).resolve().parent.parent
EXPECTED = REPO / "tests" / "expected"
UPDATE = os.environ.get("UPDATE_EXPECTED") == "1"


def _tool(name: str, *args: str) -> str:
    run = subprocess.run([sys.executable, str(REPO / "tools" / name), *args],
                         capture_output=True, text=True, check=False)
    if run.returncode != 0:
        raise AssertionError(f"{name} ended with {run.returncode}:\n{run.stderr}")
    return run.stdout


class ReadAloud(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        pdf = tmp / "sample.pdf"
        generate(pdf)
        cls.readaloud_path = tmp / "sample_readaloud.txt"
        _tool("readaloud.py", str(pdf), "-o", str(cls.readaloud_path))

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _compare(self, actual: str, file: str) -> None:
        path = EXPECTED / file
        if UPDATE:
            path.write_text(actual, encoding="utf-8")
            return
        self.assertEqual(path.read_text(encoding="utf-8"), actual)

    def test_readaloud(self) -> None:
        self._compare(self.readaloud_path.read_text(encoding="utf-8"), "readaloud.txt")

    def test_check(self) -> None:
        self._compare(_tool("check.py", str(self.readaloud_path)), "check.txt")


def _paragraph(marker: str) -> str:
    return (f"<p>{marker} this paragraph begins. It is long enough for the page to count as a page "
            "with text, and it ends with a period.</p>")


class NothingGetsLost(unittest.TestCase):
    """Text the read-aloud text once left out without a message, per case with its own PDF."""

    def _run(self, pages: list, **environment: str) -> tuple[str, str]:
        """Read-aloud text and messages for a PDF from these pages."""
        with tempfile.TemporaryDirectory() as tmp:
            pdf, target = Path(tmp) / "case.pdf", Path(tmp) / "case.txt"
            generate_pages(pdf, pages)
            run = subprocess.run(
                [sys.executable, str(REPO / "tools" / "readaloud.py"), str(pdf),
                 "-o", str(target)],
                capture_output=True, encoding="utf-8", check=False,
                env={**os.environ, "PYTHONUTF8": "1", **environment})
            self.assertEqual(run.returncode, 0, run.stderr)
            return target.read_text(encoding="utf-8"), run.stderr

    def _contains(self, text: str, *places: str) -> None:
        for place in places:
            with self.subTest(place=place):
                self.assertEqual(text.count(place), 1, text)

    def test_glossary_in_the_table_of_contents(self) -> None:
        for dots in (" ............ ", " "):
            with self.subTest(dots=dots):
                text, message = self._run([
                    "<h1>Manual for Operation</h1>" + _paragraph("Up front"),
                    "<h1>Contents</h1>" + "".join(
                        f"<p>{title}{dots}{page}</p>"
                        for title, page in (("Introduction", 3), ("Operation", 4),
                                            ("Glossary", 5))),
                    "<h1>Introduction</h1>" + _paragraph("At first"),
                    "<h1>Operation</h1>" + _paragraph("After that"),
                    "<h1>Glossary</h1><p>File: a collection of papers.</p>"])
                self._contains(text, "At first this paragraph", "After that this paragraph")
                self.assertNotIn("collection of papers", text)
                self.assertRegex(message,
                                 r'Left out from "Glossary" \(PDF page 5\) on: \d+ words')

    def test_sentence_with_glossary_at_the_start(self) -> None:
        text, message = self._run([
            "<h1>Guide</h1>",
            "<h1>1 Introduction</h1>" + _paragraph("At first")
            + "<p>Glossary terms help with reading.</p>",
            "<h1>2 Operation</h1>" + _paragraph("After that")])
        self._contains(text, "Glossary terms help with reading.", "Chapter 2: Operation.",
                       "After that this paragraph")
        self.assertNotIn("Left out from", message)

    def test_directory_before_the_text_without_chapter_numbers(self) -> None:
        text, _ = self._run([
            "<h1>Manual</h1>",
            "<h1>List of Abbreviations</h1><p>EHR: electronic health record</p>",
            "<h1>Introduction</h1>" + _paragraph("At first") * 3,
            "<h1>Operation</h1>" + _paragraph("After that")])
        self._contains(text, "After that this paragraph")

    def test_footnote_is_no_first_chapter(self) -> None:
        def footnotes(*lines: str):
            def draw(page) -> None:  # without a rule, so that the footnotes stay in the text
                for k, line in enumerate(lines):
                    page.insert_text((70, 735 + 30 * k), line, fontsize=9)
            return draw
        # Without a period at the end a footnote looks like a heading
        for name, on_three, on_four in (
                ("one per page", ["1 See Miller, The Harbor."], ["2 See Smith, The Quay."]),
                ("without a period", ["1 Miller, The Harbor, page 14 f", "2 Smith, The Quay"],
                 [])):
            with self.subTest(name=name):
                text, message = self._run([
                    "<h1>The History of the Harbor</h1>", _paragraph("At first"),
                    [_paragraph("Halfway"), footnotes(*on_three)],
                    [_paragraph("Finally"), footnotes(*on_four)]])
                self._contains(text, "At first this paragraph", "Halfway this paragraph",
                               "Finally this paragraph")
                self.assertNotIn("Left out", message)

    def test_sentence_with_one_at_the_start(self) -> None:
        text, _ = self._run([
            "<h1>The Hall</h1>", _paragraph("At first"),
            "<p>1 May 1950 was the opening day of the hall, the city paid for half of it.</p>"])
        self._contains(text, "At first this paragraph", "May 1950")

    def test_start_at_the_first_chapter_stays_and_is_reported(self) -> None:
        for second in ("<h2>1.1 Occasion</h2>", "<h1>2 What Comes Next?</h1>"):
            with self.subTest(second=second):
                text, message = self._run([
                    "<h1>Guide</h1>", "<h1>Preface</h1><p>Thanks go to all helpers.</p>",
                    "<h1>1 What Is an Archive?</h1>" + _paragraph("At first"),
                    second + _paragraph("After that")])
                self.assertNotIn("helpers", text)
                self._contains(text, "1 What Is an Archive?", "After that this paragraph")
                self.assertRegex(message, r'Left out before "1 What Is an Archive\?" '
                                          r"\(PDF page 3\): 7 words")

    def test_text_beside_a_table(self) -> None:
        def table(page) -> None:
            grid(page, [70, 170, 270], [300, 330, 360, 390])
            for k, line in enumerate([("Place", "Amount"), ("Dover", "12"), ("Hull", "30")]):
                for x, word in zip((75, 175), line, strict=True):
                    page.insert_text((x, 320 + 30 * k), word, fontsize=10)
            page.insert_text((300, 320), "Beside it stands a note.", fontsize=10)
            page.insert_text((300, 440), "Below it goes on.", fontsize=10)
        text, _ = self._run([[_paragraph("At first"), table]])
        self._contains(text, "At first this paragraph", "Place: Hull. Amount: 30.",
                       "Beside it stands a note.", "Below it goes on.")

    def test_notice_box_from_one_row(self) -> None:
        def box(page) -> None:
            grid(page, [70, 170, 420], [300, 330, 360], merged=True)
            page.insert_text((75, 320), "Important", fontsize=10)
            page.insert_text((175, 320), "The emergency exit stays clear.", fontsize=10)
            page.insert_text((175, 350), "That applies at night too.", fontsize=10)
        text, _ = self._run([[_paragraph("At first"), box]])
        self._contains(text, "Important. The emergency exit stays clear. That applies at night too.")

    def test_numbers_from_a_chart_fall_away(self) -> None:
        def bars(page) -> None:
            grid(page, [70, 170, 420], [300, 330, 360], merged=True)
            page.insert_text((75, 320), "3.7 %", fontsize=10)
            page.insert_text((175, 320), "22.1 %", fontsize=10)
            page.insert_text((175, 350), "34.6 %", fontsize=10)
        text, _ = self._run([[_paragraph("At first"), bars]])
        self.assertNotIn("34.6", text)

    def test_heading_before_a_sentence_about_a_figure(self) -> None:
        text, _ = self._run([
            _paragraph("At first") + "<h2>Results of the Survey</h2>"
            "<p>Figure 3 shows that satisfaction rose.</p>"
            "<h2>Input Layer</h2><p>Figure 4: Structure of the network</p>"
            + _paragraph("Afterwards") + "<h2>Hidden Layer</h2>"
            "<p>Figure 5 Flow in the network</p>"])
        self._contains(text, "Results of the Survey. Figure 3 shows",
                       "Figure 4: Structure", "Figure 5 Flow")
        self.assertNotIn("Layer", text)

    def _pages_with_margin(self, count: int, margin, depth=lambda k: 752) -> str:
        """Pages with a last line at height depth(k); margin(k) names further (x, y, text)."""
        def page(k: int):
            def draw(sheet) -> None:
                sheet.insert_text((70, depth(k)), f"Last line {k} belongs to the text.",
                                  fontsize=11)
                for x, y, text in margin(k):
                    sheet.insert_text((x, y), text, fontsize=9)
            return [_paragraph(f"Page{k}"), draw]
        return self._run([page(k) for k in range(1, count + 1)])[0]

    def test_last_line_before_footnotes(self) -> None:
        # Per page the next number: it counts along like a page number, but stands before text.
        # On pages without a footnote the running text reaches lower than their number elsewhere
        text = self._pages_with_margin(5, lambda k: [
            (500, 50, f"Page {k}"),
            *([(70, 756, str(k + 3)), (95, 756, "Miller, The Harbor.")] if k < 4 else [])],
            depth=lambda k: 730 if k < 4 else 775)
        self._contains(text, *(f"Last line {k} belongs" for k in range(1, 6)))
        self.assertNotIn("Page 4", text)

    def test_last_line_before_numbers_of_a_table(self) -> None:
        values = [40, 7, 95, 23, 61, 12, 88, 5, 34, 70, 19, 52]
        text = self._pages_with_margin(12, lambda k: [(500, 756, str(values[k - 1]))],
                                       depth=lambda k: 775)
        self._contains(text, *(f"Last line {k} belongs" for k in range(1, 13)))

    def _with_rule(self, draw) -> tuple[str, str]:
        """Two pages of running text in 11 point, on the second one the test case draws."""
        return self._run([_paragraph("At first"), [_paragraph("Halfway"), draw]])

    def test_footnotes_below_a_drawn_rule_fall_away(self) -> None:
        def footnotes(page, y: int = 690) -> None:
            page.insert_text((70, y + 15), "3", fontsize=5)
            page.insert_text((90, y + 17), "See Miller, The Harbor, p. 14.", fontsize=8)
            page.insert_text((90, y + 29), "There also on the quay wall.", fontsize=8)

        def line(page) -> None:
            page.draw_line((70, 690), (180, 690))
            footnotes(page)

        def flat_rectangle(page) -> None:
            page.draw_rect((70, 690, 180, 690.7), fill=(0, 0, 0), width=0)
            footnotes(page)
        for rule in (line, flat_rectangle):
            with self.subTest(rule=rule.__name__):
                text, message = self._with_rule(rule)
                self._contains(text, "At first this paragraph", "Halfway this paragraph")
                self.assertNotIn("Miller", text)
                self.assertNotIn("quay wall", text)
                self.assertIn("Left out as footnotes: 13 words on 1 page\n", message)

    def test_other_strokes_do_not_end_the_page(self) -> None:
        def line(page, x: int, y: int, text: str, size: int = 8) -> None:
            page.insert_text((x, y), text, fontsize=size)

        def running_text_below(page) -> None:
            page.draw_line((70, 600), (180, 600))
            line(page, 70, 617, "3 crates stood on the quay.")
            line(page, 70, 650, "Stays in the text.", 11)

        def second_column(page) -> None:
            page.draw_line((70, 600), (180, 600))
            line(page, 70, 617, "3 See Miller.")
            line(page, 320, 640, "Stays in the text.", 11)

        def no_number(page) -> None:
            page.draw_line((70, 600), (180, 600))
            line(page, 70, 617, "Stays in the text.")

        def number_indented(page) -> None:
            page.draw_line((70, 600), (180, 600))
            line(page, 90, 617, "3 crates. Stays in the text.")

        def long_stroke(page) -> None:
            page.draw_line((70, 600), (525, 600))
            line(page, 70, 617, "3 crates. Stays in the text.")

        def table_line(page) -> None:
            for x in (70, 180):
                page.draw_line((x, 600), (x + 110, 600))
            line(page, 70, 617, "3 crates. Stays in the text.")

        def table_below(page) -> None:
            page.draw_line((70, 600), (180, 600))
            line(page, 70, 617, "3 crates stood on the quay.")
            grid(page, [70, 170, 300], [640, 660, 680])
            for x, y, word in ((75, 654, "Place"), (175, 654, "Position"), (75, 674, "Quay"),
                               (175, 674, "Stays in the text.")):
                line(page, x, y, word)
        for case in (running_text_below, second_column, no_number, number_indented,
                     long_stroke, table_line, table_below):
            with self.subTest(case=case.__name__):
                text, message = self._with_rule(case)
                self._contains(text, "Halfway this paragraph", "Stays in the text.")
                self.assertNotIn("Left out", message)

    def test_value_of_a_page_number(self) -> None:
        sys.path.insert(0, str(REPO / "tools"))
        import pdf_to_text
        for text, value in (("12", 12), ("iv", 4), ("XIV", 14), ("xl", 40), ("viii", 8)):
            with self.subTest(text=text):
                self.assertEqual(pdf_to_text._number_value(text), value)

    def test_page_number_at_the_bottom_falls_away_with_its_footer(self) -> None:
        cases = {
            "arabic": lambda k: [(290, 800, str(k + 6))],
            "roman first": lambda k: [(290, 800, ["iv", "v", "vi"][k - 1] if k < 4
                                       else str(k - 3))],
            "two book pages per page": lambda k: [(150, 800, str(2 * k)),
                                                  (440, 800, str(2 * k + 1))]}
        for name, numbers in cases.items():
            with self.subTest(name=name):
                text = self._pages_with_margin(
                    12, lambda k, numbers=numbers: [*numbers(k), (70, 815, f"Footer {k}")])
                self._contains(text, "Last line 5 belongs")
                self.assertNotIn("Footer", text)
                self.assertNotRegex(text, r"text\. \d")

    @unittest.skipIf(os.name == "nt", "the fake for tesseract is a shell script")
    def test_failed_text_recognition_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "tesseract"
            fake.write_text("#!/bin/sh\necho \"Failed loading language 'eng'\" >&2\nexit 1\n",
                            encoding="utf-8")
            fake.chmod(0o755)
            text, message = self._run(
                [_paragraph("At first")] + [lambda p: scan(p, _paragraph("Scanned"))] * 2,
                PATH=f"{tmp}{os.pathsep}{os.environ['PATH']}")
        self._contains(text, "At first this paragraph")
        self.assertIn("PDF pages without text: 2, 3.", message)
        self.assertIn("tesseract-lang", message)
        self.assertEqual(message.count("Failed loading language 'eng'"), 1, message)


@unittest.skipUnless(os.name == "posix", "needs resource and /dev/stdout")
class WholeOrNotAtAll(unittest.TestCase):
    """narrate.sh goes on using an existing read-aloud text, so no half one may come about."""

    def _run(self, *args: str, at_most: int | None = None) -> subprocess.CompletedProcess:
        def limit() -> None:  # like a full disk: writing fails in the middle of the file
            import resource
            import signal
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (at_most, at_most))
        return subprocess.run([sys.executable, "-B", str(REPO / "tools" / "readaloud.py"),
                               *args], capture_output=True, encoding="utf-8", check=False,
                              timeout=30, preexec_fn=limit if at_most else None)

    def test_abort_while_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source, target = Path(tmp) / "book.txt", Path(tmp) / "book_readaloud.txt"
            source.write_text("The sentence fills space. " * 4000, encoding="utf-8")
            for previous in (None, "corrected by hand"):
                with self.subTest(previous=previous):
                    if previous:
                        target.write_text(previous, encoding="utf-8")
                    run = self._run(str(source), at_most=40960)
                    self.assertEqual(run.returncode, 1, run.stderr)
                    self.assertIn("Error (book.txt)", run.stderr)
                    self.assertEqual(target.read_text(encoding="utf-8") if target.exists() else None,
                                     previous)
                    self.assertEqual(len(list(Path(tmp).iterdir())), 2 if previous else 1)
            self.assertEqual(self._run(str(source)).returncode, 0)
            self.assertTrue(target.read_text(encoding="utf-8").endswith("space.\n"))

    def test_output_to_stdout(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "book.txt"
            source.write_text("One sentence.", encoding="utf-8")
            run = self._run(str(source), "-o", "/dev/stdout")
            self.assertEqual((run.returncode, run.stdout), (0, "One sentence.\n"), run.stderr)


class SelectedText(unittest.TestCase):
    """prepare_selected_text for speak.sh --selected: resolve wraps from PDF and mail without
    pulling paragraphs and lists together. The expectation is written by hand."""

    PDF = ("The voice reads the se-\nlected text aloud. This is a paragraph that goes over seve-\n"
           "ral lines and is short at the end.\nA new paragraph begins here and is also long enough "
           "for\ntwo lines.")
    LONG = ("A browser delivers every paragraph as one single line, and that is then often clearly "
            "longer than anything a wrap would produce.")
    CASES: ClassVar[dict] = {
        "PDF with hyphenation": (PDF, [
            "The voice reads the selected text aloud. This is a paragraph that goes over several "
            "lines and is short at the end.",
            "A new paragraph begins here and is also long enough for two lines."]),
        "suspended hyphen and compound": (
            "This concerns economic goods and all the other questions of pre-\n"
            "and post-war history that someone asks in the course of a new AI-\nChatbot.",
            ["This concerns economic goods and all the other questions of pre- and post-war "
             "history that someone asks in the course of a new AI-Chatbot."]),
        "mail with a list": (
            "Hello Mr. Sample,\n\nattached are the documents for the meeting on Monday at nine, "
            "please\nalso bring along:\n- the contract in the signed version together with all "
            "annexes and\n  addenda\n- your ID card\n\nKind regards\nErica",
            ["Hello Mr. Sample,",
             "attached are the documents for the meeting on Monday at nine, please also bring "
             "along:",
             "the contract in the signed version together with all annexes and addenda",
             "your ID card", "Kind regards", "Erica"]),
        "list without bullets": ("Apples\nPears\nCherries and plums",
                                 ["Apples", "Pears", "Cherries and plums"]),
        "list with numbers": (
            "1. The first item fills a whole line and then goes on even further into\nthe "
            "second.\n2. May the second item fill a whole line as well, without any end\n"
            "3. Third",
            ["1. The first item fills a whole line and then goes on even further into the "
             "second.", "2. May the second item fill a whole line as well, without any end",
             "3. Third"]),
        "date at the start of a line": (
            "The next meeting of the committee will probably not take place before\n"
            "3. January this year.",
            ["The next meeting of the committee will probably not take place before 3. January "
             "this year."]),
        # English only: after a full line that ends a sentence only the name of the month decides
        "date after the end of a sentence": (
            "The committee has finally agreed on a date for the next meeting.\n"
            "3. January is the day on which all of the members can take part.",
            ["The committee has finally agreed on a date for the next meeting. 3. January is the "
             "day on which all of the members can take part."]),
        "list entry with March as a verb": (
            "1. Gather all of the members in front of the town hall at noon.\n"
            "2. March together to the old market square and wait there for us.",
            ["1. Gather all of the members in front of the town hall at noon.",
             "2. March together to the old market square and wait there for us."]),
        "overlong address in the paragraph": (
            "More about this is on the page of the manufacturer, which we link here:\n"
            "https://www.example.org/a/long/path/with/many/parts/and/still/more/parts/and/"
            "one/query?one=1&two=2&three=1234567890\nThere you will also find the prices "
            "(https://example.org/prices).",
            ["More about this is on the page of the manufacturer, which we link here: There you "
             "will also find the prices."]),
        "wrapped address": (
            "The source is at https://www.example.org/publications/2026/\n"
            "report_final.pdf?page=3 and was checked on Monday.",
            ["The source is at and was checked on Monday."]),
        "price, date and slash after the address": (
            "The tickets for the whole evening are available at https://example.org/tickets/\n"
            "12.50 euros is the price, everything else is at https://example.org/evening/\n"
            "and/or in the notice next to the door, the cards are valid to https://example.org/\n"
            "31.12.2026 and no longer after that.",
            ["The tickets for the whole evening are available at 12.50 euros is the price, "
             "everything else is at and/or in the notice next to the door, the cards are valid to "
             "31.12.2026 and no longer after that."]),
        "number and dash at the start of a line": (
            "The situation of the workers in the cities is described in detail on page\n"
            "19. It changed fundamentally once more when on this particular evening\n"
            "– as always when it rained – nobody came.",
            ["The situation of the workers in the cities is described in detail on page 19. It "
             "changed fundamentally once more when on this particular evening – as always when it "
             "rained – nobody came."]),
        "address before the greeting": ("See https://example.org/\nGreetings from Bonn",
                                        ["See", "Greetings from Bonn"]),
        "only an address": ("https://www.example.org/a\n", ["https://www.example.org/a"]),
        "one paragraph per line": (f"{LONG}\n{LONG}", [LONG, LONG]),
        "soft hyphen and image": ("steam\U000000adboat\U000000ad\nman \U0000fffc drives",
                                  ["steamboatman drives"]),
        "bullet alone on the line": ("Two things:\n•\nFirst\n•\nSecond",
                                     ["Two things:", "First", "Second"]),
        "line ends of Windows": ("Hello\r\n\r\nWorld", ["Hello", "World"]),
        "empty": (" \n\U0000fffc\n", []),
    }

    def setUp(self) -> None:
        sys.path.insert(0, str(REPO / "tools"))
        import pdf_to_text
        self.prepare = pdf_to_text.prepare_selected_text

    def test_cases(self) -> None:
        for name, (text, expected) in self.CASES.items():
            with self.subTest(name=name):
                self.assertEqual([p for p in self.prepare(text).split("\n\n") if p], expected)

    def test_limits_of_the_line_length(self) -> None:
        # Words of nine letters: 39 and 121 characters are no wrap, 40 and 120 are; from 70 % of
        # the usual length on the paragraph goes on
        def line(n: int) -> str:
            return ("abcdefghi " * 13)[:n - 1].replace(" ", "x") + "z"
        for length, wrapped in ((39, False), (40, True), (120, True), (121, False)):
            with self.subTest(length=length):
                text = self.prepare("\n".join([line(length)] * 3))
                self.assertEqual(text.count("\n\n"), 0 if wrapped else 2)
        for length, goes_on in ((69, False), (70, True)):
            with self.subTest(length=length):
                text = self.prepare("\n".join([line(100), line(length), "End"]))
                self.assertEqual(text.count("\n\n"), 0 if goes_on else 1)

    def test_poem_and_narrow_column_lose_no_word(self) -> None:
        # Known limit: lines of a poem can slip together, then the pause is missing
        for text in ("The evening sinks in silence on the meadow,\nand over field and brook "
                     "there lies a scent,\nold songs are sounding softly from the shadow\nand "
                     "slowly through the gentle air they went.",
                     "The council of the town dis-\ncussed the new bud-\nget on Tuesday."):
            with self.subTest(text=text[:20]):
                self.assertEqual("".join(self.prepare(text).split()),
                                 "".join(text.replace("-\n", "").split()))

    @unittest.skipUnless(importlib.util.find_spec("soundfile"), "numpy and soundfile missing")
    def test_gives_the_chunks_the_service_speaks(self) -> None:
        import speech_service
        for name in ("PDF with hyphenation", "mail with a list", "one paragraph per line"):
            text, expected = self.CASES[name]
            with self.subTest(name=name):
                chunks = speech_service.chunks(self.prepare(text))
                self.assertEqual(sum(end for _, end in chunks), len(expected))
                self.assertEqual(" ".join(s for s, _ in chunks), " ".join(expected))


if __name__ == "__main__":
    unittest.main()
