"""
test_claude_code.py - hook script for Claude Code: find the speech marker, call speak.sh

The speech service is not started. VOICEMILL_DIR points to a directory with a fake
speak.sh that records its arguments and stdin. Standard library only, therefore it also
runs in the CI without MLX.

Usage:
    .venv/bin/python -m unittest tests.test_claude_code -v
"""

import ast
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import symtable
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "integrations" / "claude-code" / "claude_speak.py"
sys.path.insert(0, str(SCRIPT.parent))
# No prestart from the prompt and SessionStart hooks: without VOICEMILL_DIR it started the real
# service with the model, with the HOME of the test (in Stimmwerk on 2026-11-29 two services
# kept running this way for 20 minutes each). The class Prestart turns it on again for itself
os.environ["SPEAK_PRESTART"] = "0"

from claude_speak import (  # noqa: E402
    QUESTION_WHOLE_MAX,
    announcement,
    audible,
    secret_suspected,
    spoken_text,
)

# How the context of the SessionStart hook stands in the transcript of a session
START = {"type": "attachment", "attachment": {"type": "hook_additional_context", "content": [
    "Conversation mode is on in this session from the start (SessionStart hook "
    "of voicemill) …"]}}
# tool_input of a question, as PreToolUse and PermissionRequest deliver it for AskUserQuestion
COLOR = {"questions": [{"question": "Which color?", "header": "Color", "multiSelect": False,
                        "options": [{"label": "Red (Recommended)", "description": "warm"},
                                    {"label": "Blue", "description": "cold"}]}]}


def _moment(offset: float = 0.0) -> str:
    """Timestamp as in a transcript, offset in seconds against now."""
    moment = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=offset)
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _call(ident: str, tool: str, values: dict, offset: float = 0.0) -> dict:
    """Tool call as it stands in the transcript."""
    return {"type": "assistant", "timestamp": _moment(offset),
            "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": ident, "name": tool, "input": values}]}}


def _reply(ident: str, offset: float = 0.0) -> dict:
    """Result of a tool call as it stands in the transcript."""
    return {"type": "user", "timestamp": _moment(offset), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": ident, "content": "ok"}]}}


def _ps_works() -> bool:
    """Whether _is_ours can read a command line. Without both it returns True, and the test
    of the foreign PID would fail without the code being wrong."""
    if Path("/proc/self/cmdline").exists():
        return True
    try:
        return subprocess.run(["ps", "-p", str(os.getpid()), "-o", "command="],
                              capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


PS_WORKS = _ps_works()

# Which speech marker counts: name, answer, spoken text, recognized (marker_find not None).
# Only a recognized marker may be reshaped by the display (marker_as_quote, QUOTE_CASES)
FENCE3 = "```"
MARKER_CASES = (
    ("simple", "Text\n\n<!-- speak: Done. -->", "Done.", True),
    ("multiline", "Table\n\n<!-- speak:\n  First sentence.\n  Second sentence.\n-->",
     "First sentence. Second sentence.", True),
    ("stimmwerk", "Text\n<!-- sprechen: The tests are green. -->", "The tests are green.", True),
    ("crlf", "Text\r\n" + FENCE3 + "\r\n<!-- speak: Example. -->\r\n" + FENCE3
     + "\r\n<!-- speak: Real. -->\r\n", "Real.", True),
    ("indented", "- Point\n\n  <!-- speak: In the list. -->\n\nMore text.",
     "In the list.", True),
    ("inline", "Done. <!-- speak: Done. -->", "Done.", True),
    ("mention", "The marker `<!-- speak: … -->` stands at the end.", "", False),
    ("mention-at-end", "It looks like this: `<!-- speak: … -->`", "", False),
    ("mention-open", "The marker `<!-- speak: …` starts like this.\n\n<!-- speak: Real. -->",
     "Real.", True),
    ("open-at-line-start", "Text\n<!-- speak: without an end\nmore text\n\n"
     "<!-- speak: Real. -->", "Real.", True),
    ("mention-after-real", "<!-- speak: Real. -->\nThe marker `<!-- speak: … -->` explains",
     "Real.", True),
    ("quote", "It said so:\n\n> `<!-- speak: Example. -->`\n\nOn.", "", False),
    ("mid-text", "Before <!-- speak: Example. --> and text after it.", "", False),
    ("unclosed-trailing", "Text\n<!-- speak: without an end", "", False),
    ("empty-body", "Text\n<!-- speak: -->", "", True),
    ("fenced", f"Example:\n{FENCE3}\n<!-- speak: Example. -->\n{FENCE3}\nText.", "", False),
    ("fenced-tilde", "~~~\n<!-- speak: Example. -->\n~~~\n", "", False),
    ("fenced-open", f"Text\n{FENCE3}markdown\n<!-- speak: Example. -->", "", False),
    ("fenced-long-fence", f"````\n{FENCE3}\n<!-- speak: Example. -->\n{FENCE3}\n````", "",
     False),
    ("fenced-in-list", f"1. Step\n\n       {FENCE3}\n       <!-- speak: Example. -->\n"
     f"       {FENCE3}\n", "", False),
    ("no-fence-line", f"{FENCE3}x` is no fence\n<!-- speak: Real. -->", "Real.", True),
    ("fenced-then-real", f"{FENCE3}\n<!-- speak: Example. -->\n{FENCE3}\n\n"
     "<!-- speak: Real. -->", "Real.", True),
    ("last-of-many", "<!-- speak: old -->\nText\n<!-- Speak : new -->", "new", True),
    ("with-voice", "Text\n\n<!-- speak lecturer: Done. -->", "Done.", True),
)
# What the hook display makes of a recognized marker, whole text; None: no output, the app shows
# the original. Cases of MARKER_CASES missing here are not recognized
QUOTE_CASES = {
    "simple": "Text\n\n> 🔊 Done.",
    "multiline": "Table\n\n> 🔊 First sentence. Second sentence.",
    "stimmwerk": "Text\n> 🔊 The tests are green.",
    "crlf": "Text\r\n" + FENCE3 + "\r\n<!-- speak: Example. -->\r\n" + FENCE3
            + "\r\n> 🔊 Real.\r\n",
    "indented": "- Point\n\n  > 🔊 In the list.\n\nMore text.",
    # Text before it: a blank line, so that "Done." stays and the quote line is one of its own
    "inline": "Done.\n\n> 🔊 Done.",
    "mention-open": "The marker `<!-- speak: …` starts like this.\n\n> 🔊 Real.",
    # The open comment at the start of a line begins an HTML block that would end at the close
    # of the marker; without the close it would swallow the quote line
    "open-at-line-start": None,
    # Text after it: a blank line, otherwise in Markdown it would still belong to the quote
    "mention-after-real": "> 🔊 Real.\n\nThe marker `<!-- speak: … -->` explains",
    "empty-body": None,
    "no-fence-line": f"{FENCE3}x` is no fence\n> 🔊 Real.",
    "fenced-then-real": f"{FENCE3}\n<!-- speak: Example. -->\n{FENCE3}\n\n> 🔊 Real.",
    "last-of-many": "<!-- speak: old -->\nText\n> 🔊 new",
    # The voice does not appear in the display
    "with-voice": "Text\n\n> 🔊 Done.",
}
# Cases only for the display: name, answer, displayed text or None
QUOTE_EXTRA = (
    ("quote-at-end", "Text\n> <!-- speak: In the quote. -->", None),
    ("tab-at-end", "Text\n\t<!-- speak: Indented. -->", "Text\n> 🔊 Indented."),
    ("text-in-the-line", "<!-- speak: First. --> and on", "> 🔊 First.\n\nand on"),
    ("over-code-block", f"<!-- speak: a\n{FENCE3}\nx\n{FENCE3}\n-->", None),
    # The tone is meant for the service, a vocal sound stays visible
    ("tone", "<!-- speak: [sigh] [serious]: Failed. Good. -->",
     "> 🔊 [sigh] Failed. Good."),
)


def hook_setup():
    """hook_setup.py, bound to the claude_speak of this test process: otherwise a replacement such
    as mock.patch.object(claude_speak, …) would act on another copy, and a test could read the real
    settings.json."""
    import claude_speak
    import hook_setup
    if hook_setup.claude_speak is not claude_speak:
        raise AssertionError("hook_setup uses another copy of claude_speak")
    return hook_setup


def without_id(call: str) -> str:
    """Call of speak.sh without --history-id: its value is the time of the run. That it arrives is
    checked by Pause.test_answer_carries_its_id."""
    return re.sub(r" --history-id \d+-\d+", "", call, count=1)


class Marker(unittest.TestCase):
    def test_cases(self):
        from claude_speak import marker_find
        for name, reply, spoken, recognized in MARKER_CASES:
            with self.subTest(case=name):
                self.assertEqual(spoken_text(reply), spoken)
                self.assertEqual(marker_find(reply) is not None, recognized)

    def test_voice_in_front_of_the_colon(self):
        from claude_speak import marker_voice
        for reply, voice in (("Text\n<!-- speak lecturer: Done. -->", "lecturer"),
                             ("Text\n<!--speak  private-2.b :Done.-->", "private-2.b"),
                             ("Text\n<!-- sprechen lecturer: Fertig. -->", "lecturer"),
                             ("Text\n<!-- speak: Done. -->", ""),
                             # The voice belongs to the marker that counts
                             ("<!-- speak lecturer: old -->\nText\n<!-- speak: new -->", ""),
                             (f"{FENCE3}\n<!-- speak lecturer: Example. -->\n{FENCE3}", ""),
                             ("Text without a marker", "")):
            with self.subTest(reply=reply):
                self.assertEqual(marker_voice(reply), voice)

    def test_quote_line(self):
        from claude_speak import marker_as_quote, marker_locate
        for name, reply, _, recognized in MARKER_CASES:
            with self.subTest(case=name):
                self.assertEqual(name in QUOTE_CASES, recognized)
                self.assertEqual(marker_as_quote(reply), QUOTE_CASES.get(name))
                position = marker_locate(reply)
                if position:
                    # The position fits the original text, also behind code blocks
                    self.assertRegex(reply[position[0]:position[1]], r"(?is)^<!--.*-->$")
        for name, reply, displayed in QUOTE_EXTRA:
            with self.subTest(case=name):
                self.assertEqual(marker_as_quote(reply), displayed)

    def test_markers_in_speak_md_are_examples(self):
        # The rules show the marker in code blocks; the confirmation Claude writes from it is the
        # content of the block without the fence
        text = (SCRIPT.parent / "speak.md").read_text(encoding="utf-8")
        self.assertEqual(spoken_text(text), "")
        block = text.split("Confirm turning it on", 1)[1].split("```")[1]
        self.assertEqual(spoken_text(block), "Conversation mode is on.")

    def test_without_marker_nothing(self):
        self.assertEqual(spoken_text("Just an answer with `code`."), "")
        self.assertEqual(spoken_text(""), "")

    def test_marker_is_found_and_collapsed(self):
        reply = "Table …\n\n<!-- speak:\n  First sentence.\n  Second sentence.\n-->"
        self.assertEqual(spoken_text(reply), "First sentence. Second sentence.")

    def test_marker_of_stimmwerk_counts_too(self):
        self.assertEqual(spoken_text("Text\n<!-- sprechen: The tests are green. -->"),
                         "The tests are green.")
        self.assertEqual(spoken_text("<!-- speak: old -->\n<!-- Sprechen : new -->"), "new")

    def test_last_marker_wins(self):
        self.assertEqual(spoken_text("<!-- speak: old -->\nText\n<!-- Speak : new -->"),
                         "new")


# audible: (name, answer in Markdown, what is read out). Written by hand, not taken from the
# output; paragraphs are separated by a blank line as in the service (qwen.read_paragraphs)
AUDIBLE_CASES = [
    ("marker-gone", "Hello.\n\n<!-- speak: Short. -->", "Hello."),
    ("marker-open", "Hello.\n<!-- speak: without an end", "Hello."),
    ("comment-only-mentioned",
     "It starts with `<!--`.\n\nWarning: Make a backup first.\n\n<!-- speak: Done. -->",
     "It starts with.\n\nWarning: Make a backup first."),
    ("comment-in-the-code-block", "```html\n<!-- open\n```\n\nWarning: Make a backup first.",
     "There is a code block in the text.\n\nWarning: Make a backup first."),
    ("code-blocks-one-sentence", "Before:\n\n```bash\nls -la\n```\n\n~~~\nx\n~~~\nAfter",
     "Before:\n\nThere is a code block in the text.\n\nAfter."),
    ("code-block-open", "Text\n```\nwithout an end",
     "Text.\n\nThere is a code block in the text."),
    ("table-two-columns",
     "| Place | Change |\n|---|---|\n| `docs/a.md` | New |\n| Memory | ✅ |",
     "a: New. Memory: yes."),
    ("table-three-columns",
     "| Item | Effort | Benefit |\n|:--|--:|---|\n| B7 | small | **low** |\n| B8 | | ❌ |",
     "B7. Effort: small. Benefit: low. B8. Benefit: no."),
    ("table-large", "| a | b |\n|---|---|\n" + "| x | y |\n" * 9,
     "There is a table with 9 rows in the text."),
    ("table-escaped-bar", "| a | b |\n|---|---|\n| x \\| y | z |", "x | y: z."),
    ("heading-with-emoji", "## 🖥\U0000FE0F Menu-bar app\nText", "Menu-bar app.\n\nText."),
    ("list", "Two points:\n- first point\n- **second**: bold\n  with continuation\n1. third!",
     "Two points:\n\nfirst point. second: bold with continuation. third!"),
    ("tasks", "- [x] Tests\n- [ ] Docs", "done: Tests. open: Docs."),
    ("link-image-url-footnote",
     "See [the docs](https://x.y/z), ![Image](a.png) and https://a.b/c.[^1]",
     "See the docs, Image and."),
    ("inline-code",
     "In `claude_speak.py:2590` `history_note()` runs with `git log --oneline` and "
     "`a1b2c3d4` at `17:30` the option `--full` and `_private`.",
     "In claude speak history note runs with and at 17:30 the option full and private."),
    ("inline-code-path", "The file `~/.cache/voicemill/history/` and `app/MenuBar.swift`.",
     "The file history and MenuBar."),
    ("inline-code-in-compound", "The two `models--x=y`-dirs and the build-cache-dir.",
     "The two dirs and the build-cache-dir."),
    ("emphasis-and-escaped", "No \\*star\\* and *italic*, __bold__ and ~~gone~~.",
     "No *star* and italic, bold and gone."),
    ("quote-rule-html", "> Quote here\n\n---\n\nLine<br>two <b>bold</b>",
     "Quote here.\n\nLine, two bold."),
    ("arrow-and-quotes", "A → B. He said “Yes.”", "A, B. He said “Yes.”"),
    ("credentials-paragraph",
     "Normal.\n\nThe value is token=ghp_abcdefghijklmnopqrstuvwxyz0123456789.\n\nOn.",
     "Normal.\n\nA paragraph is left out.\n\nOn."),
    ("credentials-table", "| a | b |\n|---|---|\n| Password: secret123 | x |",
     "A paragraph is left out."),
    # The check sees what stands in backticks, and headings too
    ("credentials-inline-code", "The token is `ghp_abcdefghijklmnopqrstuvwxyz0123`.\n\nOn.",
     "A paragraph is left out.\n\nOn."),
    ("credentials-inline-code-password", "The password: `hunter2024x`.",
     "A paragraph is left out."),
    ("credentials-escaped", "Take ghp\\_abcdefghijklmnopqrstuvwxyz0123.",
     "A paragraph is left out."),
    ("credentials-bold", "**Password:** hunter2024x", "A paragraph is left out."),
    ("credentials-heading", "## Password: hunter2024x\n\nOn.",
     "A paragraph is left out.\n\nOn."),
    ("credentials-list", "- first\n- Password: `hunter2024x`", "A paragraph is left out."),
    ("credentials-table-inline-code",
     "| Name | Value |\n|---|---|\n| Password | `hunter2024x` |", "A paragraph is left out."),
    # What _inline_code leaves out anyway does not take the paragraph along
    ("commit-and-long-path-stay",
     "Commit `0123456789abcdef0123456789abcdef01234567` changes "
     "`/opt/Projects/Voicemill2/integrations/MenuBar.swift`.", "Commit changes MenuBar."),
    ("abbreviations", "It works e.g. like this, i.e. well, etc. After that et al.",
     "It works for example like this, that is well, et cetera. After that and others."),
    ("only-code", "```\nx\n```", "There is a code block in the text."),
    ("empty", "<!-- speak: Only the marker. -->", ""),
]


class Audible(unittest.TestCase):
    def test_cases(self):
        for name, reply, expected in AUDIBLE_CASES:
            with self.subTest(case=name):
                self.assertEqual(audible(reply), expected)

    def test_long_answer_with_duration_and_rest(self):
        sentence = "One two three four five six seven eight nine ten."
        text = audible("\n\n".join([sentence] * 70))
        blocks = text.split("\n\n")
        self.assertEqual(blocks[0], "The whole answer, about four minutes.")
        self.assertEqual(blocks[-1], "The rest is in the text.")
        self.assertEqual(sum(len(b.split()) for b in blocks[1:-1]), 600)
        # Below without the rest, from 300 words with the duration
        self.assertNotIn("The rest", audible("\n\n".join([sentence] * 60)))
        self.assertTrue(audible("\n\n".join([sentence] * 30)).startswith("The whole answer, about"))
        self.assertFalse(audible("\n\n".join([sentence] * 29)).startswith("The whole answer"))


class Credentials(unittest.TestCase):
    def test_hits(self):
        for text in ("Take sk-ant-api03-AbCdEfGhIjKlMnOp.", "ghp_abcdefghijklmnopqrstuvwxyz0123",
                     "github_pat_11ABCDEFG0123456789_abc", "glpat-abcdefghijklmnop12",
                     # Put together, so that gitleaks finds no pattern in the source
                     "xoxb-1234567890-abcdef", "AKIA" + "ABCDEFGHIJKLMNOP",
                     "-----BEGIN OPENSSH PRIVATE KEY-----", "Authorization: Bearer abc.def-123456789",
                     "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.sig",
                     "api_key=abc12345def", "Password: Summer2026!", "TOKEN = 'x9y8z7w6v5'",
                     "DB_PASSWORD=hunter2024x", "OPENAI_API_KEY=" + "abcd1234efgh",
                     "SECRET_KEY=" + "abcd1234efgh", "clientSecret: " + "abcd1234efgh",
                     "Userpassword: Summer2026!", '{"password": "hunter2024x"}',
                     "sk_" + "live_abcdefghijklmnop1234", "AIza" + "B1c2D3e4F" * 3 + "g5H6i7J8",
                     "Checksum 0123456789abcdef0123456789abcdef",
                     "String QWxhZGRpbjpvcGVuIHNlc2FtZQ9xYmNkZWZnaGlqa2xtbm9w"):
            self.assertTrue(secret_suspected(text), text)

    def test_ordinary_sentences_pass(self):
        for text in ("The token has expired, please sign in again.", "Token: expired",
                     "The password is in the settings file, not here.",
                     "Version zero point thirty-two is out, twelve percent faster.",
                     "The disk images are ready.", "Bearer token in the header",
                     "The commit is called abc1234.",
                     "Antidisestablishmentarianismsupercalifragilisticexpialidocious"):
            self.assertFalse(secret_suspected(text), text)


class Abort(unittest.TestCase):
    """Sentences of the StopFailure hook; the limit texts are wordings from transcripts of
    November 2026."""

    def _sentence(self, error: str, text: str = "") -> str:
        from claude_speak import abort_sentence
        return abort_sentence({"error": error, "last_assistant_message": text})

    def test_limit_with_time(self):
        for text, expected in (
                ("You've hit your 5-hour limit · resets 11:40pm (Europe/Berlin)",
                 "The five-hour limit is reached. It continues at eleven forty PM."),
                ("You've hit your weekly limit · resets 3am (Europe/Berlin)",
                 "The weekly limit is reached. It continues at three AM."),
                ("You’ve hit your 5-hour limit · resets 1:05pm", "one oh five PM"),
                ("You've hit your 5-hour limit · resets 1am", "at one AM."),
                ("You've hit your 5-hour limit · resets 12am", "at twelve AM."),
                ("You've hit your 5-hour limit · resets 12:30pm", "twelve thirty PM"),
                ("You've hit your 5-hour limit · resets 9:21pm",
                 "nine twenty-one PM"),
                ("You've hit your weekly limit · resets Dec 18 at 2pm (Europe/Berlin)",
                 "The weekly limit is reached. It continues on December eighteenth at two PM."),
                ("You've hit your weekly limit · resets Dec 11 at 10pm (Europe/Berlin)",
                 "on December eleventh at ten PM"),
                ("You've hit your weekly limit · resets Nov 27 at 3am", "on November "
                 "twenty-seventh at three AM"),
                ("You've hit your weekly limit · resets Jan 1 at 12:30am", "on January first at "
                 "twelve thirty AM"),
                ("You've hit your weekly limit · resets Mar 3 at 7am", "on March third"),
                ("You've hit your weekly limit · resets Aug 8 at 7am", "on August eighth"),
                ("You've hit your weekly limit · resets Jul 7 at 7am", "on July seventh"),
                ("You've hit your weekly limit · resets Oct 30 at 7am", "on October thirtieth"),
                ("You've hit your weekly limit · resets Sept 31 at 7am", "on September "
                 "thirty-first")):
            with self.subTest(text=text):
                self.assertIn(expected, self._sentence("rate_limit", text))

    def test_limit_without_time_and_other_errors(self):
        from claude_speak import ABORT_ACCOUNT_SENTENCE, ABORT_OTHER, ABORT_SENTENCES
        limit = ABORT_SENTENCES["rate_limit"]
        for error, text, expected in (
                ("rate_limit", "You've hit your weekly limit · resets Foo 27 at 3am", limit),
                ("rate_limit", "You've hit your weekly limit · resets Dec 32 at 3am", limit),
                ("rate_limit", "You've hit your weekly limit · resets Dec 0 at 3am", limit),
                ("rate_limit", "Usage credits are required for this model", limit),
                ("rate_limit", "Fable 5.2 requires usage credits. Switch to another model, or "
                 "manage usage credits at https://claude.ai/settings/usage, to continue.", limit),
                ("rate_limit", "API Error: Request rejected (429) · Mock 429", limit),
                ("rate_limit", "You've hit your 5-hour limit · resets 13:70pm", limit),
                ("server_error", "", ABORT_SENTENCES["server_error"]),
                ("max_output_tokens", "", ABORT_SENTENCES["max_output_tokens"]),
                ("authentication_failed", "", ABORT_ACCOUNT_SENTENCE),
                ("billing_error", "", ABORT_ACCOUNT_SENTENCE),
                ("unknown", "API Error: 400 Mock 400", ABORT_OTHER),
                ("", "", ABORT_OTHER)):
            with self.subTest(error=error, text=text):
                self.assertEqual(self._sentence(error, text), expected)


class Announcement(unittest.TestCase):
    def test_project_dir_and_smoothed_name(self):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": "/x/repos/voice-mill"}):
            self.assertEqual(announcement({"cwd": "/x/repos/voice-mill/tests"}),
                             "From Voice mill.")

    def test_other_name_from_speak_names(self):
        env = {"SPEAK_NAMES": ".Claude=Control web-shop=Order-Desk broken empty= x=--"}
        with mock.patch.dict(os.environ, env, clear=True):
            for folder, expected in ((".claude", "From Control."), ("claude", "From Claude."),
                                     ("web-shop", "From Order Desk."), ("empty", "From Empty."),
                                     ("x", "From X.")):
                with self.subTest(folder=folder):
                    self.assertEqual(announcement({"cwd": f"/x/{folder}"}), expected)

    def test_without_dir_no_announcement(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(announcement({}), "")

    def test_voice_pairs(self):
        from claude_speak import voice_pairs
        self.assertEqual(voice_pairs(" A=lecturer  b=narrator =x y= z "),
                         ({"a": ("lecturer",), "b": ("narrator",)}, ["=x", "y=", "z"]))
        self.assertEqual(voice_pairs(""), ({}, []))
        # Several voices with commas, empty parts drop out; only commas are not a pair
        self.assertEqual(voice_pairs("a=lecturer,narrator, b=,colleague c=,"),
                         ({"a": ("lecturer", "narrator"), "b": ("colleague",)}, ["c=,"]))


class Defaults(unittest.TestCase):
    """Hook and app name the same default voice, and it lies in the repo. If its recording is
    missing from the commit, app/build.sh does not take it over (git ls-files), and every answer
    would stay silent."""

    def test_default_voice_is_in_the_repo_and_applies_in_the_app_too(self):
        import re

        from claude_speak import LOUDER, TEMPO, VOICE
        repo = SCRIPT.parent.parent.parent
        for suffix in (".wav", ".txt"):
            self.assertTrue((repo / "voices" / f"{VOICE}{suffix}").is_file(), VOICE + suffix)
        identity = (repo / "app" / "Sources" / "voicemill" / "Identity.swift").read_text(
            encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual((values.get("defaultVoice"), values.get("sampleTempo"),
                          values.get("sampleLouder")), (VOICE, TEMPO, LOUDER))

    def test_tempo_values_of_the_app(self):
        # The menu Tempo of the app: nine values 0.05 apart, each valid, the default among them
        # (otherwise the entry "(default)" would be missing), and TEMPO_RANGE as in the service
        import re
        from decimal import Decimal
        from itertools import pairwise

        from claude_speak import TEMPO
        repo = SCRIPT.parent.parent.parent
        identity = (repo / "app" / "Sources" / "voicemill" / "Identity.swift").read_text(
            encoding="utf-8")
        items = re.search(r"static let tempoValues = \[([^\]]*)\]", identity)
        self.assertIsNotNone(items)
        values = re.findall(r'"([^"]*)"', items.group(1))
        self.assertEqual(len(values), 9, values)
        self.assertTrue(all(hook_setup().tempo_valid(v) for v in values), values)
        gaps = {Decimal(b) - Decimal(a) for a, b in pairwise(values)}
        self.assertEqual(gaps, {Decimal("0.05")}, values)
        self.assertIn(TEMPO, values)
        service = (repo / "tools" / "speech_service.py").read_text(encoding="utf-8")
        limits = re.findall(r"if not (\S+) <= (?:args\.)?tempo <= (\S+):", service)
        self.assertEqual(len(limits), 2, limits)
        for low, high in limits:
            self.assertEqual((float(low), float(high)),
                             hook_setup().TEMPO_RANGE)

    def test_values_as_in_the_service(self):
        # Hook script and service are separate; if these values drift apart, check reports "all
        # there", or file takes half a sound for the whole one
        from claude_speak import WHOLE_VARIABLE
        service = (SCRIPT.parent.parent.parent / "tools" / "speech_service.py").read_text(
            encoding="utf-8")
        self.assertIn(f"\nMAX_LOUDER = {hook_setup().LOUDER_RANGE[1]:.1f}", service)
        self.assertIn(f'\nWHOLE_VARIABLE = "{WHOLE_VARIABLE}"', service)

    def test_mute_durations_of_the_app(self):
        # The menu "Mute for" of the app calls key-mute with minutes; the parser must understand
        # every duration, otherwise the entry would end with exit 2
        import re

        from claude_speak import MUTE_DURATION_LIMITS, duration_seconds
        repo = SCRIPT.parent.parent.parent
        identity = (repo / "app" / "Sources" / "voicemill" / "Identity.swift").read_text(
            encoding="utf-8")
        items = re.search(r"static let muteMinutes = \[([^\]]*)\]", identity)
        unit = re.search(r'static let muteUnit = "([^"]*)"', identity)
        self.assertIsNotNone(items)
        self.assertIsNotNone(unit)
        minutes = [int(m) for m in re.findall(r"\d+", items.group(1))]
        self.assertEqual(minutes, [5, 15, 30, 60, 120, 360])
        for m in minutes:
            self.assertEqual(duration_seconds(f"{m}{unit.group(1)}"), m * 60, m)
        # The action for the Shortcuts app refuses other durations itself
        limits = re.search(r"static let muteMinuteLimits = (\d+)\.\.\.(\d+)", identity)
        self.assertIsNotNone(limits)
        self.assertEqual(tuple(int(g) * 60 for g in limits.groups()), MUTE_DURATION_LIMITS)

    def test_every_voice_complete_and_documented(self):
        # Every voice needs recording and text, mono 24 kHz, 10 to 20 seconds (README, "Your
        # own voice"), and stands with its description in the README, in the list of licenses
        # and in the list of included voices in the README of the conversation mode
        import wave

        repo = SCRIPT.parent.parent.parent
        readme = (repo / "README.md").read_text(encoding="utf-8")
        licenses = (repo / "THIRD_PARTY_LICENSES.md").read_text(encoding="utf-8")
        conversation = (repo / "integrations" / "claude-code" / "README.md").read_text(
            encoding="utf-8")
        names = sorted(p.stem for p in (repo / "voices").glob("*.wav"))
        self.assertIn("coworker", names)
        for name in names:
            with self.subTest(voice=name):
                text = (repo / "voices" / f"{name}.txt").read_text(encoding="utf-8").strip()
                self.assertTrue(text)
                with wave.open(str(repo / "voices" / f"{name}.wav"), "rb") as w:
                    self.assertEqual((w.getnchannels(), w.getframerate()), (1, 24000))
                    self.assertTrue(10 <= w.getnframes() / w.getframerate() <= 20)
                # assertTrue instead of assertIn: the message would otherwise print the whole file
                self.assertTrue(f'- `{name}`: "' in readme, "README.md, Your own voice")
                self.assertTrue(f"`voices/{name}.wav`" in licenses, "THIRD_PARTY_LICENSES.md")
                self.assertTrue(f"`{name}`" in conversation, "integrations/claude-code/README.md")

    def test_included_serious_recording_complete(self):
        import wave

        dir = SCRIPT.parent.parent.parent / "voices" / "coworker-young"
        self.assertTrue((dir / "serious.txt").read_text(encoding="utf-8").strip())
        with wave.open(str(dir / "serious.wav"), "rb") as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 24000))
            self.assertTrue(7 <= w.getnframes() / w.getframerate() <= 20)


class ResultOfTheCall(unittest.TestCase):
    """Which call the hook names to the service (--until-result). A wrong match would silence an
    open approval; in doubt it therefore names none."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.VALUES = {"command": "ls"}
        self.tmp = Path(tempfile.mkdtemp(prefix="result"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.file = self.tmp / "session.jsonl"
        self.state: Path | None = None
        self.start = time.time_ns() // 1_000_000

    def _search(self, *entries: dict, wait: float = 0, **extra) -> tuple[str, str | None]:
        """Every search on its own; self.state sets the folder if several belong together."""
        self.file.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
        payload = {"tool_name": "Bash", "tool_input": self.VALUES,
                   "transcript_path": str(self.file), **extra}
        dir = self.state or Path(tempfile.mkdtemp(dir=self.tmp))
        with mock.patch.object(self.c, "state_dir", return_value=dir):
            outcome, result = self.c.result_of_approval(payload, self.start,
                                                        time.monotonic() + wait)
        return outcome, result.get("id")

    def test_one_call_belongs_to_one_approval(self):
        # The first command is approved and still running. Claude is already asking for the
        # second, identical one, but its call is still missing in the transcript: with the ID of
        # the first the open approval would fall silent as soon as the first is finished
        self.state = self.tmp / "state"
        first = _call("toolu_1", "Bash", self.VALUES, -3)
        self.assertEqual(self._search(first), ("found", "toolu_1"))
        self.assertEqual(self._search(first), ("none", None))
        second = _call("toolu_2", "Bash", self.VALUES)
        self.assertEqual(self._search(first, second), ("found", "toolu_2"))

    def test_without_a_note_no_id(self):
        self.state = self.tmp / "file"
        self.state.write_text("", encoding="utf-8")  # no folder possible
        with self.assertLogs(self.c.log, "ERROR"):
            self.assertEqual(self._search(_call("toolu_1", "Bash", self.VALUES)),
                             ("none", None))

    def test_exactly_one_open_call(self):
        new = _call("toolu_new", "Bash", self.VALUES, -0.2)
        # An earlier identical call with a result does not count, even if it was only just now
        self.assertEqual(self._search(_call("toolu_old", "Bash", self.VALUES, -5),
                                      _reply("toolu_old", -4), new), ("found", "toolu_new"))
        # Settled quickly: the result came after the start of the hook, it is its own
        self.assertEqual(self._search(new, _reply("toolu_new", 5)), ("found", "toolu_new"))

    def test_in_doubt_none(self):
        old = _call("toolu_old", "Bash", self.VALUES, -5)
        for name, entries, outcome in (
                ("only the earlier one", (old, _reply("toolu_old", -4)), "none"),
                ("two open ones", (old, _call("toolu_new", "Bash", self.VALUES)), "several"),
                ("too old", (_call("toolu_old", "Bash", self.VALUES, -60),), "none"),
                # The later search also sees what came after this approval
                ("a later one", (_call("toolu_new", "Bash", self.VALUES, 5),), "none"),
                ("other input", (_call("toolu_x", "Bash", {"command": "pwd"}),), "none"),
                ("other tool", (_call("toolu_x", "Read", self.VALUES),), "none"),
                ("without timestamp", ({**old, "timestamp": None},), "none"),
                ("copy of a request", ({**old, "type": "api-request-blob"},), "none")):
            with self.subTest(case=name):
                self.assertEqual(self._search(*entries), (outcome, None))

    def test_copy_of_a_request_is_no_result(self):
        # It carries the same blocks without a timestamp (measured on Stimmwerk, 2026-12-23)
        copy = {"type": "api-request-blob", "message": _reply("toolu_new")["message"]}
        self.assertEqual(self._search(_call("toolu_new", "Bash", self.VALUES), copy),
                         ("found", "toolu_new"))

    def _result_before(self, ident: str, ms: int, **extra) -> dict:
        """Result that was made ms milliseconds before the start of the hook."""
        reply = _reply(ident)
        moment = datetime.datetime.fromtimestamp((self.start - ms) / 1000, datetime.timezone.utc)
        reply["timestamp"] = moment.isoformat().replace("+00:00", "Z")
        reply["message"]["content"][0].update(extra)
        return reply

    def test_rejected_before_the_hook(self):
        # Claude Code rejects some commands itself and calls the hook only afterwards
        # (measured on Stimmwerk on 2026-12-31: 0.05 to 0.07 s)
        one = _call("toolu_1", "Bash", self.VALUES, -0.5)
        two = _call("toolu_2", "Bash", self.VALUES, -0.5)
        for name, entries, expected in (
                ("error shortly before", (one, self._result_before("toolu_1", 60, is_error=True)),
                 ("rejected", "toolu_1")),
                ("exactly at the limit", (one, self._result_before("toolu_1", 300, is_error=True)),
                 ("rejected", "toolu_1")),
                ("just before it", (one, self._result_before("toolu_1", 301, is_error=True)),
                 ("none", None)),
                ("success", (one, self._result_before("toolu_1", 60, is_error=False)),
                 ("none", None)),
                ("without is_error", (one, self._result_before("toolu_1", 60)), ("none", None)),
                # After it: the command was open when the hook started, the service ends the
                # announcement
                ("error afterwards", (one, self._result_before("toolu_1", -60, is_error=True)),
                 ("found", "toolu_1")),
                ("an identical one is open",
                 (one, two, self._result_before("toolu_1", 60, is_error=True)),
                 ("found", "toolu_2")),
                ("both rejected",
                 (one, two, self._result_before("toolu_1", 70, is_error=True),
                  self._result_before("toolu_2", 60, is_error=True)), ("rejected", "toolu_1"))):
            with self.subTest(case=name), mock.patch.object(self.c, "CALL_WAIT_ON", 0):
                self.assertEqual(self._search(*entries), expected)

    def test_next_to_a_rejected_one_the_hook_searches_for_the_open_one(self):
        # The first identical one just ended with an error, without its approval having noted it.
        # Its own call reaches the transcript only afterwards and is open
        one = (_call("toolu_1", "Bash", self.VALUES, -2),
               self._result_before("toolu_1", 60, is_error=True))
        new = json.dumps(_call("toolu_2", "Bash", self.VALUES)) + "\n"

        def add_later(_seconds):
            with open(self.file, "a", encoding="utf-8") as file:
                file.write(new)

        with mock.patch.object(self.c.time, "sleep", side_effect=add_later):
            self.assertEqual(self._search(*one), ("found", "toolu_2"))
        # Also at the last look, when the deadline is already over
        pause = threading.Event().wait
        with mock.patch.object(self.c, "CALL_WAIT_ON", 0.05), \
                mock.patch.object(self.c.time, "sleep",
                                  side_effect=lambda s: (add_later(s), pause(0.1))):
            self.assertEqual(self._search(*one), ("found", "toolu_2"))
        # If it does not come, the search ends after CALL_WAIT_ON, also the long one of id_supply
        begin = time.monotonic()
        self.assertEqual(self._search(*one, wait=30), ("rejected", "toolu_1"))
        self.assertLess(time.monotonic() - begin, 5)

    def test_rejected_one_of_another_approval_does_not_count(self):
        # The user has just rejected the first one; the second, identical one is still missing in
        # the transcript and is open
        self.state = self.tmp / "state"
        one = _call("toolu_1", "Bash", self.VALUES, -3)
        self.assertEqual(self._search(one), ("found", "toolu_1"))
        self.assertEqual(self._search(one, self._result_before("toolu_1", 60, is_error=True)),
                         ("none", None))

    def test_rejected_approval_stays_silent(self):
        c = self.c
        values = {"command": "ls", "description": "List the files"}
        call = _call("toolu_1", "Bash", values, -0.5)
        marker = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- speak: Two ways. -->"}]}}
        rejected = self._result_before("toolu_1", 60, is_error=True)
        sentence = "Claude is waiting for your approval for a command: List the files."
        for name, entries, text, priority, outcome in (
                ("rejected", (call, rejected), "", False, "rejected"),
                ("with a marker before it", (marker, call, rejected), "Two ways.", False,
                 "rejected"),
                ("open", (call,), sentence, True, "found"),
                ("open with a marker", (marker, call), f"Two ways. {sentence}", True, "marker")):
            with self.subTest(case=name):
                dir = Path(tempfile.mkdtemp(dir=self.tmp))
                self.file.write_text("".join(json.dumps(e) + "\n" for e in (START, *entries)),
                                     encoding="utf-8")
                with mock.patch.object(c, "state_dir", return_value=dir), \
                        mock.patch.object(c, "_STARTED", (self.start, 0)), \
                        mock.patch.object(c, "log_line") as log:
                    c.mode_write("abc", "on")
                    to_say = c._hook_waiting(
                        {"session_id": "abc", "tool_name": "Bash", "tool_input": values,
                         "transcript_path": str(self.file)}, "abc", "approval")
                self.assertEqual((to_say.text, to_say.priority, to_say.call),
                                 (text, priority, outcome))
                self.assertEqual(bool(to_say.result), outcome == "found")
                self.assertEqual(log.called, outcome == "rejected")
                # If it stayed silent, Notification may still announce an open approval
                with mock.patch.object(c, "state_dir", return_value=dir):
                    self.assertEqual(c._announced_path("abc").exists(), outcome != "rejected")
                # The marker alone does not end another open approval
                with mock.patch.object(c, "speak_out") as speak, \
                        mock.patch.object(c, "_STARTED", (self.start, 0)):
                    c._announce(to_say, "approval", {"agent_id": "a1"}, "abc")
                service_values = speak.call_args.kwargs
                self.assertEqual((service_values["supersede"], service_values["subagent"]),
                                 (0, False) if outcome == "rejected" else (self.start, True))

    def test_lead_as_in_the_service(self):
        service = (SCRIPT.parents[2] / "tools" / "speech_service.py").read_text(encoding="utf-8")
        self.assertIn(f"\nREJECTION_LEAD = {self.c.REJECTION_LEAD}\n", service)

    def test_waits_for_the_new_one_despite_an_earlier_one(self):
        old = (_call("toolu_old", "Bash", self.VALUES, -5), _reply("toolu_old", -4))
        new = json.dumps(_call("toolu_new", "Bash", self.VALUES)) + "\n"

        def add_later(_seconds):
            with open(self.file, "a", encoding="utf-8") as file:
                file.write(new)

        with mock.patch.object(self.c.time, "sleep", side_effect=add_later) as sleep:
            self.assertEqual(self._search(*old, wait=5), ("found", "toolu_new"))
        sleep.assert_called_once()

    def test_transcript_of_the_subagent(self):
        main = _call("toolu_main", "Bash", self.VALUES)
        dir = self.tmp / "session" / "subagents"
        dir.mkdir(parents=True)
        (dir / "agent-a1.jsonl").write_text(
            json.dumps(_call("toolu_sub", "Bash", self.VALUES)) + "\n", encoding="utf-8")
        self.assertEqual(self._search(main, agent_id="a1"), ("found", "toolu_sub"))
        # If its file is missing or the ID does not fit, the main thread does not count instead
        for agent in ("a2", "../../session", 7):
            self.assertEqual(self._search(main, agent_id=agent), ("none", None), agent)

    def test_transcript_of_a_subagent_in_a_workflow(self):
        # The tool Workflow puts them one level deeper (measured on Stimmwerk on 2026-12-31)
        main = _call("toolu_main", "Bash", self.VALUES)
        runs = self.tmp / "session" / "subagents" / "workflows"
        line = json.dumps(_call("toolu_sub", "Bash", self.VALUES)) + "\n"
        payload = {"transcript_path": str(self.file), "agent_id": "a1"}

        def put(run: str) -> Path:
            (runs / run).mkdir(parents=True)
            path = runs / run / "agent-a1.jsonl"
            path.write_text(line, encoding="utf-8")
            return path

        # The file appears only while the hook is searching
        with mock.patch.object(self.c.time, "sleep", side_effect=lambda _s: put("wf_1")):
            self.assertEqual(self._search(main, wait=5, agent_id="a1"),
                             ("found", "toolu_sub"))
        self.assertEqual(self.c.approval_transcript(payload),
                         str(runs / "wf_1" / "agent-a1.jsonl"))
        self.assertEqual(self._search(main, agent_id="a2"), ("none", None))
        # The same name in two runs: which it is stays open
        put("wf_2")
        self.assertEqual(self._search(main, agent_id="a1"), ("none", None))

    def test_identical_call_of_another_subagent(self):
        # It would end the wait, and the ID of the own one would never follow
        dir = self.tmp / "session" / "subagents"
        dir.mkdir(parents=True)
        (dir / "agent-a2.jsonl").write_text(
            json.dumps(_call("toolu_sub", "Bash", self.VALUES)) + "\n", encoding="utf-8")
        payload = {"tool_name": "Bash", "tool_input": self.VALUES}
        for agent, found in (("a1", False), ("a2", True), (None, True)):
            self.assertEqual(self.c.call_of_a_subagent(
                str(self.file), {**payload, "transcript_path": str(self.file),
                                 "agent_id": agent}), found, agent)
        # Likewise an identical one in the main thread
        self.file.write_text(json.dumps(_call("toolu_main", "Bash", self.VALUES)) + "\n",
                             encoding="utf-8")
        for agent, outcome in (("a1", "timeout"), ("a2", "subagent"), (None, "main")):
            self.assertEqual(self.c.transcript_await(
                {**payload, "transcript_path": str(self.file), "agent_id": agent}, 0),
                outcome, agent)

    def test_supplying_only_with_an_id(self):
        target = self.tmp / "state" / "approvals" / "later-1"
        payload = {"tool_name": "Bash", "tool_input": self.VALUES,
                   "transcript_path": str(self.file)}
        two = [_call("toolu_a", "Bash", self.VALUES, -1), _call("toolu_b", "Bash", self.VALUES)]
        with mock.patch.object(self.c, "state_dir", return_value=self.tmp / "state"), \
                mock.patch.object(self.c, "CALL_WAIT_ON", 0), \
                mock.patch.object(self.c, "CALL_LATER", 0):
            # Two identical open ones: which it is stays open, the announcement sounds to its end
            # Already rejected: the service needs the ID to end the announcement
            rejected = [_call("toolu_c", "Bash", self.VALUES, -1),
                        self._result_before("toolu_c", 60, is_error=True)]
            for entries, ident in (([], ""), (two, ""), (rejected, "toolu_c"),
                                   (two[:1], "toolu_a")):
                self.file.write_text("".join(json.dumps(e) + "\n" for e in entries),
                                     encoding="utf-8")
                self.assertEqual(self.c.id_supply(payload, self.start, target), ident)
                self.assertEqual(target.exists(), bool(ident))
                if ident:
                    self.assertEqual(target.read_text(encoding="utf-8"), f"{ident}\n")
        self.assertEqual(sorted(p.name for p in target.parent.iterdir() if "later" in p.name),
                         ["later-1"])

    def test_later_search_reads_only_what_grew(self):
        # Reading two megabytes every 0.1 s for up to 30 s would cost a core
        clock = iter(range(100))
        with mock.patch.object(self.c.time, "sleep"), \
                mock.patch.object(self.c.time, "monotonic", side_effect=lambda: next(clock)), \
                mock.patch.object(self.c, "calls_of_approval", return_value={}) as read:
            self.assertEqual(self._search(START, wait=20), ("none", None))
        read.assert_called_once()

    def test_constant_turns_it_off(self):
        payload = {"tool_name": "AskUserQuestion", "tool_use_id": "toolu_1",
                   "transcript_path": str(self.file)}
        self.assertTrue(self.c.result_options(self.c.result_of_question(payload)))
        with mock.patch.object(self.c, "WATCH_RESULT", False):
            self.assertEqual(self.c.result_of_question(payload), {})
            self.assertEqual(self.c.result_later(payload, self.start), {})
            self.assertEqual(self._search(_call("toolu_new", "Bash", self.VALUES)),
                             ("none", None))

    def test_options_only_with_both_values(self):
        good = {"id": "toolu_1", "file": "/x/s.jsonl"}
        self.assertEqual(self.c.result_options(good),
                         ["--until-result", "toolu_1", "--transcript", "/x/s.jsonl"])
        later = {"later": "/x/k", "file": "/x/s.jsonl", "from": 5}
        self.assertEqual(self.c.result_options(later),
                         ["--id-from", "/x/k", "--transcript", "/x/s.jsonl",
                          "--result-from", "5"])
        for wrong in (None, {}, "toolu_1", {"id": "toolu_1"}, {**good, "file": "s.jsonl"},
                      {**later, "later": "k"}, {**later, "file": None},
                      {**later, "id": "--stop"},
                      {**good, "id": "--stop"}, {**good, "id": None}, {**good, "file": 3}):
            self.assertEqual(self.c.result_options(wrong), [], wrong)

    def test_only_to_the_own_speak_sh(self):
        # As supersede: an older speak.sh on another device would abort at the option
        c, result = self.c, {"id": "toolu_1", "file": "/x/s.jsonl", "success_only": True}
        job = {"args": ["-v", "colleague"], "text": "Question.", "source": "abc",
               "result": result}
        called, computed = [], []

        def compute_command(args):
            computed.append(args)
            raise RuntimeError("Stop after building the command")

        with mock.patch.object(c, "invoke", side_effect=lambda a, t, *_: called.append(a) or 0), \
                mock.patch.object(c, "compute_command", side_effect=compute_command), \
                mock.patch.object(c, "state_dir", return_value=self.tmp), \
                mock.patch.object(c, "muted_since", return_value=None), \
                mock.patch.object(c, "devices", return_value=["x"]), \
                mock.patch.object(c, "choose_device", side_effect=["here", "laptop"]), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            c.play(job)
            with self.assertRaises(RuntimeError):
                c.play(job)
        self.assertEqual(called, [["-v", "colleague", "--until-result", "toolu_1", "--transcript",
                                   "/x/s.jsonl", "--success-only", "-"]])
        self.assertNotIn("--until-result", computed[0])
        with mock.patch.object(c, "playback_start") as start, \
                mock.patch.dict(os.environ, {"SPEAK_REMOTE": "mac"}):
            c.render("Question.", "colleague", "abc", result=result)
        self.assertNotIn("--until-result", start.call_args.args[0])
        self.assertEqual(start.call_args.args[8], result)


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="cc"))
        self.log_file = self.tmp / "call.txt"
        (self.tmp / "speak.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.log_file}"\ncat >> "{self.log_file}"\n',
            encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _env(self, env: dict | None = None) -> dict:
        # XDG_RUNTIME_DIR in the test directory: the mode files of real sessions stay untouched.
        # HOME likewise: the stop word reads settings.json and ends the player that holds
        # the lock under ~/.cache
        return {"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                "HOME": str(self.tmp), "XDG_RUNTIME_DIR": str(self.tmp / "run"), **(env or {})}

    def _run(self, event: str, payload: dict, env: dict | None = None) -> tuple[int, str]:
        """Exit code and call of speak.sh. --supersede carries the start of the hook, which
        changes with every run: it drops out of the call, its value is in self.supersede
        (test_supersede_per_event)."""
        run = subprocess.run([sys.executable, str(SCRIPT), event], input=json.dumps(payload),
                             text=True, capture_output=True, env=self._env(env))
        call = self.log_file.read_text(encoding="utf-8") if self.log_file.exists() else ""
        parts = call.split("\n", 1)
        head = parts[0].split(" ")
        self.supersede = None
        if "--supersede" in head:
            i = head.index("--supersede")
            self.supersede = int(head[i + 1])
            del head[i:i + 2]
            call = "\n".join([" ".join(head), *parts[1:]])
        return run.returncode, without_id(call)

    def test_stop_speaks_the_marked_text(self):
        rc, call = self._run("stop", {"last_assistant_message": "Text\n<!-- speak: Hello. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(call, "-v colleague -t 1.0 --louder 8 -\nHello.")

    def test_settings_from_the_environment(self):
        rc, call = self._run("stop", {"last_assistant_message": "<!-- speak: Hello. -->"},
                             {"SPEAK_VOICE": "lecturer", "SPEAK_TEMPO": "1.2",
                              "SPEAK_LOUDER": "12"})
        self.assertEqual(rc, 0)
        self.assertEqual(call, "-v lecturer -t 1.2 --louder 12 -\nHello.")

    def test_speak_off_disables_every_hook(self):
        # A service such as a bot sets SPEAK_OFF=1 and loads the user's hooks anyway
        off = {"SPEAK_OFF": "1"}
        for event, payload in (
                ("stop", {"last_assistant_message": "<!-- speak: Hello. -->"}),
                ("notification", {"notification_type": "permission_prompt"}),
                ("start", {}),
                ("prompt", {"prompt": "Shh", "session_id": "abc"})):
            run = subprocess.run([sys.executable, str(SCRIPT), event],
                                 input=json.dumps(payload), text=True, capture_output=True,
                                 env={"VOICEMILL_DIR": str(self.tmp),
                                      "PATH": "/usr/bin:/bin", "HOME": str(self.tmp), **off})
            self.assertEqual((run.returncode, run.stdout), (0, ""), event)
            self.assertFalse(self.log_file.exists(), event)
        # Only "1" turns it off, as with SPEAK_INTERRUPT
        rc, call = self._run("stop", {"last_assistant_message": "<!-- speak: Hello. -->"},
                             {"SPEAK_OFF": "0"})
        self.assertEqual((rc, call), (0, "-v colleague -t 1.0 --louder 8 -\nHello."))

    def test_stop_without_marker_calls_nothing(self):
        rc, call = self._run("stop", {"last_assistant_message": "Just text."})
        self.assertEqual(rc, 0)
        self.assertEqual(call, "")

    def _prompt(self, text: str, env: dict | None = None) -> tuple[str, str]:
        run = subprocess.run([sys.executable, str(SCRIPT), "prompt"],
                             input=json.dumps({"prompt": text, "session_id": "abc"}),
                             text=True, capture_output=True, env=self._env(env))
        self.assertEqual(run.returncode, 0)
        call = self.log_file.read_text(encoding="utf-8") if self.log_file.exists() else ""
        return call, run.stdout

    def test_new_input_lets_the_answer_finish(self):
        self.assertEqual(self._prompt("Go on"), ("", ""))

    def test_stop_word_stops_the_own_session_and_does_not_reach_claude(self):
        for word in ("Shh.", "  hush ", "QUIET!", "shush", "Shhh!", "Shhhh..."):
            self.log_file.unlink(missing_ok=True)
            call, output = self._prompt(word)
            # If nothing runs for the session here, the service may hit the running output
            self.assertEqual(call, "--stop --source abc --else-current\n", word)
            self.assertEqual(json.loads(output)["decision"], "block", word)

    def test_stop_and_sentences_are_not_stop_words(self):
        # "Stop" should reach Claude, say to halt running work
        for text in ("Stop", "stop", "Shh, one more question", "quiet and calm"):
            self.assertEqual(self._prompt(text), ("", ""), text)

    def test_interrupt_as_up_to_0_6_1(self):
        call, output = self._prompt("Go on", {"SPEAK_INTERRUPT": "1"})
        self.assertEqual(call, "--stop --source abc\n")
        self.assertEqual(output, "")

    def test_session_and_project_when_speaking(self):
        rc, call = self._run("stop", {"session_id": "abc", "cwd": "/x/projects/notes",
                                      "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(call, "-v colleague -t 1.0 --louder 8 --source abc --announce From Notes. -\nHello.")

    def _project(self, dir: str, env: dict) -> str:
        rc, call = self._run("stop", {"session_id": "abc", "cwd": f"/x/projects/{dir}",
                                      "last_assistant_message": "<!-- speak: Hello. -->"},
                             env)
        self.assertEqual(rc, 0)
        return call

    def test_own_voice_per_project_with_announcement(self):
        voices = {"SPEAK_VOICES": "Notes=lecturer other=narrator"}
        self.assertEqual(self._project("notes", voices),
                         "-v lecturer -t 1.0 --louder 8 --source abc --announce From Notes. -\nHello.")
        # Without a pair SPEAK_VOICE applies
        self.assertEqual(self._project("third", {**voices, "SPEAK_VOICE": "devotional"}),
                         "-v devotional -t 1.0 --louder 8 --source abc --announce From Third. -\nHello.")

    def test_other_name_leaves_the_voice_with_the_folder(self):
        env = {"SPEAK_NAMES": "notes=Slips", "SPEAK_VOICES": "notes=lecturer"}
        self.assertEqual(self._project("notes", env),
                         "-v lecturer -t 1.0 --louder 8 --source abc --announce From Slips. -\nHello.")

    def test_announcement_can_be_turned_off(self):
        env = {"SPEAK_VOICES": "notes=lecturer", "SPEAK_ANNOUNCE": "0"}
        self.assertEqual(self._project("notes", env),
                         "-v lecturer -t 1.0 --louder 8 --source abc -\nHello.")
        # Only "0" turns it off
        self.assertIn("--announce From Notes.",
                      self._project("notes", {"SPEAK_ANNOUNCE": "off"}))

    def test_unknown_voice_speaks_with_the_default(self):
        # The service would reject the voice, and the answer would stay silent
        (self.tmp / "voices").mkdir()
        for name in ("colleague", "lecturer"):
            (self.tmp / "voices" / f"{name}.wav").write_bytes(b"")
        call = self._project("notes", {"SPEAK_VOICES": "notes=lectrer broken"})
        self.assertTrue(call.startswith("-v colleague "), call)
        self.assertTrue(self._project("notes", {"SPEAK_VOICES": "notes=lecturer"})
                        .startswith("-v lecturer "))

    def test_private_voice_per_project(self):
        # The speech service knows the private folder (qwen.voices), so does the hook
        (self.tmp / "voices").mkdir()
        (self.tmp / "voices" / "colleague.wav").write_bytes(b"")
        private = self.tmp / ".config" / "voicemill" / "voices"  # default under HOME
        private.mkdir(parents=True)
        (private / "invented.wav").write_bytes(b"")
        self.assertTrue(self._project("notes", {"SPEAK_VOICES": "notes=invented"})
                        .startswith("-v invented "))
        # $VOICEMILL_VOICES replaces the folder under HOME
        other = self.tmp / "other"
        other.mkdir()
        (other / "second.wav").write_bytes(b"")
        env = {"SPEAK_VOICES": "notes=second", "VOICEMILL_VOICES": str(other)}
        self.assertTrue(self._project("notes", env).startswith("-v second "))
        env["SPEAK_VOICES"] = "notes=invented"
        self.assertTrue(self._project("notes", env).startswith("-v colleague "))

    def test_remote_mode_does_not_check_the_voice_here(self):
        # An own voice may lie only on the Mac that computes
        from claude_speak import project_voice
        (self.tmp / "voices").mkdir()
        (self.tmp / "voices" / "colleague.wav").write_bytes(b"")
        env = self._env({"SPEAK_VOICES": "notes=own", "CLAUDE_PROJECT_DIR": "/x/notes"})
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(project_voice({}), "colleague")
            os.environ["SPEAK_REMOTE"] = "mac"
            self.assertEqual(project_voice({}), "own")

    def test_marker_chooses_a_voice_of_the_project(self):
        # Several voices per project: the first one speaks, the marker chooses one of the others
        env = {"SPEAK_VOICES": "notes=lecturer,narrator", "SPEAK_ANNOUNCE": "0"}

        def stop(dir: str, marker: str) -> str:
            self.log_file.unlink(missing_ok=True)
            rc, call = self._run("stop", {"session_id": "abc", "cwd": f"/x/projects/{dir}",
                                          "last_assistant_message": f"Text\n{marker}"}, env)
            self.assertEqual(rc, 0)
            return call

        self.assertEqual(stop("notes", "<!-- speak: Hello. -->"),
                         "-v lecturer -t 1.0 --louder 8 --source abc -\nHello.")
        self.assertEqual(stop("notes", "<!-- speak narrator: Hello. -->"),
                         "-v narrator -t 1.0 --louder 8 --source abc -\nHello.")
        # Not in the list of the project: the first one
        self.assertTrue(stop("notes", "<!-- speak devotional: Hello. -->")
                        .startswith("-v lecturer "))
        # Another project draws no voice from the marker
        self.assertTrue(stop("third", "<!-- speak narrator: Hello. -->")
                        .startswith("-v colleague "))

    def test_marker_before_a_question_chooses_the_voice(self):
        # Before a question the Notification hook speaks the marker from the transcript
        self.log_file.unlink(missing_ok=True)
        rc, call = self._run("notification", {
            "session_id": "abc", "cwd": "/x/projects/notes",
            "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transcript(
                START, self._claude("Done.\n<!-- speak narrator: May I? -->"))},
            {"SPEAK_VOICES": "notes=lecturer,narrator"})
        self.assertEqual(rc, 0)
        self.assertTrue(call.startswith("-v narrator "), call)

    def test_wrong_event_blocks_no_input(self):
        # Exit 2 at UserPromptSubmit drops the input; argparse ends exactly that way on a
        # wrong argument
        for arguments in ([], ["Stop"], ["prompt", "toomany"]):
            run = subprocess.run([sys.executable, str(SCRIPT), *arguments], input="{}",
                                 text=True, capture_output=True,
                                 env={"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                                      "HOME": str(self.tmp)})
            self.assertEqual(run.returncode, 0, arguments)

    def test_broken_input_does_not_abort(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "stop"], input="[1, 2]", text=True,
                             capture_output=True,
                             env={"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin",
                                  "HOME": str(self.tmp)})
        self.assertEqual(run.returncode, 0)

    # --- notification: fixed sentence when Claude waits and the mode is on ---------------

    def _transcript(self, *entries: dict) -> str:
        file = self.tmp / "session.jsonl"
        # Half an emoji stands there as an escape, as with Claude Code
        file.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries),
                        encoding="utf-8", errors="backslashreplace")
        return str(file)

    @staticmethod
    def _command(arguments: str = "") -> dict:
        text = "<command-message>speak</command-message>\n<command-name>/speak</command-name>"
        if arguments:
            text += f"\n<command-args>{arguments}</command-args>"
        return {"type": "user", "message": {"role": "user", "content": text}}

    def _notice(self, *entries: dict, kind: str = "permission_prompt") -> str:
        rc, call = self._run("notification", {
            "session_id": "abc", "hook_event_name": "Notification", "notification_type": kind,
            "message": "Claude needs your permission",
            "transcript_path": self._transcript(*entries)})
        self.assertEqual(rc, 0)
        return call

    def test_approval_speaks_a_fixed_sentence(self):
        # With priority: whoever waits for an answer comes before queued answers of other sessions
        self.assertEqual(self._notice(START),
                         "-v colleague -t 1.0 --louder 8 --source abc --priority --fixed Claude is "
                         "waiting for your approval. -\nClaude is waiting for your approval.")

    def test_priority_only_with_a_fixed_sentence(self):
        # If question has announced already, notification speaks only the marker: an ordinary
        # answer, without priority. stop and abort never
        self._start("abc", "startup")
        question = self._run("question", {"session_id": "abc", "tool_name": "AskUserQuestion",
                                          "tool_input": COLOR})[1]
        self.assertIn(" --priority -\n", question)
        self.log_file.unlink(missing_ok=True)
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        notice = self._notice(START, payload, self._claude("<!-- speak: First this. -->"))
        self.assertEqual(notice, "-v colleague -t 1.0 --louder 8 --source abc -\nFirst this.")
        self.assertNotIn("--priority", self._stop("<!-- speak: Done. -->"))
        self.assertNotIn("--priority", self._abort("abc", "server_error"))

    def test_no_priority_on_the_way_over_deliver(self):
        # Remote mode and device choice to another device: there the locks order, and an older
        # speak.sh on the computer that computes would not know the option
        import claude_speak
        with mock.patch.object(claude_speak, "playback_start") as start, \
                mock.patch.dict(os.environ, {"SPEAK_REMOTE": "mac"}):
            claude_speak.render("Question.", "colleague", "abc", priority=True)
        args = start.call_args.args
        self.assertNotIn("--priority", args[0])
        self.assertTrue(args[4])  # priority, for the branch here in play
        called = []
        with mock.patch.object(claude_speak, "invoke",
                               side_effect=lambda a, t, *_: called.append(a) or 0), \
                mock.patch.object(claude_speak, "devices", return_value=["here"]), \
                mock.patch.object(claude_speak, "choose_device", return_value="here"), \
                mock.patch.object(claude_speak, "state_dir", return_value=self.tmp), \
                mock.patch.object(claude_speak, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            claude_speak.play({"args": ["-v", "colleague"], "text": "Question.",
                               "source": "abc", "priority": True})
        self.assertEqual(called, [["-v", "colleague", "--priority", "-"]])

    def test_supersede_per_event(self):
        # Stop, question, approval and abort supersede older questions and approvals of the same
        # session, with the start of the hook; notification does not (it carries the marker of
        # an open question), and without a session nothing
        self._start("abc", "startup")
        before = time.time_ns() // 1_000_000
        values = {}
        self._wait("question", "AskUserQuestion", COLOR)
        values["question"] = self.supersede
        self._wait("approval", "Bash", {"command": "ls", "description": "Show files"})
        values["approval"] = self.supersede
        self._stop("<!-- speak: Done. -->")
        values["stop"] = self.supersede
        self._abort("abc", "server_error")
        values["abort"] = self.supersede
        after = time.time_ns() // 1_000_000
        for event, value in values.items():
            self.assertIsNotNone(value, event)
            self.assertTrue(before <= value <= after, event)
        self.assertLess(values["question"], values["approval"])
        self.log_file.unlink(missing_ok=True)
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        self.assertTrue(self._notice(START, payload,
                                     self._claude("<!-- speak: First this. -->")))
        self.assertIsNone(self.supersede)
        self.log_file.unlink(missing_ok=True)
        rc, call = self._run("stop", {"last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual((rc, call), (0, "-v colleague -t 1.0 --louder 8 -\nHello."))
        self.assertIsNone(self.supersede)

    def test_supersede_only_to_the_own_speak_sh(self):
        # As priority: never over --deliver, an older speak.sh there would abort at the option
        import claude_speak
        with mock.patch.object(claude_speak, "playback_start") as start, \
                mock.patch.dict(os.environ, {"SPEAK_REMOTE": "mac"}):
            claude_speak.render("Done.", "colleague", "abc", supersede=123)
        args = start.call_args.args
        self.assertNotIn("--supersede", args[0])
        self.assertEqual(args[6], 123)  # for the branch here in play
        called = []

        def invoke(a, t, *_):
            called.append(a)
            return 0

        with mock.patch.object(claude_speak, "invoke", side_effect=invoke), \
                mock.patch.object(claude_speak, "devices", return_value=["here"]), \
                mock.patch.object(claude_speak, "choose_device", return_value="here"), \
                mock.patch.object(claude_speak, "state_dir", return_value=self.tmp), \
                mock.patch.object(claude_speak, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            for value in (123, 0, True, "123", None):
                claude_speak.play({"args": ["-v", "colleague"], "text": "Done.",
                                   "source": "abc", "supersede": value})
            claude_speak.play({"args": [], "text": "Approved?", "source": "abc",
                               "supersede": 5, "subagent": True})
        self.assertEqual(called, [["-v", "colleague", "--supersede", "123", "-"]]
                         + [["-v", "colleague", "-"]] * 4
                         + [["--supersede", "5", "--subagent", "-"]])
        # Another device plays: the sound comes over --deliver, without the option
        computed = []

        def compute_command(a):
            computed.append(a)
            raise RuntimeError("Stop after building the command")

        with mock.patch.object(claude_speak, "compute_command", side_effect=compute_command), \
                mock.patch.object(claude_speak, "devices", return_value=["laptop"]), \
                mock.patch.object(claude_speak, "choose_device", return_value="laptop"), \
                mock.patch.object(claude_speak, "state_dir", return_value=self.tmp), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            with self.assertRaises(RuntimeError):
                claude_speak.play({"args": ["-v", "colleague"], "text": "Done.",
                                   "source": "abc", "supersede": 123})
        self.assertEqual(len(computed), 1)
        self.assertNotIn("--supersede", computed[0])
        # Directly (without device choice and remote mode), only with a source
        called.clear()
        with mock.patch.object(claude_speak, "invoke", side_effect=invoke), \
                mock.patch.object(claude_speak, "devices", return_value=[]), \
                mock.patch.object(claude_speak, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            claude_speak.render("Done.", "colleague", "abc", supersede=123)
            claude_speak.render("Done.", "colleague", "", supersede=123)
        self.assertIn(["--supersede", "123"], [a[i:i + 2] for a in called[:1]
                                               for i in range(len(a))])
        self.assertNotIn("--supersede", called[1])

    def test_fixed_part(self):
        import claude_speak as c
        sentence = "Claude is waiting for your approval for a command"
        for text, fixed in (
                ("Claude is waiting for your approval.", "Claude is waiting for your approval."),
                (f"I am about to delete. {sentence}.", f"{sentence}."),
                (f"{sentence}: List the files.", f"{sentence}:"),
                (f"First this. {sentence}: List the files.", f"{sentence}:"),
                ("Claude is waiting for your approval: Do something.",
                 "Claude is waiting for your approval:"),
                ("Claude asks: Which color?", ""),
                ("Done, the answer is in the text.", "Done, the answer is in the text."),
                ("Quite an ordinary answer.", "")):
            self.assertEqual(c.fixed_part(text), fixed, text)
        self.assertEqual(len(c.fixed_sentences()), 17)
        self.assertEqual(len(c.approval_starts()), 8)

    def test_fixed_only_to_its_own_speak_sh(self):
        # Like priority: an older speak.sh on the computer that computes would break off at --fixed
        import claude_speak
        fixed = ["--fixed", "Part."]
        called = []
        with mock.patch.object(claude_speak, "invoke",
                               side_effect=lambda a, t, *_: called.append(a) or 0), \
                mock.patch.object(claude_speak, "devices", return_value=[]), \
                mock.patch.object(claude_speak, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            claude_speak.render("Text Part.", "colleague", "", fixed="Part.")
        self.assertEqual(called[0][-3:], [*fixed, "-"])
        called.clear()
        with mock.patch.object(claude_speak, "invoke",
                               side_effect=lambda a, t, *_: called.append(a) or 0), \
                mock.patch.object(claude_speak, "devices", return_value=["here"]), \
                mock.patch.object(claude_speak, "choose_device", return_value="here"), \
                mock.patch.object(claude_speak, "state_dir", return_value=self.tmp), \
                mock.patch.object(claude_speak, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            claude_speak.play({"args": ["-v", "colleague"], "text": "Text Part.",
                               "source": "abc", "fixed": "Part."})
        self.assertEqual(called, [["-v", "colleague", *fixed, "-"]])
        # play without device choice delivers through compute_command: locally with, over ssh
        # without
        commands = []
        for remote in ("", "mac"):
            with mock.patch.object(claude_speak, "compute_command",
                                   side_effect=lambda a: commands.append(a) or ["false"]), \
                    mock.patch.object(claude_speak, "devices", return_value=[]), \
                    mock.patch.object(claude_speak, "state_dir", return_value=self.tmp), \
                    mock.patch.object(claude_speak, "muted_since", return_value=None), \
                    mock.patch.object(claude_speak, "player_command", return_value=["true"]), \
                    mock.patch.object(claude_speak, "player_lock",
                                      return_value=self.tmp / "player.lock"), \
                    mock.patch.dict(os.environ, {"SPEAK_REMOTE": remote}):
                if not remote:
                    os.environ.pop("SPEAK_REMOTE")
                claude_speak.play({"args": ["-v", "colleague"], "text": "Text Part.",
                                   "source": "abc", "fixed": "Part."})
        self.assertIn("--fixed", commands[0])
        self.assertNotIn("--fixed", commands[1])

    def test_question_from_claude(self):
        # This is how AskUserQuestion arrived on 2026-11-27 in T3 Code
        rc, call = self._run("notification", {
            "session_id": "abc", "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transcript(START)})
        self.assertEqual(rc, 0)
        self.assertTrue(call.endswith("Claude has a question for you."), call)

    @staticmethod
    def _claude(text: str) -> dict:
        return {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": text},
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}

    def _question(self, *entries: dict) -> str:
        self.log_file.unlink(missing_ok=True)
        rc, call = self._run("notification", {
            "session_id": "abc", "notification_type": "permission_prompt",
            "message": "Claude needs your permission to use AskUserQuestion",
            "transcript_path": self._transcript(*entries)})
        self.assertEqual(rc, 0)
        return call

    def _stop(self, reply: str) -> str:
        self.log_file.unlink(missing_ok=True)
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": reply})
        self.assertEqual(rc, 0)
        return call

    def test_question_speaks_the_marker_before_it_first(self):
        # Observed on 2026-11-28: answer with marker, then AskUserQuestion. The turn ends only
        # after the user's answer, and only the fixed sentence sounded
        question = "Done. <!-- speak: Version zero point fifteen is out. May I post it? -->"
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        call = self._question(START, payload, self._claude(question))
        self.assertTrue(call.endswith("Version zero point fifteen is out. May I post it? "
                                      "Claude has a question for you."), call)
        # A second notice in the same turn does not repeat the marker
        call = self._question(START, payload, self._claude(question))
        self.assertTrue(call.endswith("\nClaude has a question for you."), call)
        # If no new text comes afterwards, the stop hook stays silent, also without a fallback
        self.assertEqual(self._stop(question), "")
        # It speaks the next answer with a marker again, even if it reads the same
        self.assertTrue(self._stop(question).endswith("May I post it?"))
        self.assertTrue(self._stop("Thanks. <!-- speak: It is posted. -->")
                        .endswith("It is posted."))

    def test_marker_from_an_earlier_turn_does_not_count(self):
        # The user's input separates the turns; the answer to the question is a tool result
        # and does not separate
        old = self._claude("<!-- speak: Old answer. -->")
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        without = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        self.assertTrue(self._question(START, old, payload, without)
                        .endswith("\nClaude has a question for you."))
        result = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "content": "Answer: Yes"}]}}
        call = self._question(START, payload, self._claude("<!-- speak: First question? -->"),
                              result, without)
        self.assertTrue(call.endswith("\nFirst question? Claude has a question for you."), call)

    def test_same_marker_in_the_next_turn_sounds_again(self):
        # The stop hook spoke it in the turn before; the new input deletes the record
        question = "<!-- speak: Shall I go on? -->"
        self.assertTrue(self._stop(question).endswith("Shall I go on?"))
        self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Yes"})[0], 0)
        payload = {"type": "user", "message": {"role": "user", "content": "Yes"}}
        self.assertTrue(self._question(START, payload, self._claude(question))
                        .endswith("\nShall I go on? Claude has a question for you."))

    def test_line_separator_in_the_text_keeps_the_boundary(self):
        # JSON leaves U+2028 unescaped; the input stays one entry and separates the turns
        old = self._claude("<!-- speak: Old answer. -->")
        payload = {"type": "user", "message": {"role": "user", "content": "One\U00002028Two"}}
        without = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        self.assertTrue(self._question(START, old, payload, without)
                        .endswith("\nClaude has a question for you."))

    def test_approval_speaks_an_open_marker_too(self):
        payload = {"type": "user", "message": {"role": "user", "content": "Do it"}}
        call = self._notice(START, payload, self._claude("<!-- speak: I am deleting now. -->"))
        self.assertTrue(call.endswith("\nI am deleting now. Claude is waiting for your approval."),
                        call)

    def test_without_conversation_mode_no_marker(self):
        call = self._question({"type": "user", "message": {"content": "Hello"}},
                              self._claude("<!-- speak: Question? -->"))
        self.assertEqual(call, "")

    def test_mcp_form_speaks_input(self):
        self.assertTrue(self._notice(self._command(), kind="elicitation_dialog")
                        .endswith("Claude is waiting for your input."))

    def test_off_and_file_stay_silent(self):
        for argument in ("off", "file", " OFF ", "off.", "File!"):
            self.log_file.unlink(missing_ok=True)
            self.assertEqual(self._notice(START, self._command(argument)), "", argument)

    def test_the_last_call_counts(self):
        self.assertNotEqual(self._notice(START, self._command("off"), self._command()), "")
        self.log_file.unlink(missing_ok=True)
        # If the context of the SessionStart hook comes after the call, on counts again
        self.assertNotEqual(self._notice(self._command("off"), START), "")

    def test_without_conversation_mode_silent(self):
        self.assertEqual(self._notice({"type": "user", "message": {"content": "Hello"}}), "")

    def test_quote_in_a_tool_result_does_not_count(self):
        quote = {"type": "user", "message": {"content": [
            {"type": "tool_result", "content": self._command("off")["message"]["content"]}]}}
        self.assertNotEqual(self._notice(START, quote), "")

    def test_idle_notice_stays_silent(self):
        # idle_prompt comes after every spoken answer; a sentence for it would be twice
        self.assertEqual(self._notice(START, kind="idle_prompt"), "")

    def test_missing_transcript_does_not_abort(self):
        for payload in ({"notification_type": "permission_prompt",
                         "transcript_path": str(self.tmp / "missing.jsonl")},
                        {"notification_type": "permission_prompt", "transcript_path": "a\x00b"},
                        {"notification_type": "permission_prompt"}, {}):
            rc, call = self._run("notification", payload)
            self.assertEqual((rc, call), (0, ""), payload)

    # --- question and approval: announce question and approval at once --------------------

    def _wait(self, event: str, tool: str, values: dict, *entries: dict,
              call_there: bool = True, **extra) -> str:
        """question or approval; call_there: the tool call is in the transcript already,
        otherwise question waits TRANSCRIPT_WAIT and approval APPROVAL_WAIT seconds for it. The
        options of the call stand in self.options afterwards."""
        self.log_file.unlink(missing_ok=True)
        call = _call("toolu_1", tool, values)
        entries = (*(entries or (START,)), *((call,) if call_there else ()))
        # As Claude Code: an approval carries no tool_use_id
        ident = {"tool_use_id": "toolu_1"} if event == "question" else {}
        rc, call = self._run(event, {
            "session_id": "abc", "tool_name": tool, "tool_input": values, **ident,
            "transcript_path": self._transcript(*entries), **extra})
        self.assertEqual(rc, 0)
        self.options, _, text = call.partition("\n")
        return text  # only the spoken text

    def test_question_names_its_call_to_the_service(self):
        watch = f"--until-result toolu_1 --transcript {self.tmp / 'session.jsonl'}"
        self._wait("question", "AskUserQuestion", COLOR)
        self.assertIn(f" {watch} ", self.options)
        self.assertNotIn("--success-only", self.options)
        # T3 Code ends a plan at once with an error
        self._wait("question", "ExitPlanMode", {"plan": "Build"})
        self.assertIn(f" {watch} --success-only ", self.options)
        # Without a transcript it sounds as before
        self._wait("question", "AskUserQuestion", COLOR, transcript_path="")
        self.assertNotIn("--until-result", self.options)
        self._stop("<!-- speak: Done. -->")
        self.assertNotIn("--until-result", self.log_file.read_text(encoding="utf-8"))

    def test_approval_names_its_call_to_the_service(self):
        values = {"command": "ls", "description": "List the files"}
        self._wait("approval", "Bash", values)
        # A result from before the start of the hook belongs to an earlier identical command
        self.assertIn(f" --until-result toolu_1 --transcript {self.tmp / 'session.jsonl'} "
                      f"--result-from {self.supersede} ", self.options)
        self.assertNotIn("--subagent", self.options)
        # From a subagent: the call in its transcript, not an identical one in the main thread
        dir = self.tmp / "session" / "subagents"
        dir.mkdir(parents=True)
        file = dir / "agent-a1.jsonl"
        file.write_text(json.dumps(_call("toolu_sub", "Bash", values)) + "\n", encoding="utf-8")
        self._wait("approval", "Bash", values, agent_id="a1")
        self.assertIn(f" --until-result toolu_sub --transcript {file} ", self.options)
        # The service spares it when the main thread finishes
        self.assertIn(" --subagent ", self.options)

    def test_approval_after_a_marker_sounds_to_the_end(self):
        # The marker there is often a finished answer, and Stop does not speak it again
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        marker = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- speak: Two ways. -->"}]}}
        text = self._wait("approval", "Bash", {"command": "ls"}, START, payload, marker)
        self.assertTrue(text.startswith("Two ways. Claude is waiting"), text)
        self.assertNotIn("--until-result", self.options)
        # The call is assigned all the same, the next approval does not get it
        [note] = (self.tmp / "run" / "voicemill" / "approvals").iterdir()
        self.assertEqual(note.name, hashlib.sha256(b"toolu_1").hexdigest()[:16])
        # For a question the sentence before it falls silent too (decided on 2026-12-23)
        self._run("prompt", {"session_id": "abc", "prompt": "Go on"})
        text = self._wait("question", "AskUserQuestion", COLOR, START, payload, marker)
        self.assertTrue(text.startswith("Two ways. Claude asks"), text)
        self.assertIn("--until-result", self.options)

    def test_marker_not_yet_in_the_transcript_sounds_with_the_notification(self):
        # On 2026-12-02 the text before the question was not yet on disk when PreToolUse was
        # called. question waits, speaks without the marker; Notification catches up on it
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        begin = time.monotonic()
        self.assertEqual(self._wait("question", "AskUserQuestion", COLOR, START, payload,
                                    call_there=False),
                         "Claude asks: Which color? First: Red, recommended. Second: Blue.")
        self.assertGreaterEqual(time.monotonic() - begin, 3)
        marker = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- speak: Two ways. -->"}]}}
        self.assertTrue(self._question(START, payload, marker).endswith("\nTwo ways."))
        # Afterwards the stop hook stays silent, and without a new marker Notification entirely
        self.assertEqual(self._stop("<!-- speak: Two ways. -->"), "")
        self.assertEqual(self._question(START, payload, marker), "")

    def test_question_waits_for_the_call_in_the_transcript(self):
        # If the call is there, the text before it is too: no waiting time
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        marker = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "<!-- speak: Two ways. -->"}]}}
        begin = time.monotonic()
        self.assertTrue(self._wait("question", "AskUserQuestion", COLOR, START, payload, marker)
                        .startswith("Two ways. Claude asks:"))
        self.assertLess(time.monotonic() - begin, 2.5)

    def test_half_an_emoji_silences_nothing(self):
        # A single surrogate cannot be written as UTF-8: the hook ended with a traceback. A whole
        # emoji consists of two in the JSON and stays
        half, whole = "\U0000d83d", "\U0001f600"
        rc, call = self._run("stop", {"last_assistant_message":
            f"Text {half}\n<!-- speak: The test {half} is done {whole}. -->"})
        self.assertEqual((rc, call.split("\n", 1)[1]), (0, f"The test is done {whole}."))
        rc, _ = self._run("prompt", {"session_id": "abc", "prompt": f"Shh {half}"})
        self.assertEqual(rc, 0)
        # From the transcript, and in the question itself
        marker = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": f"<!-- speak: Two {half} ways. -->"}]}}
        values = json.loads(json.dumps(COLOR))
        values["questions"][0]["question"] = f"Which {half}color?"
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        self.assertEqual(self._wait("question", "AskUserQuestion", values, START, payload, marker),
                         "Two ways. Claude asks: Which color? First: Red, recommended. "
                         "Second: Blue.")

    def test_half_an_emoji_in_the_call_is_found_in_the_transcript(self):
        # Hook input and transcript both lose it, otherwise they would no longer match
        import claude_speak
        command = {"command": "echo \U0000d83d", "list": ["\U0000de00"]}
        moment = datetime.datetime.now(datetime.timezone.utc)
        path = self.tmp / "t.jsonl"
        path.write_text(json.dumps({
            "type": "assistant", "timestamp": moment.isoformat(),
            "message": {"content": [{"type": "tool_use", "id": "toolu_1", "name": "Bash",
                                     "input": command}]}}) + "\n", encoding="utf-8")
        payload = claude_speak.json_read(
            json.dumps({"tool_name": "Bash", "tool_input": command}))
        self.assertEqual(payload["tool_input"], {"command": "echo ", "list": [""]})
        self.assertTrue(claude_speak.tool_in_turn(str(path), payload))
        self.assertEqual(list(claude_speak.calls_of_approval(
            path, payload, int(moment.timestamp() * 1000))), ["toolu_1"])

    def test_question_with_numbered_options(self):
        self.assertEqual(self._wait("question", "AskUserQuestion", COLOR),
                         "Claude asks: Which color? First: Red, recommended. Second: Blue.")

    def test_question_multi_select_and_more_questions(self):
        values = json.loads(json.dumps(COLOR))
        values["questions"][0]["multiSelect"] = True
        values["questions"] += [{"question": "And the shape?", "options": []}] * 2
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude asks: Which color? First: Red, recommended. Second: Blue. "
                         "You can choose several. There are two more questions in the window.")

    def test_long_question_names_its_topic(self):
        # Up to QUESTION_WHOLE_MAX characters the question sounds whole, above it only the field
        # header; the marks (SC) and (MC) never sound along and do not count toward the length
        values = json.loads(json.dumps(COLOR))
        limit = QUESTION_WHOLE_MAX
        values["questions"][0]["question"] = "x" * (limit - 1) + "? (SC)"
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         f"Claude asks: {'x' * (limit - 1)}? First: Red, recommended. "
                         "Second: Blue.")
        values["questions"][0]["question"] = "x" * limit + "? (MC)"
        values["questions"][0]["multiSelect"] = True
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude asks about Color. First: Red, recommended. Second: Blue. "
                         "You can choose several.")

    def test_long_question_without_topic(self):
        values = json.loads(json.dumps(COLOR))
        values["questions"][0]["question"] = "Long " * 30
        del values["questions"][0]["header"]
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude has a question for you. First: Red, recommended. Second: Blue.")
        # Without a topic and without readable options only the fixed sentence remains
        values["questions"][0]["options"] = []
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude has a question for you.")

    def test_limit_of_the_question_as_in_speak_md(self):
        text = (SCRIPT.parent / "speak.md").read_text(encoding="utf-8")
        self.assertIn(f"longer than {QUESTION_WHOLE_MAX} characters", text)

    def test_topic_with_credentials_speaks_fixed_sentence(self):
        values = json.loads(json.dumps(COLOR))
        values["questions"][0]["question"] = "Long " * 30
        values["questions"][0]["header"] = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude has a question for you.")

    def test_question_without_readable_options_names_the_window(self):
        values = {"questions": [{"question": "Which `file`?",
                                 "options": [{"label": f"No. {i}"} for i in range(5)]}]}
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude asks: Which file? The options are in the window.")

    def test_question_too_long_or_broken_speaks_a_fixed_sentence(self):
        long = {"questions": [{"question": "Long " * 100, "options": []}]}
        for values in (long, {}, {"questions": []}, {"questions": ["x"]}, {"questions": "x"}):
            self.assertEqual(self._wait("question", "AskUserQuestion", values),
                             "Claude has a question for you.", values)

    def test_question_with_credentials_speaks_a_fixed_sentence(self):
        values = {"questions": [{"question": "Does the key sk-ant-api03-abcdefghijklmnop fit?",
                                 "options": [{"label": "Yes"}, {"label": "No"}]}]}
        self.assertEqual(self._wait("question", "AskUserQuestion", values),
                         "Claude has a question for you.")
        log = (self.tmp / "run" / "voicemill" / "playback.log").read_text(encoding="utf-8")
        self.assertIn("Question with suspected credentials", log)

    def test_plan_approve(self):
        self.assertEqual(self._wait("question", "ExitPlanMode", {"plan": "Step 1"}),
                         "Claude would like to have the plan approved.")

    def test_question_for_another_tool_silent(self):
        self.assertEqual(self._wait("question", "Bash", {"command": "ls"}), "")

    # --- Measuring points of the chain: line "Chain:" in playback.log --------------------------

    def _chains(self) -> list[dict]:
        return [json.loads(z.split("claude_speak: Chain: ", 1)[1])
                for z in self._log().splitlines() if "claude_speak: Chain: " in z]

    def test_chain_of_the_approval_with_the_id_in_the_call(self):
        chain_file = self.tmp / "chain.txt"
        (self.tmp / "speak.sh").write_text(
            f'printf "%s" "$SPEAK_CHAIN" > "{chain_file}"\n'
            f'printf "%s\\n" "$*" > "{self.log_file}"\ncat >> "{self.log_file}"\n',
            encoding="utf-8")
        values = {"command": "ls keyword-directory", "description": "List the keyword"}
        self.assertIn("keyword", self._wait("approval", "Bash", values))
        [line] = self._chains()
        # The hook found tool_id in the transcript, the input does not name it
        self.assertEqual((line["part"], line["event"], line["tool"],
                          line["tool_id"], line["transcript"], line["call"],
                          line["session_k"]),
                         ("hook", "approval", "Bash", "toolu_1", "main", "found",
                          hashlib.sha256(b"abc").hexdigest()[:16]))
        row = [line[f"{n}_ms"] for n in ("stdin", "transcript", "before_popen", "handover")]
        self.assertEqual(row, sorted(row))
        # The same ID plus the wall clock time of the call in the environment of speak.sh
        ident, ms = chain_file.read_text(encoding="utf-8").split()
        self.assertEqual(ident, line["chain"])
        self.assertGreaterEqual(int(ms), line["t0_ms"])
        # Nothing from tool_input in the log
        self.assertNotIn("keyword", self._log().lower())

    def test_chain_only_with_a_handover(self):
        # Outside the conversation mode the stop hook does not speak: no line
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual((rc, call, self._log()), (0, "", ""))
        rc, _ = self._run("stop", {"session_id": "abc",
                                   "last_assistant_message": "<!-- speak: Hello. -->"})
        [line] = self._chains()
        self.assertEqual((line["event"], line["part"]), ("stop", "hook"))
        self.assertNotIn("tool", line)
        self.assertNotIn("transcript", line)

    def test_question_without_conversation_mode_silent(self):
        self.assertEqual(self._wait("question", "AskUserQuestion", COLOR,
                                    {"type": "user", "message": {"content": "Hello"}}), "")

    def test_question_speaks_the_open_marker_first(self):
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        question = "Done. <!-- speak: Version one is out. Which color? -->"
        self.assertEqual(self._wait("question", "AskUserQuestion", COLOR, START, payload,
                                    self._claude(question)),
                         "Version one is out. Which color? Claude asks: Which color? "
                         "First: Red, recommended. Second: Blue.")
        # The stop hook after the answer does not repeat the marker
        self.assertEqual(self._stop(question), "")

    def test_after_the_question_approval_and_notification_stay_silent(self):
        # Measured on 2026-12-02: PreToolUse, 60 ms later PermissionRequest for the same
        # question, after 6 s Notification; only the first announcement sounds
        self.assertNotEqual(self._wait("question", "AskUserQuestion", COLOR), "")
        self.assertEqual(self._wait("approval", "AskUserQuestion", COLOR), "")
        self.assertEqual(self._wait("approval", "ExitPlanMode", {}), "")
        self.assertEqual(self._question(START), "")
        # A form of an MCP server Notification still announces
        self.assertTrue(self._notice(START, kind="elicitation_dialog")
                        .endswith("Claude is waiting for your input."))

    def test_new_input_lifts_the_announcement(self):
        self._wait("approval", "Bash", {"command": "ls"})
        self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Go on"})[0], 0)
        self.assertTrue(self._question(START).endswith("Claude has a question for you."))

    def test_old_announcement_does_not_hold_up_notification(self):
        self._wait("approval", "Bash", {"command": "ls"})
        file = next((self.tmp / "run" / "voicemill" / "announced").iterdir())
        file.write_text(f"{time.time() - 300:.0f}\n", encoding="utf-8")
        self.assertTrue(self._notice(START).endswith("Claude is waiting for your approval."))

    def test_approval_of_a_subagent_does_not_wait(self):
        # The call is in the transcript of the subagent, never in transcript_path (measured on
        # Stimmwerk, 2026-12-07); waiting there would bring no marker, only three seconds
        dir = self.tmp / "session" / "subagents"
        dir.mkdir(parents=True)
        values = {"command": "ls", "description": "List the files"}
        call = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": values}]}}
        (dir / "agent-a1.jsonl").write_text(
            json.dumps({"type": "user", "message": {"content": "Check this"}}) + "\n"
            + json.dumps(call) + "\n", encoding="utf-8")
        begin = time.monotonic()
        self.assertEqual(self._wait("approval", "Bash", values, call_there=False),
                         "Claude is waiting for your approval for a command: List the files.")
        self.assertLess(time.monotonic() - begin, 0.9)  # below APPROVAL_WAIT

    def test_approval_with_an_old_identical_call_waits_only_briefly(self):
        # The identical call is there but does not count: CALL_WAIT_ON, no later search
        values = {"command": "ls", "description": "List the files"}
        begin = time.monotonic()
        self._wait("approval", "Bash", values, START, _call("toolu_old", "Bash", values, -60),
                   call_there=False)
        self.assertLess(time.monotonic() - begin, 2.5)
        self.assertNotIn("--until-result", self.options)
        [line] = self._chains()
        self.assertEqual((line["transcript"], line["call"]), ("main", "none"))
        self.assertNotIn("tool_id", line)

    def test_approval_without_a_readable_transcript_does_not_wait(self):
        # Missing file and null byte in the path: the announcement comes at once and sounds to the
        # end. The hook then knows the mode only from its file
        import claude_speak
        with mock.patch.object(claude_speak, "state_dir",
                               return_value=self.tmp / "run" / "voicemill"):
            claude_speak.mode_write("abc", "on")
        values = {"command": "ls", "description": "List the files"}
        for path in (str(self.tmp / "missing.jsonl"), "/x\0.jsonl"):
            with self.subTest(path=path):
                begin = time.monotonic()
                self.assertEqual(
                    self._wait("approval", "Bash", values, transcript_path=path),
                    "Claude is waiting for your approval for a command: List the files.")
                self.assertLess(time.monotonic() - begin, 2)
                self.assertNotIn("--until-result", self.options)

    def test_approval_sounds_before_its_call_and_supplies_it_later(self):
        # Claude Code writes an answer into the transcript only as a whole (measured on Stimmwerk,
        # 2026-12-24): the announcement does not wait for it, the service gets the ID later
        values = {"command": "ls", "description": "List the files"}
        path = self._transcript(START)
        begin = time.monotonic()
        hook = subprocess.Popen([sys.executable, str(SCRIPT), "approval"], stdin=subprocess.PIPE,
                                text=True, env=self._env(), stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL)
        self.addCleanup(hook.stdout.close)
        self.addCleanup(hook.kill)
        hook.stdin.write(json.dumps({
            "session_id": "abc", "tool_name": "Bash", "tool_input": values,
            "transcript_path": path, "permission_mode": "default"}))
        hook.stdin.close()
        while not (self.log_file.exists() and "List the" in self.log_file.read_text("utf-8")):
            self.assertLess(time.monotonic() - begin, 2.5)
            time.sleep(0.02)
        self.assertGreaterEqual(time.monotonic() - begin, 1)
        header = self.log_file.read_text(encoding="utf-8").split("\n", 1)[0].split(" ")
        target = Path(header[header.index("--id-from") + 1])
        self.assertEqual(header[header.index("--transcript") + 1], path)
        # From the start of the hook on: a result from before belongs to an earlier equal command
        self.assertEqual(header[header.index("--result-from") + 1],
                         header[header.index("--supersede") + 1])
        self.assertNotIn("--until-result", header)
        self.assertFalse(target.exists())
        with open(path, "a", encoding="utf-8") as file:
            file.write(json.dumps(_call("toolu_1", "Bash", values, -1.5)) + "\n")
        self.assertEqual(hook.wait(timeout=5), 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "toolu_1\n")
        hook_line, after = self._chains()
        self.assertEqual((hook_line["transcript"], hook_line["call"],
                          hook_line["permission_mode"]), ("timeout", "later", "default"))
        self.assertEqual((after["part"], after["call"], after["tool_id"],
                          after["chain"]),
                         ("supplied", "found", "toolu_1", hook_line["chain"]))

    def test_approval_without_the_call_at_the_subagent_waits(self):
        # Another call in the subagent does not count: in the main thread the waiting stays
        dir = self.tmp / "session" / "subagents"
        dir.mkdir(parents=True)
        foreign = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_9", "name": "Bash", "input": {"command": "pwd"}}]}}
        (dir / "agent-a2.jsonl").write_text(json.dumps(foreign) + "\n", encoding="utf-8")
        # Without the later search (CALL_LATER) the hook ends with the handover
        short = self.tmp / "short.py"
        short.write_text(f"import sys\nsys.path.insert(0, {str(SCRIPT.parent)!r})\n"
                         "import claude_speak as c\nc.CALL_LATER = 0\nsys.exit(c.main())\n",
                         encoding="utf-8")
        begin = time.monotonic()
        with mock.patch.dict(globals(), {"SCRIPT": short}):
            self._wait("approval", "Bash", {"command": "ls"}, call_there=False)
        self.assertGreaterEqual(time.monotonic() - begin, 1)
        line, after = self._chains()
        self.assertEqual((line["transcript"], after["call"]), ("timeout", "none"))
        self.assertNotIn("tool_id", after)

    def test_approval_with_description_without_command(self):
        call = self._wait("approval", "Bash", {"command": "rm -rf build/",
                                               "description": "Delete the build directory"})
        self.assertEqual(call, "Claude is waiting for your approval for a command: "
                               "Delete the build directory.")

    def test_approval_per_tool(self):
        for tool, values, sentence in (
                ("Bash", {"command": "ls"}, "Claude is waiting for your approval for a command."),
                ("Write", {"file_path": "/x/y.py"},
                 "Claude is waiting for your approval to write a file."),
                ("mcp__github__create_issue", {},
                 "Claude is waiting for your approval for a tool of an MCP server."),
                ("Unknown", {"description": "Do something"},
                 "Claude is waiting for your approval: Do something."),
                ("Bash", {"description": "x" * 200},
                 "Claude is waiting for your approval for a command.")):
            self.assertEqual(self._wait("approval", tool, values), sentence, tool)

    def test_approval_description_with_credentials_stays_out(self):
        call = self._wait("approval", "Bash", {
            "command": "curl …", "description": "Fetch with Bearer abcdefghijklmnopqrstuvwxyz"})
        self.assertEqual(call, "Claude is waiting for your approval for a command.")

    def test_approval_without_conversation_mode_silent(self):
        for argument in ("off", "file"):
            self.assertEqual(self._wait("approval", "Bash", {"command": "ls"}, START,
                                        self._command(argument)), "", argument)

    def test_marker_with_credentials_is_dropped(self):
        call = self._stop("Done. <!-- speak: The key is "
                          "ghp_abcdefghijklmnopqrstuvwxyz0123. -->")
        self.assertTrue(call.endswith("\nDone, the answer is in the text."), call)
        log = (self.tmp / "run" / "voicemill" / "playback.log").read_text(encoding="utf-8")
        self.assertIn("Speech marker with suspected credentials dropped", log)

    def test_open_marker_with_credentials_stays_silent(self):
        payload = {"type": "user", "message": {"role": "user", "content": "Go on"}}
        question = "<!-- speak: Password: Summer2026! Does that fit? -->"
        self.assertEqual(self._question(START, payload, self._claude(question)),
                         "-v colleague -t 1.0 --louder 8 --source abc --priority --fixed Claude "
                         "has a question for you. -\nClaude has a question for you.")
        # The stop hook does not speak it afterwards either, and no fallback
        self.assertEqual(self._stop(question), "")

    # --- Mode per session in a file ------------------------------------------------------

    def _mode(self) -> str | None:
        dir = self.tmp / "run" / "voicemill" / "mode"
        files = list(dir.iterdir()) if dir.exists() else []
        return files[0].read_text(encoding="utf-8").strip() if len(files) == 1 else None

    def _start(self, session: str = "abc", source: str = "compact", transcript: str = "") -> str:
        payload = {"session_id": session, "source": source}
        if transcript:
            payload["transcript_path"] = transcript
        run = subprocess.run([sys.executable, str(SCRIPT), "start"], input=json.dumps(payload),
                             text=True, capture_output=True, env=self._env())
        self.assertEqual(run.returncode, 0)
        return run.stdout

    def test_speak_records_the_mode(self):
        for payload, expected in (("/speak off", "off"), ("/speak file", "file"),
                                  ("  /speak  Off.", "off"), ("/speak", "on"),
                                  ("/speak please", "on"), ("$speak off", "off"),
                                  ("$speak", "on")):
            self.assertEqual(self._prompt(payload), ("", ""), payload)
            self.assertEqual(self._mode(), expected, payload)

    def test_mute_switch_does_not_change_the_mode(self):
        for payload in ("/speak mute", "$speak mute", "/speak Unmute."):
            _, output = self._prompt(payload)
            self.assertEqual(json.loads(output)["decision"], "block", payload)
            self.assertIsNone(self._mode(), payload)
        # In the transcript the call before counts, say if the hook was missing
        self.assertEqual(self._notice(START, self._command("off"), self._command("mute")), "")
        self.assertNotEqual(self._notice(START, self._command("unmute")), "")

    def test_speak_full_goes_to_claude_and_does_not_change_the_mode(self):
        # Without a mode file the stop hook would speak every marker: no block
        for payload in ("/speak full", "/speak Full.", "/speak full project"):
            self.assertEqual(self._prompt(payload), ("", ""), payload)
            self.assertIsNone(self._mode(), payload)
        # Neither muted nor unmuted
        self.assertFalse((self.tmp / ".cache" / "voicemill" / "mute").exists())
        self.assertFalse((self.tmp / ".cache" / "voicemill" / "muted-projects").exists())
        self._prompt("/speak file")
        self._prompt("/speak")
        self._prompt("/speak full")
        self.assertEqual(self._mode(), "on")
        # Without a mode file the mode before counts in the transcript
        shutil.rmtree(self.tmp / "run" / "voicemill" / "mode")
        self.assertEqual(self._notice(START, self._command("off"), self._command("full")), "")
        self.assertNotEqual(self._notice(START, self._command("full")), "")

    def test_speak_full_blocks_when_nobody_heard(self):
        def block(payload: str) -> str:
            _, output = self._prompt(payload)
            return json.loads(output)["reason"] if output else ""

        self.assertIn("Codex", block("$speak full"))
        self._prompt("/speak off")
        self.assertIn("off in this session", block("/speak full"))
        self.assertEqual(self._mode(), "off")
        self._prompt("/speak file")
        self.assertIn("file mode", block("/speak full"))
        self.assertEqual(self._mode(), "file")
        self._prompt("/speak")
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True, exist_ok=True)
        mute.write_text("1700000000\n", encoding="utf-8")
        self.assertIn("is muted", block("/speak full"))
        # Blocked also means: no note for the stop branch
        notes = self.tmp / "run" / "voicemill" / "full"
        self.assertEqual(list(notes.iterdir()) if notes.exists() else [], [])
        mute.unlink()
        self.assertEqual(block("/speak full"), "")
        self.assertEqual(len(list(notes.iterdir())), 1)

    def test_mute_stops_the_service_here(self):
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        mute.write_text("1700000000\n", encoding="utf-8")
        reply = {"last_assistant_message": "<!-- speak: Hello. -->"}
        self.assertEqual(self._run("stop", reply), (0, ""))
        self.assertEqual(self._run("notification", {"notification_type": "permission_prompt",
                                                    "transcript_path": self._transcript(START)}),
                         (0, ""))
        mute.unlink()
        self.assertEqual(self._run("stop", reply), (0, "-v colleague -t 1.0 --louder 8 -\nHello."))

    def test_other_inputs_record_nothing(self):
        for payload in ("Go on", "/speakx off", "please /speak off", "Shh",
                        "speak off", "please $speak off", "$speakx off"):
            self.log_file.unlink(missing_ok=True)
            self._prompt(payload)
            self.assertIsNone(self._mode(), payload)

    def test_off_survives_compaction(self):
        self._prompt("/speak off")
        self.assertEqual(self._start(), "")
        rc, call = self._run("stop", {"session_id": "abc",
                                      "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual((rc, call), (0, ""))
        # Another session keeps speaking
        rc, call = self._run("stop", {"session_id": "xyz",
                                      "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertTrue(call.endswith("Hello."), call)

    def test_file_survives_compaction(self):
        self._prompt("/speak file")
        context = json.loads(self._start())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("set to file", context)
        self.assertIn("--file", context)
        self.assertNotIn("from the start", context)
        self.assertNotIn("Confirm", context)
        # The section refers to "Brief", "Natural" and "When it is up to you"; without them the
        # rules for the spoken version would be missing. The speech marker does not belong to it
        self.assertIn("### Brief", context)
        self.assertIn("### Natural", context)
        self.assertIn("### When it is up to you", context)
        self.assertNotIn("<!-- speak:", context)
        self.assertNotIn("### What else applies", context)
        self.assertNotIn("With `full`", context)
        rc, call = self._run("stop", {"session_id": "abc",
                                      "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual((rc, call), (0, ""))

    def test_on_again_after_off(self):
        self._prompt("/speak off")
        self._prompt("/speak")
        self.assertIn("from the start", self._start())

    def test_mode_file_comes_before_the_transcript(self):
        self._prompt("/speak off")
        self.assertEqual(self._notice(START), "")
        self._prompt("/speak")
        self.assertTrue(self._notice(self._command("off")).endswith("approval."))

    def test_without_session_and_write_access_no_abort(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "prompt"],
                             input=json.dumps({"prompt": "/speak off"}),
                             text=True, capture_output=True, env=self._env())
        self.assertEqual((run.returncode, run.stdout), (0, ""))
        self.assertIsNone(self._mode())
        (self.tmp / "file").write_text("", encoding="utf-8")
        run = subprocess.run([sys.executable, str(SCRIPT), "prompt"],
                             input=json.dumps({"prompt": "/speak off", "session_id": "abc"}),
                             text=True, capture_output=True,
                             env=self._env({"XDG_RUNTIME_DIR": str(self.tmp / "file")}))
        self.assertEqual((run.returncode, run.stdout), (0, ""))
        self.assertIn("Mode not recorded", run.stderr)

    def test_old_mode_files_are_removed(self):
        dir = self.tmp / "run" / "voicemill" / "mode"
        dir.mkdir(parents=True)
        old = dir / "0123456789abcdef"
        old.write_text("off\n", encoding="utf-8")
        os.utime(old, (0, 0))
        self._prompt("/speak file")
        self.assertFalse(old.exists())
        self.assertEqual(self._mode(), "file")

    # --- Fork: new ID, history of the original session in the transcript -------------------

    def test_fork_takes_the_mode_from_the_transcript(self):
        history = self._transcript(START, self._command("off"))
        self.assertEqual(self._start("fork1", "fork", history), "")
        self.assertEqual(self._mode(), "off")
        rc, call = self._run("stop", {"session_id": "fork1",
                                      "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual((rc, call), (0, ""))

    def test_fork_in_file_mode(self):
        context = self._start("fork1", "fork", self._transcript(START, self._command("file")))
        self.assertIn("set to file", context)
        self.assertEqual(self._mode(), "file")

    def test_new_session_reads_no_transcript_and_records_on(self):
        # After /clear or at the start a transcript does not belong to an earlier mode
        context = self._start("new", "startup", self._transcript(START, self._command("off")))
        self.assertIn("from the start", context)
        self.assertEqual(self._mode(), "on")

    def test_fork_without_hint_in_the_transcript_starts_with_sound(self):
        context = self._start("fork1", "fork", self._transcript(self._command()))
        self.assertIn("from the start", context)
        self.assertIn("from the start",
                      self._start("fork2", "fork", str(self.tmp / "missing.jsonl")))

    # --- Fallback when the speech marker is missing ---------------------------------------

    def _log(self) -> str:
        file = self.tmp / "run" / "voicemill" / "playback.log"
        return file.read_text(encoding="utf-8") if file.exists() else ""

    def test_without_marker_in_conversation_mode_the_fallback_speaks(self):
        self._start("abc", "startup")
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual(rc, 0)
        self.assertEqual(call, "-v colleague -t 1.0 --louder 8 --source abc --fixed Done, the "
                               "answer is in the text. -\nDone, the answer is in the text.")
        self.assertRegex(self._log(), r"\d\d:\d\d:\d\d claude_speak: Answer without speech marker")

    def test_marker_only_as_an_example_speaks_the_fallback_with_its_own_line(self):
        # A marker in backticks is an example; the log separates it from a forgotten one, so
        # that the lines "Answer without speech marker" keep counting what they are meant to
        self._start("abc", "startup")
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message":
                                      "The marker `<!-- speak: … -->` stands at the end."})
        self.assertEqual(rc, 0)
        self.assertTrue(call.endswith("Done, the answer is in the text."), call)
        self.assertIn("Speech marker only as an example (code block or mention), fallback",
                      self._log())
        self.assertNotIn("Answer without speech marker", self._log())

    def _abort(self, session: str, error: str, text: str = "", transcript: str = "") -> str:
        self.log_file.unlink(missing_ok=True)
        payload = {"session_id": session, "hook_event_name": "StopFailure", "error": error,
                   "last_assistant_message": text}
        if transcript:
            payload["transcript_path"] = transcript
        rc, call = self._run("abort", payload)
        self.assertEqual(rc, 0)
        return call

    def test_abort_speaks_the_sentence_never_the_error_text(self):
        # This is how StopFailure came on 2026-12-02 at a 529 (field error, error text, without
        # error_details); the error text is foreign text and does not sound
        self._start("abc", "startup")
        call = self._abort("abc", "server_error", "API Error: 529 Overloaded. Key x")
        sentence = ("Claude stopped because of an error of the API. Write on, and Claude tries "
                    "again.")
        self.assertEqual(call,
                         f"-v colleague -t 1.0 --louder 8 --source abc --fixed {sentence} -\n"
                         f"{sentence}")
        self.assertRegex(self._log(), r"Abort by error server_error \(\w+\), announced")

    def test_abort_without_conversation_mode_silent_with_a_line(self):
        self.assertEqual(self._abort("abc", "rate_limit"), "")
        self.assertIn("silent: conversation mode not recognizable", self._log())

    def test_abort_speaks_an_open_marker_first(self):
        # Answer with marker, then a tool, then the next request fails. The error entry in the
        # transcript has the format measured on 2026-12-02
        self._start("abc", "startup")
        transcript = self._transcript(
            {"type": "user", "message": {"role": "user", "content": "Go on"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "text", "text": "Done.\n\n<!-- speak: The tests are green. -->"},
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {}}]}},
            {"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
            {"type": "assistant", "isApiErrorMessage": True, "error": "server_error",
             "message": {"role": "assistant", "content": [
                 {"type": "text", "text": "API Error: Connection lost mid-response."}]}})
        call = self._abort("abc", "server_error", transcript=transcript)
        self.assertTrue(call.endswith("-\nThe tests are green. Claude stopped because of an "
                                      "error of the API. Write on, and Claude tries again."), call)

    def test_abort_once_per_account_or_session(self):
        limit = "You've hit your 5-hour limit · resets 11:40pm (Europe/Berlin)"
        for session in ("abc", "def"):
            self._start(session, "startup")
        # The limit applies to the account: the second session stays silent
        self.assertTrue(self._abort("abc", "rate_limit", limit).endswith(
            "The five-hour limit is reached. It continues at eleven forty PM."))
        self.assertEqual(self._abort("def", "rate_limit", limit), "")
        self.assertIn("silent: announced already", self._log())
        # An error of the API applies per session; a new input releases it again
        self.assertTrue(self._abort("abc", "server_error"))
        self.assertEqual(self._abort("abc", "server_error"), "")
        self.assertTrue(self._abort("def", "server_error"))
        self._prompt("go on")
        self.assertTrue(self._abort("abc", "server_error"))
        self.assertEqual(self._abort("def", "rate_limit", limit), "")  # the account stays

    def test_fallback_also_from_the_transcript(self):
        # A session from before the update has no file
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "",
                                      "transcript_path": self._transcript(START)})
        self.assertEqual(rc, 0)
        self.assertTrue(call.endswith("Done, the answer is in the text."), call)

    def test_no_fallback_when_the_session_only_pauses(self):
        # Background work or a wake-up: the answer is an interim message without a marker
        self._start("abc", "startup")
        for field, value in (("background_tasks", [{"id": "b1", "type": "shell"}]),
                             ("session_crons", [{"id": "c1", "recurring": False}])):
            rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "Text.",
                                          field: value})
            self.assertEqual((rc, call), (0, ""), field)
        self.assertEqual(self._log(), "")
        # Empty lists mean: nothing in progress
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "Text.",
                                      "background_tasks": [], "session_crons": []})
        self.assertTrue(call.endswith("Done, the answer is in the text."), call)

    def test_compaction_without_mode_file_reads_the_transcript(self):
        # The file is cleared away, the transcript says off: compaction does not turn it on
        self.assertEqual(self._start("abc", "compact",
                                     self._transcript(START, self._command("off"))), "")
        self.assertEqual(self._mode(), "off")

    def test_no_fallback_outside_conversation_mode(self):
        # Mode off, file mode or no hint at the mode: silent, no line
        for previous in ("/speak off", "/speak file", None):
            self.log_file.unlink(missing_ok=True)
            shutil.rmtree(self.tmp / "run", ignore_errors=True)
            if previous:
                self._prompt(previous)
            rc, call = self._run("stop", {"session_id": "abc",
                                          "last_assistant_message": "Text."})
            self.assertEqual((rc, call), (0, ""), previous)
            self.assertEqual(self._log(), "", previous)

    def test_fallback_without_write_access_to_the_log(self):
        self._start("abc", "startup")
        log = self.tmp / "run" / "voicemill" / "playback.log"
        log.mkdir()  # a directory instead of the file: open fails
        rc, call = self._run("stop", {"session_id": "abc", "last_assistant_message": "Text."})
        self.assertEqual(rc, 0)
        self.assertTrue(call.endswith("Done, the answer is in the text."), call)

    def test_missing_voicemill_does_not_abort(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "stop"],
                             input=json.dumps({"last_assistant_message": "<!-- speak: x -->"}),
                             text=True, capture_output=True,
                             env={"VOICEMILL_DIR": str(self.tmp / "missing"),
                                  "PATH": "/usr/bin:/bin", "HOME": str(self.tmp)})
        # HOME in the test directory: otherwise the settings file of the device the test runs
        # on would count, and with its device choice the job would go out via ssh
        self.assertEqual(run.returncode, 0)
        self.assertIn("speak.sh missing", run.stderr)


class FileWithoutMlx(unittest.TestCase):
    """file: fetch the sound via a fake ssh, store it as a file, print the path. A fake ffmpeg
    in PATH replaces the real one, otherwise the test would find the one from Homebrew."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="file"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log_file, self.payload = self.tmp / "ssh.txt", self.tmp / "stdin.txt"
        self._script("ssh", 'printf "%s\\n" "$*" >> "$LOG_FILE"\n'
                            'case "$*" in *--deliver*) cat > "$PAYLOAD"; printf PCMPCM;; esac\n')
        self._script("ffmpeg", 'for a; do target="$a"; done; printf MP3 > "$target"\n')
        self._script("python3", f'exec "{sys.executable}" "$@"\n')
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_CACHE_HOME": str(self.tmp / "cache"),
                    "XDG_CONFIG_HOME": str(self.tmp / "config"),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"), "SPEAK_REMOTE": "mac",
                    "LOG_FILE": str(self.log_file), "PAYLOAD": str(self.payload)}
        self.dir = (self.tmp / "Library" / "Caches" / "voicemill" / "files"
                    if sys.platform == "darwin"
                    else self.tmp / "cache" / "voicemill" / "files")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _script(self, name: str, body: str) -> None:
        file = self.bin / name
        file.write_text("#!/bin/sh\n" + body, encoding="utf-8")
        file.chmod(0o755)

    def _run(self, *arguments: str, env: dict | None = None,
             command: list[str] | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(command or [sys.executable, str(SCRIPT), "file", *arguments],
                              text=True, capture_output=True, timeout=20,
                              env={**self.env, **(env or {})})

    def test_mp3_with_sound_from_the_mac(self):
        run = self._run("-v", "lecturer", "Hello, I am done.")
        self.assertEqual(run.returncode, 0, run.stderr)
        path = Path(run.stdout.strip())
        self.assertEqual((path.parent, path.suffix), (self.dir, ".mp3"))
        self.assertEqual(self.dir.stat().st_mode & 0o777, 0o700)
        self.assertEqual(path.read_bytes(), b"MP3")
        self.assertEqual(self.payload.read_text(encoding="utf-8"), "Hello, I am done.")
        call = self.log_file.read_text(encoding="utf-8")
        for part in ("-v lecturer", "-t 1.0", "--louder 8", "--deliver -"):
            self.assertIn(part, call)

    def test_without_ffmpeg_a_wav(self):
        import wave
        self._script("ffmpeg", 'for a; do target="$a"; done; printf half > "$target"; exit 1\n')
        run = self._run("Hello.")
        self.assertEqual(run.returncode, 0, run.stderr)
        path = Path(run.stdout.strip())
        self.assertEqual(path.suffix, ".wav")
        with wave.open(str(path)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()),
                             (1, 2, 24000))
            self.assertEqual(w.readframes(10), b"PCMPCM")
        # No half MP3 stays behind
        self.assertEqual([p.suffix for p in self.dir.iterdir()], [".wav"])

    def test_mac_unreachable_one_sentence_and_exit_1(self):
        self._script("ssh", 'echo "ssh: connect to host mac port 22: Connection refused" >&2; '
                            "exit 255\n")
        run = self._run("Hello.")
        self.assertEqual(run.returncode, 1)
        self.assertEqual(run.stdout, "")
        self.assertIn("No sound from mac: ssh: connect to host mac port 22: "
                      "Connection refused", run.stderr)
        self.assertFalse(self.dir.exists() and any(self.dir.iterdir()))

    def test_without_mac_one_sentence_and_exit_1(self):
        env = {k: v for k, v in self.env.items() if k != "SPEAK_REMOTE"}
        run = subprocess.run([sys.executable, str(SCRIPT), "file", "Hello."], text=True,
                             capture_output=True, timeout=20, env=env)
        self.assertEqual(run.returncode, 1)
        self.assertIn("No computer to compute", run.stderr)
        self.assertFalse(self.log_file.exists())

    def test_mac_from_the_stop_hook_prefix(self):
        # Claude calls file via Bash, where the prefix before the hook command is missing
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{
            "type": "command",
            "command": "SPEAK_REMOTE=computer python3 "
                       "x/integrations/claude-code/claude_speak.py stop"}]}]}}),
            encoding="utf-8")
        env = {k: v for k, v in self.env.items() if k != "SPEAK_REMOTE"}
        run = subprocess.run([sys.executable, str(SCRIPT), "file", "Hello."], text=True,
                             capture_output=True, timeout=20, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("computer", self.log_file.read_text(encoding="utf-8"))

    def test_prefix_before_settings_env_as_in_the_hook(self):
        # Claude Code also sets env from settings.json in the shell; the prefix comes before
        # it, a real environment variable with a different value before both
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"env": {"SPEAK_REMOTE": "fromenv"}, "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command":
                                 "SPEAK_REMOTE=prefix python3 "
                                 "x/integrations/claude-code/claude_speak.py stop"}]}]}}),
            encoding="utf-8")
        self.assertEqual(self._run("Hello.", env={"SPEAK_REMOTE": "fromenv"}).returncode, 0)
        self.assertIn("prefix", self.log_file.read_text(encoding="utf-8"))
        self.log_file.unlink()
        self.assertEqual(self._run("Hello.", env={"SPEAK_REMOTE": "real"}).returncode, 0)
        call = self.log_file.read_text(encoding="utf-8")
        self.assertIn("real", call)
        self.assertNotIn("prefix", call)

    def test_demands_the_whole_sound(self):
        # The mark goes over ssh as env; a break-off there then ends with exit 1
        self.assertEqual(self._run("Hello.").returncode, 0)
        self.assertIn("env SPEAK_WHOLE_SOUND=1 ", self.log_file.read_text(encoding="utf-8"))

    def test_text_from_stdin_and_empty_text(self):
        run = subprocess.run([sys.executable, str(SCRIPT), "file", "-"], input="From stdin.",
                             text=True, capture_output=True, timeout=20, env=self.env)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self.payload.read_text(encoding="utf-8"), "From stdin.")
        run = self._run("   ")
        self.assertEqual(run.returncode, 1)
        self.assertIn("No text", run.stderr)

    def test_old_files_disappear(self):
        self.dir.mkdir(parents=True)
        old = self.dir / "speak-old.mp3"
        old.write_bytes(b"x")
        os.utime(old, (1, 1))
        foreign = self.dir / "other.mp3"
        foreign.write_bytes(b"x")
        os.utime(foreign, (1, 1))
        self.assertEqual(self._run("Hello.").returncode, 0)
        self.assertFalse(old.exists())
        self.assertTrue(foreign.exists())

    def test_speak_sh_without_environment_forwards(self):
        # This is how speak.md calls file mode on every device; without .venv speak.sh
        # jumps to file
        copy = self.tmp / "repo"
        copy.mkdir()
        shutil.copy(SCRIPT.parent.parent.parent / "speak.sh", copy / "speak.sh")
        (copy / "integrations").symlink_to(SCRIPT.parent.parent)
        run = self._run(command=["/bin/bash", str(copy / "speak.sh"), "--file", "-v",
                                 "colleague", "-t", "1.0", "--louder", "8", "Hello."])
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(Path(run.stdout.strip()).suffix, ".mp3")
        # Without --file the notice about the missing environment stays
        run = self._run(command=["/bin/bash", str(copy / "speak.sh"), "Hello."])
        self.assertEqual(run.returncode, 1)
        self.assertIn("Environment missing", run.stderr)


class RemoteMode(unittest.TestCase):
    """SPEAK_REMOTE: a fake ssh records its arguments and delivers "PCM",
    a player via SPEAK_PLAYER writes what it gets into a file."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="remote"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log_file, self.payload, self.output = (self.tmp / n for n in
                                                    ("ssh.txt", "stdin.txt", "sound.raw"))
        ssh = self.bin / "ssh"
        ssh.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$LOG_FILE"\n'
                       'case "$*" in *--deliver*) cat > "$PAYLOAD"; printf PCM;; esac\n',
                       encoding="utf-8")
        ssh.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"), "SPEAK_REMOTE": "mac",
                    "SPEAK_PLAYER": "/bin/sh -c 'cat > \"$OUTPUT\"'",
                    "LOG_FILE": str(self.log_file), "PAYLOAD": str(self.payload),
                    "OUTPUT": str(self.output)}

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, event: str, payload: dict) -> int:
        return subprocess.run([sys.executable, str(SCRIPT), event], input=json.dumps(payload),
                              text=True, capture_output=True, env=self.env,
                              timeout=20).returncode

    def _wait_for(self, file: Path) -> bytes:
        import time
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if file.exists() and file.stat().st_size:
                time.sleep(0.1)  # the player is still writing
                return file.read_bytes()
            time.sleep(0.05)
        return b""

    def test_stop_computes_remotely_and_plays_here(self):
        rc = self._run("stop", {"session_id": "abc",
                                "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual(rc, 0)
        self.assertEqual(self._wait_for(self.output), b"PCM")
        self.assertEqual(self.payload.read_text(encoding="utf-8"), "Hello.")
        call = self.log_file.read_text(encoding="utf-8")
        self.assertIn("-o BatchMode=yes", call)
        self.assertIn("--source abc", call)
        self.assertTrue(call.rstrip().endswith("--deliver -"), call)

    def test_prompt_ends_only_the_own_playback_and_stops_there(self):
        import claude_speak
        run = self.tmp / "run" / "voicemill"
        run.mkdir(parents=True)
        # "claude_speak" in the call: under Linux the hook checks that via /proc
        running = {q: subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                        "claude_speak"], start_new_session=True)
                   for q in ("abc", "other")}
        for q, p in running.items():
            (run / f"running-{claude_speak._ident(q)}-{p.pid}").touch()
        try:
            self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Shh"}), 0)
            self.assertIsNotNone(running["abc"].wait(timeout=5))
            self.assertIsNone(running["other"].poll())
        finally:
            for p in running.values():
                p.kill()
                p.wait()
        self.assertIn("--stop --source abc", self.log_file.read_text(encoding="utf-8"))

    @unittest.skipUnless(PS_WORKS, "neither /proc nor ps (say in a sandbox)")
    def test_foreign_pid_is_not_ended(self):
        # A marker whose PID now belongs to another process, on Linux as on macOS
        import claude_speak
        foreign = subprocess.Popen(["sleep", "30"])
        own = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                "claude_speak"])
        try:
            self.assertFalse(claude_speak._is_ours(foreign.pid))
            self.assertTrue(claude_speak._is_ours(own.pid))
        finally:
            for p in (foreign, own):
                p.kill()
                p.wait()

    def test_prompt_without_playback_opens_no_connection(self):
        # Otherwise every input would cost an ssh setup, with a sleeping Mac up to the timeout
        self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Go on"}), 0)
        with mock.patch.dict(self.env, {"SPEAK_INTERRUPT": "1"}):
            self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Go on"}), 0)
        self.assertFalse(self.log_file.exists())

    def test_stop_word_without_own_playback_hits_what_is_playing(self):
        # Only a stop word asks the Mac and the devices what is running right now
        env = {"SPEAK_DEVICES": "laptop here"}
        with mock.patch.dict(self.env, env):
            self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Shh"}), 0)
        # The stop for the device spans several lines (Python), therefore parts instead of lines
        calls = self.log_file.read_text(encoding="utf-8")
        self.assertEqual(calls.count("-o BatchMode=yes"), 2, calls)
        self.assertRegex(calls, r" mac \S*speak\.sh --stop --source abc --else-current")
        self.assertRegex(calls, r" laptop PATH=.*player\.lock")

    def test_stop_word_takes_the_devices_from_the_stop_hook(self):
        # This is how the guide has it: SPEAK_DEVICES only before the stop hook
        claude = self.tmp / ".claude"
        claude.mkdir()
        command = f"{sys.executable} {SCRIPT}"
        (claude / "settings.json").write_text(json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command",
                                 "command": f"SPEAK_DEVICES='here laptop' {command} stop"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": f"{command} prompt"}]}],
        }}), encoding="utf-8")
        self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Shh"}), 0)
        calls = self.log_file.read_text(encoding="utf-8")
        self.assertRegex(calls, r" laptop PATH=.*player\.lock")
        self.assertNotIn(" here ", calls)

    def test_stop_word_hits_the_player_here_and_no_waiting_session(self):
        import claude_speak
        dir = self.tmp / "run" / "voicemill"
        dir.mkdir(parents=True)
        lock = self.tmp / ".cache" / "voicemill" / "player.lock"
        # Holds the lock like a player that gets sound: another session or another
        # computer over ssh
        holder = subprocess.Popen([sys.executable, "-c", claude_speak.LOCK_PY, str(lock),
                                   "sleep", "30"], stdin=subprocess.PIPE)
        holder.stdin.write(b"PCM")
        holder.stdin.flush()
        queued = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                   "claude_speak"], start_new_session=True)
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not (lock.exists() and lock.read_text()):
                time.sleep(0.05)
            (dir / f"running-{claude_speak._ident('uvw')}-{queued.pid}").touch()
            self.assertEqual(self._run("prompt", {"session_id": "abc", "prompt": "Shh"}), 0)
            self.assertNotEqual(holder.wait(timeout=5), 0)
            self.assertIsNone(queued.poll())
        finally:
            for process in (holder, queued):
                process.kill()
                process.wait()
            holder.stdin.close()

    def test_command_quotes_for_the_remote_shell(self):
        import claude_speak
        with mock.patch.dict(os.environ, {"SPEAK_REMOTE_REPO": "~/Repos/my repo"}):
            command = claude_speak.remote_command("mac", ["--announce", "From X.", "-"])
        self.assertEqual(command[-2], "mac")
        self.assertEqual(command[-1], "\"$HOME\"/'Repos/my repo/speak.sh' --announce 'From X.' -")

    def test_player_the_first_available(self):
        import claude_speak
        aplay = self.bin / "aplay"
        aplay.write_text("#!/bin/sh\n", encoding="utf-8")
        aplay.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}), \
                mock.patch.dict(os.environ, {}, clear=False) as environment:
            environment.pop("SPEAK_PLAYER", None)
            self.assertEqual(claude_speak.player_command()[0], "aplay")

    def test_ffmpeg_via_audiotoolbox_only_on_macos(self):
        import claude_speak
        for name in ("ffmpeg", "ffplay"):
            file = self.bin / name
            file.write_text("#!/bin/sh\n", encoding="utf-8")
            file.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}), \
                mock.patch.dict(os.environ, {}, clear=False) as environment:
            environment.pop("SPEAK_PLAYER", None)
            for platform, expected in (("darwin", "ffmpeg"), ("linux", "ffplay")):
                with mock.patch.object(claude_speak.sys, "platform", platform):
                    self.assertEqual(claude_speak.player_command()[0], expected, platform)

    def _core(self, dir: Path) -> Path:
        """Core as in the bundle of the app: speak.sh and VERSION, next to it python/bin/python3."""
        core = dir / "voicemill"
        core.mkdir(parents=True)
        (core / "speak.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (core / "VERSION").write_text("v1.2.3\n", encoding="utf-8")
        py = dir / "python" / "bin" / "python3"
        py.parent.mkdir(parents=True)
        py.write_text("#!/bin/sh\n", encoding="utf-8")
        py.chmod(0o755)
        return core

    def test_without_ffmpeg_on_macos_sounddevice_from_the_bundle(self):
        # A Mac with the app only has neither ffmpeg nor ffplay
        import claude_speak
        core = self._core(self.tmp / "voicemill.app" / "Contents" / "Resources")
        with mock.patch.dict(os.environ, {"PATH": str(self.bin), "VOICEMILL_DIR": str(core)}), \
                mock.patch.object(claude_speak.sys, "platform", "darwin"):
            os.environ.pop("SPEAK_PLAYER", None)
            player = claude_speak.player_command()
        self.assertEqual(player[0], str(core.parent / "python" / "bin" / "python3"))
        self.assertEqual(player[-1], claude_speak.SD_PLAYER_PY)

    def test_python_next_to_a_clone_does_not_count(self):
        # Without .app in the path a directory python/ next to the core is no bundle
        import claude_speak
        core = self._core(self.tmp / "somewhere")
        with mock.patch.dict(os.environ, {"PATH": str(self.bin), "VOICEMILL_DIR": str(core)}), \
                mock.patch.object(claude_speak.sys, "platform", "darwin"):
            os.environ.pop("SPEAK_PLAYER", None)
            self.assertIsNone(claude_speak.core_python())
            self.assertIsNone(claude_speak.player_command())

    def test_sounddevice_player_fits_into_single_quotes(self):
        # PLAYER_CHOICE passes it in '...' to sh, REMOTE_PLAYER_NAME reads up to the next ;
        import claude_speak
        self.assertNotIn("'", claude_speak.SD_PLAYER_PY)
        self.assertNotIn(";", claude_speak.SD_PLAYER_PY)
        compile(claude_speak.SD_PLAYER_PY, "<player>", "exec")
        self.assertIn(claude_speak.APP_PYTHON, hook_setup().REMOTE_PLAYER_NAME)

    def test_version_from_the_bundle_without_git(self):
        # Without Command Line Tools git opened a dialog; in the bundle VERSION is there
        import claude_speak
        core = self._core(self.tmp / "voicemill.app" / "Contents" / "Resources")
        with mock.patch.object(claude_speak, "REPO", core), \
                mock.patch.object(claude_speak, "_run") as run:
            self.assertEqual(hook_setup()._version_here(), "v1.2.3")
        run.assert_not_called()

    def test_ssh_gives_up_a_dead_connection(self):
        import claude_speak
        command = claude_speak.remote_command("mac", ["-"])
        self.assertIn("ServerAliveInterval=5", command)
        self.assertIn("ServerAliveCountMax=3", command)

    def _play_with_limits(self, ssh_script: str, player: str,
                          upper_limit: float = 0.5) -> tuple[float, list[str]]:
        """play in the same process, with deadlines of half a second."""
        import time

        import claude_speak
        (self.bin / "ssh").write_text(ssh_script, encoding="utf-8")
        environment = {**self.env, "SPEAK_PLAYER": player}
        with mock.patch.dict(os.environ, environment), \
                mock.patch.multiple(claude_speak, LIMIT_BASE=upper_limit,
                                    LIMIT_PER_CHAR=0, RUN_ON=0.5), \
                self.assertLogs("claude_speak", "ERROR") as log:
            os.environ.pop("SPEAK_DEVICES", None)
            begin = time.monotonic()
            rc = claude_speak.play({"args": ["--source", "abc"], "text": "Hello.",
                                    "source": "abc"})
            duration = time.monotonic() - begin
        self.assertEqual(rc, 0)
        self.assertEqual(list((self.tmp / "run" / "voicemill").glob("running-*")), [])
        return duration, log.output

    def test_log_with_time_also_for_foreign_messages(self):
        # Messages of ssh and player stand in the log with the time, not raw in between
        self.env["SPEAK_PLAYER"] = "/bin/sh -c 'cat > /dev/null; echo broken >&2; exit 3'"
        self.assertEqual(self._run("stop", {"session_id": "abc", "last_assistant_message":
                                            "<!-- speak: Hello. -->"}), 0)
        log = self.tmp / "run" / "voicemill" / "playback.log"
        import time
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not all(t in (
                log.read_text(encoding="utf-8") if log.exists() else "")
                for t in ("ended with", "broken")):
            time.sleep(0.05)
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertTrue(any("Player on here: broken" in z for z in lines), lines)
        self.assertTrue(any("Job: 6 characters" in z for z in lines), lines)
        for line in lines:
            self.assertRegex(line, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d claude_speak: ")

    def test_hung_player_ends_at_the_upper_limit(self):
        # Like a laptop that falls asleep during playback: the player does not read on
        duration, messages = self._play_with_limits(
            '#!/bin/sh\ncat > /dev/null; printf PCM\n', "sleep 30")
        self.assertLess(duration, 5)
        self.assertIn("upper limit", messages[0])

    def test_hung_compute_part_ends_after_the_player(self):
        # The player itself ends; half a second to the upper limit was not always enough for it
        # under load including the start of the lock, then its message came instead of this one
        duration, messages = self._play_with_limits(
            '#!/bin/sh\ncat > /dev/null; printf PCM; exec >&-; exec sleep 30\n',
            "/bin/sh -c 'cat > /dev/null'", upper_limit=3)
        self.assertLess(duration, 5)
        self.assertIn("after the player", messages[0])


class StopWordAfterService(unittest.TestCase):
    """Stop word without own output on the Mac that computes: if the service played itself, it
    held the lock here, and whoever takes it after the abort only waited. Then the lock here
    stays untouched, the devices of the device choice still get the stop."""

    def setUp(self):
        import claude_speak
        self.cs = claude_speak

    def _stop_word(self, hit: str) -> mock.MagicMock:
        with mock.patch.object(self.cs, "playback_stop", return_value=False), \
                mock.patch.object(self.cs, "_stop_here", return_value=hit) as here, \
                mock.patch.object(self.cs, "stop_others") as foreign:
            self.cs.output_stop("abc", ["--source", "abc"], "", foreign=True)
        here.assert_called_once()
        return foreign

    def test_lock_here_only_without_the_services_own_playback(self):
        self.assertFalse(self._stop_word("current").call_args.kwargs["here"])
        for hit in ("none", ""):
            self.assertTrue(self._stop_word(hit).call_args.kwargs["here"], hit)
        self._stop_word("own").assert_not_called()

    def test_without_here_the_devices_remain(self):
        tmp = Path(tempfile.mkdtemp(prefix="stopword"))
        self.addCleanup(shutil.rmtree, tmp)
        lock = tmp / "player.lock"
        lock.write_text("", encoding="utf-8")
        for here, expected in ((True, ["python", "ssh"]), (False, ["ssh"])):
            with mock.patch.object(self.cs, "player_lock", return_value=lock), \
                    mock.patch.object(self.cs, "stop_devices", return_value=["device"]), \
                    mock.patch.object(self.cs, "_wait", return_value=True), \
                    mock.patch.object(self.cs.subprocess, "Popen") as popen:
                self.cs.stop_others(here=here)
            commands = [call.args[0] for call in popen.call_args_list]
            self.assertEqual(["ssh" if b[0] == "ssh" else "python" for b in commands], expected)
            self.assertEqual(any(self.cs.STOP_PY in b for b in commands), here)


class LockAtPlayer(unittest.TestCase):
    """The lock on the device that plays (LOCK_PY) and the stop there (STOP_PY), here
    locally with a player that writes start and end into a file."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="lock"))
        self.lock = self.tmp / "dir" / "player.lock"
        self.sequence = self.tmp / "sequence.txt"
        self.processes: list[subprocess.Popen] = []

    def tearDown(self):
        for process in self.processes:
            # SIGTERM first: the holder then also ends its player, a kill would leave it standing
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            if process.stdin:
                process.stdin.close()
        shutil.rmtree(self.tmp)

    def _player(self, name: str, duration: float = 0.5, player_proc: str = "") -> subprocess.Popen:
        player_proc = player_proc or (f'echo "start $1" >> "{self.sequence}"; cat > /dev/null; '
                                      f'sleep {duration}; echo "end $1" >> "{self.sequence}"')
        process = subprocess.Popen([sys.executable, "-c", self.c.LOCK_PY, str(self.lock),
                                    "sh", "-c", player_proc, "_", name], stdin=subprocess.PIPE)
        self.processes.append(process)
        return process

    def _sequence(self) -> list[str]:
        return self.sequence.read_text(encoding="utf-8").split() if self.sequence.exists() else []

    def test_one_after_another_and_only_when_sound_arrives(self):
        # b starts first, but gets no sound yet: a must not wait for b
        b = self._player("b")
        time.sleep(0.3)
        a = self._player("a")
        a.stdin.write(b"PCM")
        a.stdin.close()
        time.sleep(0.2)
        b.stdin.write(b"PCM")
        b.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual(self._sequence(), ["start", "a", "end", "a", "start", "b", "end", "b"])

    def test_stop_ends_the_holder_and_nothing_else(self):
        stop = [sys.executable, "-c", self.c.STOP_PY, str(self.lock)]
        # The process with the PID from the file is the holder, the player its child
        a = self._player("a", player_proc=f'echo "start $1" >> "{self.sequence}"; cat > /dev/null; '
                                          "exec sleep 30")
        a.stdin.write(b"PCM")
        a.stdin.close()
        deadline = time.monotonic() + 5
        while "a" not in self._sequence() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(subprocess.run(stop, timeout=10).returncode, 0)
        self.assertNotEqual(a.wait(timeout=5), 0)
        # Lock free: the stop finds nobody and ends without an error
        self.assertEqual(subprocess.run(stop, timeout=10).returncode, 0)

    def test_mute_starts_no_player(self):
        self.lock.parent.mkdir(parents=True)
        (self.lock.parent / "mute").write_text("1700000000\n", encoding="utf-8")
        a = self._player("a")
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), self.c.MUTE_RC)
        self.assertEqual(self._sequence(), [])
        self.assertFalse((self.lock.parent / "last.pcm").exists())

    def test_expired_deadline_plays_and_clears_away(self):
        # Second line: deadline in seconds since 1970. Over means unmuted, the file goes away,
        # so that the app and older hooks on this device are unmuted again too
        self.lock.parent.mkdir(parents=True)
        mute = self.lock.parent / "mute"
        mute.write_text("1700000000\n1700000100\n", encoding="utf-8")
        a = self._player("a", duration=0)
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(self._sequence(), ["start", "a", "end", "a"])
        self.assertEqual(sorted(p.name for p in self.lock.parent.iterdir()),
                         ["last.pcm", "player.lock"])

    def test_running_or_broken_deadline_stays_muted(self):
        self.lock.parent.mkdir(parents=True)
        mute = self.lock.parent / "mute"
        for content in (f"1700000000\n{int(time.time()) + 600}\n", "1700000000\nsoon\n",
                        "1700000000\n-5\n", ""):
            with self.subTest(content=content):
                mute.write_text(content, encoding="utf-8")
                a = self._player("a", duration=0)
                a.stdin.write(b"PCM")
                a.stdin.close()
                self.assertEqual(a.wait(timeout=10), self.c.MUTE_RC)
                self.assertEqual(mute.read_text(encoding="utf-8"), content)
        self.assertEqual(self._sequence(), [])

    def _played_with(self, volume: str | None, parts: list[bytes]) -> bytes:
        """Passes parts one by one to a holder whose player writes everything into a file, and
        returns what the player got."""
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        file = self.lock.parent / "volume"
        if volume is None:
            file.unlink(missing_ok=True)
        else:
            file.write_text(volume, encoding="utf-8")
        played = self.tmp / "played.pcm"
        a = self._player("a", player_proc=f'cat > "{played}"')
        for part in parts:
            a.stdin.write(part)
            a.stdin.flush()
            time.sleep(0.05)
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        return played.read_bytes()

    def test_volume_makes_the_sound_quieter_and_records_it_unchanged(self):
        import array
        sound = array.array("h", [1000, -1000, 32767, -32768, 7, 0, 400, -400])
        raw = sound.tobytes()
        # Odd parts: a sample that reaches over two blocks must not slip
        played = self._played_with("50\n", [raw[:3], raw[3:9], raw[9:]])
        self.assertEqual(list(array.array("h", played)), [int(x * 0.25) for x in sound])
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), raw)
        self.assertEqual((self.lock.parent / "last.pcm").stat().st_mode & 0o777, 0o600)

    def test_without_or_with_broken_volume_the_sound_stays_the_same(self):
        # An odd length also arrives in full, as before
        for content in (None, "", "loud\n", "-5\n", "100\n", "250\n"):
            with self.subTest(content=content):
                self.assertEqual(self._played_with(content, [b"PC", b"M"]), b"PCM")

    def test_volume_zero_is_silent(self):
        import array
        raw = array.array("h", [1000, -1000, 32767]).tobytes()
        self.assertEqual(self._played_with("0", [raw]), bytes(len(raw)))

    def test_without_python3_the_shell_checks_the_mute_switch(self):
        # REMOTE_PLAYER on a device whose python3 knows no fcntl: without a lock, but silent
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        played = self.tmp / "played.pcm"
        for name, content in (("python3", "exit 1"), ("paplay", f'cat > "{played}"')):
            (bin_ / name).write_text(f"#!/bin/sh\n{content}\n", encoding="utf-8")
            (bin_ / name).chmod(0o755)
        environment = {"HOME": str(self.tmp), "PATH": f"{bin_}:/usr/bin:/bin"}
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        mute.write_text("1700000000\n", encoding="utf-8")
        run = subprocess.run(["/bin/sh", "-c", self.c.REMOTE_PLAYER], input=b"PCM", env=environment,
                             capture_output=True, timeout=10)
        self.assertEqual(run.returncode, self.c.MUTE_RC, run.stderr)
        self.assertFalse(played.exists())
        mute.unlink()
        run = subprocess.run(["/bin/sh", "-c", self.c.REMOTE_PLAYER], input=b"PCM", env=environment,
                             capture_output=True, timeout=10)
        self.assertEqual((run.returncode, played.read_bytes()), (0, b"PCM"), run.stderr)
        # With a deadline: silent as long as it runs or is no number; afterwards the shell plays,
        # but does not clear away, the next reader with python3 does that
        for content, silent in ((f"1700000000\n{int(time.time()) + 600}\n", True),
                                ("1700000000\nsoon\n", True), ("1700000000\n1700000100\n", False)):
            with self.subTest(content=content):
                played.unlink(missing_ok=True)
                mute.write_text(content, encoding="utf-8")
                run = subprocess.run(["/bin/sh", "-c", self.c.REMOTE_PLAYER], input=b"PCM",
                                     env=environment, capture_output=True, timeout=10)
                self.assertEqual((run.returncode, played.exists()),
                                 (self.c.MUTE_RC, False) if silent else (0, True), run.stderr)
                self.assertTrue(mute.exists())

    def test_remote_mute_read_names_start_and_deadline(self):
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        environment = {"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"}
        for content, expected in (("1700000000\n1700000100\n", "mute 1700000000 1700000100\n"),
                                  ("1700000000\n", "mute 1700000000\n"), ("", "mute\n")):
            with self.subTest(content=content):
                mute.write_text(content, encoding="utf-8")
                run = subprocess.run(["/bin/sh", "-c", hook_setup().REMOTE_MUTE_READ],
                                     env=environment,
                                     capture_output=True, text=True, timeout=10)
                self.assertEqual(run.stdout, expected)
        mute.unlink()
        run = subprocess.run(["/bin/sh", "-c", hook_setup().REMOTE_MUTE_READ],
                             env=environment,
                             capture_output=True, text=True, timeout=10)
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_the_sound_is_recorded_for_replay(self):
        output = self.tmp / "played.pcm"
        a = self._player("a", player_proc=f'cat > "{output}"')
        a.stdin.write(b"PCM-one")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(output.read_bytes(), b"PCM-one")
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), b"PCM-one")
        # An empty job does not overwrite the last answer
        b = self._player("b", player_proc="cat > /dev/null")
        b.stdin.close()
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), b"PCM-one")
        self.assertEqual(sorted(p.name for p in self.lock.parent.iterdir()),
                         ["last.pcm", "player.lock"])

    def test_stop_also_ends_the_player_and_keeps_the_start(self):
        pid = self.tmp / "player.pid"
        a = self._player("a", player_proc=f'echo $$ > "{pid}"; exec sleep 30')
        a.stdin.write(b"Start")
        a.stdin.flush()
        deadline = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        player_proc = int(pid.read_text())
        time.sleep(0.2)  # the holder has passed the block on
        subprocess.run([sys.executable, "-c", self.c.STOP_PY, str(self.lock)], timeout=10)
        self.assertEqual(a.wait(timeout=5), 143)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(player_proc, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(player_proc, 9)
            self.fail("the player is still alive after the stop")
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), b"Start")

    def test_when_the_parent_ends_the_player_ends_too(self):
        # Like ssh, which falls away on the stop word of the own session: stdin stays open
        # here, only the parent process ends. The player should not play out the buffers first
        pid = self.tmp / "player.pid"
        between = subprocess.Popen(
            [sys.executable, "-c", "import subprocess, sys; sys.exit(subprocess.call(sys.argv[1:]))",
             sys.executable, "-c", self.c.LOCK_PY, str(self.lock),
             "sh", "-c", f'echo $$ > "{pid}"; exec cat > /dev/null'], stdin=subprocess.PIPE)
        self.processes.append(between)
        between.stdin.write(b"Start")
        between.stdin.flush()
        deadline = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        player_proc = int(pid.read_text())
        time.sleep(0.2)
        between.kill()
        between.wait()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(player_proc, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(player_proc, 9)
            self.fail("the player is still alive after the end of the parent process")
        deadline = time.monotonic() + 3
        while not (self.lock.parent / "last.pcm").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), b"Start")

    def test_upper_limit_also_ends_a_hung_player(self):
        pid = self.tmp / "player.pid"
        a = self._player("a", player_proc=f'echo $$ > "{pid}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.close()  # the player does not read: it hangs, even when no more sound comes
        deadline = time.monotonic() + 5
        while not (pid.exists() and pid.read_text().strip()) and time.monotonic() < deadline:
            time.sleep(0.05)
        player_proc = int(pid.read_text())
        self.assertFalse(self.c._wait(a, 0.3, grace=2))
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(player_proc, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(player_proc, 9)
            self.fail("the player is still alive after the upper limit")

    def test_holder_reading_a_file_does_not_record(self):
        # "Replay": a stop in the middle should not shorten the last answer
        self.lock.parent.mkdir(parents=True)
        (self.lock.parent / "last.pcm").write_bytes(b"whole answer")
        source = self.tmp / "source.pcm"
        source.write_bytes(b"Start")
        with open(source, "rb") as payload:
            run = subprocess.run([sys.executable, "-c", self.c.LOCK_PY, str(self.lock),
                                  "sh", "-c", "cat > /dev/null"], stdin=payload, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual((self.lock.parent / "last.pcm").read_bytes(), b"whole answer")
        self.assertEqual(sorted(p.name for p in self.lock.parent.iterdir()),
                         ["last.pcm", "player.lock"])

    def _wait_for_start(self, name: str) -> None:
        deadline = time.monotonic() + 5
        while name not in self._sequence() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertIn(name, self._sequence())

    def test_without_ssh_the_waiting_one_ends_quietly(self):
        # A stop while waiting ends ssh; sshd tears down, the waiting one loses its parent
        a = self._player("a", player_proc=f'echo "start $1" >> "{self.sequence}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.flush()
        self._wait_for_start("a")
        parent = subprocess.Popen(
            [sys.executable, "-c",
             "import subprocess, sys\n"
             "p = subprocess.Popen(sys.argv[1:], stdin=subprocess.PIPE)\n"
             "p.stdin.write(b'PCM'); p.stdin.flush()\n"
             "print(p.pid, flush=True)\n"
             "import time; time.sleep(0.5)\n",  # die only when the child waits
             sys.executable, "-c", self.c.LOCK_PY, str(self.lock), "sh", "-c",
             f'echo "start b" >> "{self.sequence}"'], stdout=subprocess.PIPE, text=True)
        b = int(parent.stdout.readline())
        parent.wait(timeout=5)
        parent.stdout.close()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(b, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(b, 9)
            self.fail("the waiting one without a parent is still alive")
        self.assertIsNone(a.poll())  # the holder keeps playing
        self.assertEqual(self._sequence(), ["start", "a"])

    def test_hung_holder_is_replaced(self):
        # A player whose connection broke without teardown waits without end for sound
        a = self._player("a", player_proc=f'echo "start $1" >> "{self.sequence}"; exec sleep 30')
        a.stdin.write(b"PCM")
        a.stdin.flush()
        self._wait_for_start("a")
        old = time.time() - self.c.LOCK_AGE - 5
        self.lock.write_text(f"{a.pid} {old:.0f}", encoding="utf-8")
        b = self._player("b", duration=0)
        b.stdin.write(b"PCM")
        b.stdin.close()
        self.assertNotEqual(a.wait(timeout=5), 0)
        self.assertEqual(b.wait(timeout=10), 0)
        self.assertEqual(self._sequence(), ["start", "a", "start", "b", "end", "b"])

    def test_without_lock_file_it_still_plays(self):
        self.lock = self.tmp / "file" / "player.lock"
        self.lock.parent.write_text("not a dir", encoding="utf-8")
        a = self._player("a", duration=0)
        a.stdin.write(b"PCM")
        a.stdin.close()
        self.assertEqual(a.wait(timeout=10), 0)
        self.assertEqual(self._sequence(), ["start", "a", "end", "a"])

    @unittest.skipUnless(Path("/usr/bin/python3").exists(), "no /usr/bin/python3")
    def test_macos_placeholder_does_not_count_as_python(self):
        # Without Command Line Tools every call of /usr/bin/python3 opened a dialog
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        (bin_ / "uname").write_text("#!/bin/sh\necho Darwin\n", encoding="utf-8")
        for name, rc in (("without", 2), ("with", 0)):
            (bin_ / "xcode-select").write_text(f"#!/bin/sh\nexit {rc}\n", encoding="utf-8")
            for file in bin_.iterdir():
                file.chmod(0o755)
            run = subprocess.run(["/bin/sh", "-c", f"{self.c.LOCK_AVAILABLE} && echo yes || echo no"],
                                 env={"PATH": f"{bin_}:/usr/bin:/bin"}, capture_output=True,
                                 text=True, timeout=10)
            self.assertEqual(run.stdout.strip(), "no" if name == "without" else "yes", name)


class SettingsFile(unittest.TestCase):
    """~/.config/voicemill/speak.conf: defaults per device, the environment comes first."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="config"))
        self.file = self.tmp / ".config" / "voicemill" / "speak.conf"
        self.file.parent.mkdir(parents=True)
        self.log_file = self.tmp / "call.txt"
        (self.tmp / "speak.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.log_file}"\ncat >> "{self.log_file}"\n',
            encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _stop(self, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), "stop"],
                              input=json.dumps({"last_assistant_message": "<!-- speak: Yes. -->"}),
                              text=True, capture_output=True, timeout=30,
                              env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin",
                                   "VOICEMILL_DIR": str(self.tmp), **(env or {})})

    def _playback(self) -> str:
        return "".join(p.read_text(encoding="utf-8") for p in self.tmp.rglob("playback.log"))

    def test_failed_handover_stands_in_the_log(self):
        # Claude Code does not show the stderr of a hook in the background
        quiet = {"XDG_RUNTIME_DIR": str(self.tmp / "run")}
        self._stop(quiet)
        self.assertIn('"handover_ms"', self._playback())
        self.assertNotIn("without sound", self._playback())
        (self.tmp / "speak.sh").write_text('echo "Service not reachable" >&2; exit 1\n',
                                           encoding="utf-8")
        for file in self.tmp.rglob("playback.log"):
            file.unlink()
        self.assertEqual(self._stop(quiet).returncode, 0)
        self.assertIn("Reply without sound, speak.sh: Service not reachable",
                      self._playback())
        self.assertNotIn("Chain:", self._playback())  # would look like a handover

    def test_time_limit_without_the_command_line_in_the_log(self):
        import claude_speak as c
        reported: list[str] = []
        timeout = subprocess.TimeoutExpired(["speak.sh", "--announce", "Secret project"], 30)
        with mock.patch.object(c.subprocess, "run", side_effect=timeout):
            self.assertEqual(c.invoke(["-"], "Text", reported.append), 1)
        self.assertEqual(reported, [f"speak.sh not finished after {c.TIMEOUT} s"])

    def test_file_sets_defaults_and_the_environment_comes_first(self):
        self.file.write_text("# voice of this device\nSPEAK_VOICE=lecturer\n"
                             "SPEAK_LOUDER = 12  # next to music\n", encoding="utf-8")
        run = self._stop()
        self.assertEqual(run.returncode, 0)
        self.assertEqual(without_id(self.log_file.read_text(encoding="utf-8")),
                         "-v lecturer -t 1.0 --louder 12 -\nYes.")
        self._stop({"SPEAK_VOICE": "narrator"})
        self.assertTrue(self.log_file.read_text(encoding="utf-8").startswith("-v narrator "))

    def test_values_as_in_the_shell(self):
        import claude_speak
        self.file.write_text(
            "SPEAK_DEVICES='here notebook'\n"
            'SPEAK_REMOTE_REPO="~/repos/voicemill"\n'
            "SPEAK_PLAYER=sh -c 'cat > /dev/null'\n"
            "SPEAK_INTERRUPT=\n", encoding="utf-8")
        values, messages = claude_speak.config_read(self.file)
        self.assertEqual(messages, [])
        self.assertEqual(values["SPEAK_DEVICES"], "here notebook")
        self.assertEqual(values["SPEAK_REMOTE_REPO"], "~/repos/voicemill")
        self.assertEqual(values["SPEAK_INTERRUPT"], "")
        import shlex
        self.assertEqual(shlex.split(values["SPEAK_PLAYER"]), ["sh", "-c", "cat > /dev/null"])

    def test_bad_lines_do_not_count_and_break_nothing(self):
        import claude_speak
        self.file.write_text("SPEAK_OFF=1\nSPEAK_VOIC=lecturer\nno assignment\n"
                             "SPEAK_VOICE='open\nSPEAK_TEMPO=1.3\n", encoding="utf-8")
        values, messages = claude_speak.config_read(self.file)
        self.assertEqual(values, {"SPEAK_TEMPO": "1.3"})
        self.assertEqual(len(messages), 4, messages)
        self.assertIn("SPEAK_OFF belongs in the environment", messages[0])
        run = self._stop()
        self.assertEqual(run.returncode, 0)
        # SPEAK_OFF from the file does not mute, the rest counts
        self.assertEqual(without_id(self.log_file.read_text(encoding="utf-8")),
                         "-v colleague -t 1.3 --louder 8 -\nYes.")
        self.assertIn("Settings: Line 1", run.stderr)

    def test_without_file_as_before(self):
        self.file.unlink(missing_ok=True)
        run = self._stop()
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertEqual(without_id(self.log_file.read_text(encoding="utf-8")),
                         "-v colleague -t 1.0 --louder 8 -\nYes.")

    def test_unreadable_file(self):
        import claude_speak
        self.file.write_bytes(b"\xff\xfe")
        values, messages = claude_speak.config_read(self.file)
        self.assertEqual(values, {})
        self.assertIn("not readable", messages[0])
        self.file.unlink()
        self.file.mkdir()
        values, messages = claude_speak.config_read(self.file)
        self.assertEqual(values, {})
        self.assertIn("is not a file", messages[0])

    def test_comment_only_at_word_start(self):
        import claude_speak
        # With BOM, as an editor under Windows writes the file
        self.file.write_text("\ufeffSPEAK_REMOTE=mac#2 # comment\n"
                             "SPEAK_PLAYER='a # b' c\\ #d\n"
                             "SPEAK_VOICE=#only a comment\n", encoding="utf-8")
        values, messages = claude_speak.config_read(self.file)
        self.assertEqual(messages, [])
        self.assertEqual(values, {"SPEAK_REMOTE": "mac#2",
                                  "SPEAK_PLAYER": "'a # b' 'c #d'",
                                  "SPEAK_VOICE": ""})

    def test_null_character_does_not_end_in_a_traceback(self):
        self.file.write_bytes(b"SPEAK_VOICE=a\x00b\nSPEAK_TEMPO=1.3\n")
        run = self._stop()
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("null character", run.stderr)
        self.assertEqual(without_id(self.log_file.read_text(encoding="utf-8")),
                         "-v colleague -t 1.3 --louder 8 -\nYes.")

    def test_stop_word_takes_the_stop_hook_prefix_before_the_file(self):
        import claude_speak
        self.file.write_text("SPEAK_DEVICES='from-file'\n", encoding="utf-8")
        (self.tmp / ".claude").mkdir()
        settings = self.tmp / ".claude" / "settings.json"
        script = "python3 x/integrations/claude-code/claude_speak.py"
        settings.write_text(json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command",
                                 "command": f"SPEAK_DEVICES='notebook mac' {script} stop"}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command",
                                             "command": f"{script} prompt"}]}]}}),
            encoding="utf-8")
        environment = {"HOME": str(self.tmp), "PATH": "/usr/bin:/bin"}
        with mock.patch.dict(os.environ, environment, clear=True), \
                mock.patch.object(claude_speak, "FROM_FILE", set()):
            claude_speak.config_apply()
            self.assertEqual(os.environ["SPEAK_DEVICES"], "from-file")
            self.assertEqual(claude_speak.stop_devices(), ["notebook", "mac"])
            # Without a prefix the file counts, likewise without a readable settings.json
            settings.write_text("{}", encoding="utf-8")
            self.assertEqual(claude_speak.stop_devices(), ["from-file"])
            settings.unlink()
            self.assertEqual(claude_speak.stop_devices(), ["from-file"])
        # The environment of the prompt hook itself comes before both
        with mock.patch.dict(os.environ, {**environment, "SPEAK_DEVICES": "here"}, clear=True), \
                mock.patch.object(claude_speak, "FROM_FILE", set()):
            claude_speak.config_apply()
            self.assertEqual(claude_speak.stop_devices(), ["here"])


class KeyboardShortcuts(unittest.TestCase):
    """key-stop and replay on the device that plays; HOME in the test directory, where
    player.lock and last.pcm lie."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="key"))
        self.dir = self.tmp / ".cache" / "voicemill"
        self.dir.mkdir(parents=True)
        self.log_file = self.tmp / "call.txt"
        (self.tmp / "speak.sh").write_text(f'printf "%s\\n" "$*" >> "{self.log_file}"\n',
                                           encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def _run(self, command: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), command], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=30,
                              env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin",
                                   "VOICEMILL_DIR": str(self.tmp), **(env or {})})

    def test_replay_plays_the_last_answer_under_the_lock(self):
        (self.dir / "last.pcm").write_bytes(b"PCM-last")
        played = self.tmp / "played.pcm"
        run = self._run("replay", {"SPEAK_PLAYER": f"sh -c 'cat > {played}'"})
        self.assertEqual(run.returncode, 0, run.stderr)
        deadline = time.monotonic() + 10
        while (played.read_bytes() if played.exists() else b"") != b"PCM-last":
            if time.monotonic() > deadline:
                self.fail("replay played nothing")
            time.sleep(0.05)
        # The holder has taken the lock: its PID is in the file
        deadline = time.monotonic() + 5
        while not (self.dir / "player.lock").read_text().strip() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertRegex((self.dir / "player.lock").read_text(), r"^\d+ \d+$")

    def test_replay_without_answer(self):
        run = self._run("replay", {"SPEAK_PLAYER": "cat"})
        self.assertEqual(run.returncode, 1)
        self.assertIn("No answer played", run.stderr)

    def test_stop_hits_the_holder_and_the_service_here(self):
        import claude_speak
        holder = subprocess.Popen([sys.executable, "-c", claude_speak.LOCK_PY,
                                   str(self.dir / "player.lock"), "sleep", "30"],
                                  stdin=subprocess.PIPE)
        try:
            holder.stdin.write(b"PCM")
            holder.stdin.flush()
            deadline = time.monotonic() + 5
            while (not (self.dir / "player.lock").exists()
                   or not (self.dir / "player.lock").read_text().strip()):
                if time.monotonic() > deadline:
                    self.fail("the holder did not take the lock")
                time.sleep(0.05)
            # Without .venv no service runs here: no call of speak.sh
            self.assertEqual(self._run("key-stop").returncode, 0)
            self.assertEqual(holder.wait(timeout=5), 143)
            self.assertFalse(self.log_file.exists())
        finally:
            holder.kill()
            holder.wait()
            holder.stdin.close()
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        self.assertEqual(self._run("key-stop").returncode, 0)
        self.assertEqual(self.log_file.read_text(encoding="utf-8"),
                         "--stop --source keyboard-shortcut --else-current\n")

    def test_if_the_service_played_the_next_holder_stays(self):
        # The service held the lock and freed it with the stop; whoever takes it after that
        # only waited and stays. If the service reports nothing, the stop hits the holder
        import claude_speak
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
        for reply, rc in (("current", None), ("none", 143)):
            with self.subTest(reply=reply):
                (self.tmp / "speak.sh").write_text(f"echo {reply}\n", encoding="utf-8")
                (self.dir / "player.lock").write_text("", encoding="utf-8")
                holder = subprocess.Popen([sys.executable, "-c", claude_speak.LOCK_PY,
                                           str(self.dir / "player.lock"), "sleep", "30"],
                                          stdin=subprocess.PIPE)
                try:
                    holder.stdin.write(b"PCM")
                    holder.stdin.flush()
                    deadline = time.monotonic() + 5
                    while not (self.dir / "player.lock").read_text().strip():
                        if time.monotonic() > deadline:
                            self.fail("the holder did not take the lock")
                        time.sleep(0.05)
                    self.assertEqual(self._run("key-stop").returncode, 0)
                    if rc is None:
                        time.sleep(0.3)
                        self.assertIsNone(holder.poll())
                    else:
                        self.assertEqual(holder.wait(timeout=5), rc)
                finally:
                    holder.kill()
                    holder.wait()
                    holder.stdin.close()

    def test_key_mute_toggles_and_replay_stays_silent(self):
        run = self._run("key-mute")
        self.assertEqual((run.returncode, run.stdout.strip()),
                         (0, "Conversation mode: muted here. /speak unmute lifts it."))
        self.assertRegex((self.dir / "mute").read_text(encoding="utf-8"), r"^\d+\n$")
        (self.dir / "last.pcm").write_bytes(b"PCM-last")
        run = self._run("replay", {"SPEAK_PLAYER": "cat"})
        self.assertEqual(run.returncode, 1)
        self.assertIn("is muted", run.stderr)
        run = self._run("key-mute")
        self.assertEqual(run.stdout.strip(), "Conversation mode: unmuted again here.")
        self.assertFalse((self.dir / "mute").exists())


class History(unittest.TestCase):
    """History of the speech markers: the Stop and Notification hooks write, history lists and
    deletes, replay N and --id render anew. HOME in the test dir, a fake speak.sh records
    arguments and stdin."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="history"))
        self.log_file = self.tmp / "call.txt"
        (self.tmp / "speak.sh").write_text(
            f'printf "%s\\n" "$*" > "{self.log_file}"\ncat >> "{self.log_file}"\n',
            encoding="utf-8")
        self.dir = self.tmp / ".cache" / "voicemill" / "history"

    def tearDown(self):
        for path in (self.dir, self.dir.parent):
            if path.exists():
                path.chmod(0o700)
        shutil.rmtree(self.tmp)

    def _env(self) -> dict:
        return {"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.tmp / "run")}

    def _run(self, *arguments: str, payload: dict | None = None) -> subprocess.CompletedProcess:
        self.log_file.unlink(missing_ok=True)
        return subprocess.run([sys.executable, str(SCRIPT), *arguments],
                              input=json.dumps(payload or {}), text=True, capture_output=True,
                              env=self._env(), timeout=30)

    def _call(self) -> str:
        return self.log_file.read_text(encoding="utf-8") if self.log_file.exists() else ""

    def _entries(self) -> list[dict]:
        if not self.dir.exists():
            return []
        return [json.loads(p.read_text(encoding="utf-8"))
                for p in sorted(self.dir.glob("*.json"))]

    def _create(self, entry_id: str, moment: float, text: str, **fields) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{entry_id}.json").write_text(json.dumps(
            {"time": moment, "project": "notes", "voice": "colleague", "source": "abc",
             "text": text, "silent": "", **fields}), encoding="utf-8")

    def _list(self, *arguments: str) -> dict:
        run = self._run("history", "--json", *arguments)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_stop_with_marker_creates_an_entry(self):
        run = self._run("stop", payload={"session_id": "abc", "cwd": "/x/projects/notes",
                                         "last_assistant_message": "Text <!-- speak: Hello. -->"})
        self.assertEqual(run.returncode, 0)
        self.assertTrue(self._call().endswith("\nHello."))
        [entry] = self._entries()
        self.assertEqual({k: entry[k] for k in ("project", "voice", "source", "text", "silent")},
                         {"project": "notes", "voice": "colleague", "source": "abc",
                          "text": "Hello.", "silent": ""})
        self.assertAlmostEqual(entry["time"], time.time(), delta=60)
        self.assertEqual(self.dir.stat().st_mode & 0o777, 0o700)
        [file] = self.dir.iterdir()
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertRegex(file.name, r"^\d+-\d+\.json$")

    def test_marker_with_credentials_does_not_go_into_the_history(self):
        # The fallback sentence sounds; neither the marker nor the whole answer may be stored
        secret = "ghp_abcdefghijklmnopqrstuvwxyz0123"
        self._run("start", payload={"session_id": "abc", "source": "startup"})
        self._run("stop", payload={
            "session_id": "abc", "cwd": "/x/projects/notes",
            "last_assistant_message": f"The token is {secret}.\n<!-- speak: Take {secret}. -->"})
        self.assertTrue(self._call().endswith("Done, the answer is in the text."))
        self.assertEqual(self._entries(), [])

    def test_fixed_sentences_do_not_go_into_the_history(self):
        # Conversation mode on, answer without a marker: the fallback sounds and goes into the
        # history with the whole answer, so that just this one can be read out in full
        self._run("start", payload={"session_id": "abc", "source": "startup"})
        self._run("stop", payload={"session_id": "abc", "last_assistant_message": "Text."})
        self.assertTrue(self._call().endswith("Done, the answer is in the text."))
        self.assertEqual([(e["text"], e["reply"]) for e in self._entries()],
                         [("Done, the answer is in the text.", "Text.")])
        shutil.rmtree(self.dir)
        # A notice without a marker before it as well
        transcript = self.tmp / "session.jsonl"
        transcript.write_text(json.dumps(START) + "\n", encoding="utf-8")
        notice = {"session_id": "abc", "notification_type": "permission_prompt",
                  "message": "Claude needs your permission", "transcript_path": str(transcript)}
        self._run("notification", payload=notice)
        self.assertTrue(self._call().endswith("Claude is waiting for your approval."))
        self.assertEqual(self._entries(), [])
        # With a marker before it only the marker goes in, not the fixed sentence
        question = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "Done. <!-- speak: May I post? -->"},
            {"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}}
        transcript.write_text(json.dumps(START) + "\n" + json.dumps(question) + "\n",
                              encoding="utf-8")
        self._run("notification", payload=notice)
        self.assertTrue(self._call().endswith("May I post? Claude is waiting for your approval."))
        self.assertEqual([e["text"] for e in self._entries()], ["May I post?"])
        self.assertNotIn("reply", self._entries()[0])
        # The Stop hook afterwards does not speak the marker again and does not note it twice;
        # it adds the whole answer to the entry of the question
        self._run("stop", payload={"session_id": "abc", "last_assistant_message":
                                   "Done. <!-- speak: May I post? -->"})
        [entry] = self._entries()
        self.assertEqual(entry["reply"], "Done. <!-- speak: May I post? -->")

    def test_mute_notes_the_silent_answer(self):
        (self.tmp / ".cache" / "voicemill").mkdir(parents=True)
        (self.tmp / ".cache" / "voicemill" / "mute").touch()
        self._run("stop", payload={"session_id": "abc",
                                   "last_assistant_message": "<!-- speak: Silent. -->"})
        self.assertEqual(self._call(), "")
        self.assertEqual([(e["text"], e["silent"]) for e in self._entries()],
                         [("Silent.", "muted")])
        run = self._run("history")
        self.assertIn("(not played) Silent.", run.stdout)

    def test_history_without_directory_is_empty(self):
        self.assertEqual(self._list(), {"ok": True, "more": 0, "entries": []})
        self.assertIn("empty", self._run("history").stdout)

    @unittest.skipIf(getattr(os, "geteuid", lambda: 1)() == 0, "root reads every directory")
    def test_unreadable_history_is_an_error(self):
        self._create("1-1", 1.0, "One.")
        self.dir.chmod(0)
        run = self._run("history", "--json")
        self.assertEqual(run.returncode, 1)
        self.assertFalse(json.loads(run.stdout)["ok"])
        self.assertEqual(self._run("replay", "1").returncode, 1)

    def test_list_newest_first_with_count_and_short_preview(self):
        now = time.time()
        long = "This is a rather long sentence, " * 6
        self._create("1000-1", now - 3 * 24 * 3600, "Old.")
        self._create("3000-1", now, long)
        self._create("2000-1", now - 60, "Middle.", silent="no-device")
        (self.dir / "4000-1.json").write_text("broken", encoding="utf-8")
        (self.dir / "foreign.json").write_text("{}", encoding="utf-8")
        listing = self._list()
        self.assertEqual([e["id"] for e in listing["entries"]], ["3000-1", "2000-1", "1000-1"])
        new, middle, old = listing["entries"]
        self.assertRegex(new["when"], r"^\d\d:\d\d$")
        self.assertRegex(old["when"], r"^\d\d/\d\d \d\d:\d\d$")
        self.assertEqual(new["text"], long)
        self.assertTrue(new["preview"].endswith(" …"), new["preview"])
        self.assertLessEqual(len(new["preview"]), 62)
        self.assertTrue(long.startswith(new["preview"][:-2]))
        self.assertEqual((middle["preview"], middle["silent"], middle["project"]),
                         ("Middle.", "no-device", "notes"))
        part = self._list("--count", "1")
        self.assertEqual(([e["id"] for e in part["entries"]], part["more"]),
                         (["3000-1"], 2))

    def test_wrong_call_ends_with_2(self):
        self.assertEqual(self._run("history", "--count", "-1").returncode, 2)
        self.assertEqual(self._run("history", "--does-not-exist").returncode, 2)
        self.assertEqual(self._run("replay", "2", "--id", "1-1").returncode, 2)

    def test_delete(self):
        self._create("1-1", 1.0, "One.")
        self._create("2-1", 2.0, "Two.")
        run = self._run("history", "--delete", "--json")
        self.assertEqual((run.returncode, json.loads(run.stdout)),
                         (0, {"ok": True, "deleted": 2}))
        self.assertFalse(self.dir.exists())
        run = self._run("history", "--delete")
        self.assertIn("0 entries deleted", run.stdout)

    def test_old_entries_are_cleared_by_the_next_write(self):
        self._create("1-1", 1.0, "Old.")
        old = time.time() - 8 * 24 * 3600
        os.utime(self.dir / "1-1.json", (old, old))
        self._run("stop", payload={"session_id": "abc",
                                   "last_assistant_message": "<!-- speak: New. -->"})
        self.assertEqual([e["text"] for e in self._entries()], ["New."])

    def test_maximum(self):
        import claude_speak
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}), \
                mock.patch.object(claude_speak, "HISTORY_MAX", 3):
            ids = [claude_speak.history_note({}, f"Text {i}.", "colleague")
                   for i in range(5)]
            self.assertEqual([e["id"] for e in claude_speak.history_read()],
                             ids[:1:-1])

    def test_replay_renders_an_entry_anew(self):
        self._create("1000-1", 1.0, "Older.", voice="lecturer")
        self._create("2000-1", 2.0, "Newer.")
        run = self._run("replay", "--id", "1000-1")
        self.assertEqual(run.returncode, 0, run.stderr)
        # Voice from the entry, source history, no announcement
        self.assertEqual(self._call(), "-v lecturer -t 1.0 --louder 8 --source history -\nOlder.")
        self.assertEqual(self._run("replay", "1").returncode, 0)
        self.assertTrue(self._call().endswith("\nNewer."))
        self.assertEqual(self._run("replay", "2").returncode, 0)
        self.assertTrue(self._call().endswith("\nOlder."))
        # Rendering anew writes no new entry
        self.assertEqual(len(self._entries()), 2)

    def test_replay_without_matching_entry(self):
        self._create("1000-1", 1.0, "One.")
        for arguments in (["--id", "9-9"], ["--id", "../1000-1"], ["3"]):
            run = self._run("replay", *arguments)
            self.assertEqual(run.returncode, 1, arguments)
            self.assertEqual(self._call(), "", arguments)
        self.assertEqual(self._run("replay", "0").returncode, 2)

    def test_replay_on_a_muted_device(self):
        self._create("1000-1", 1.0, "One.")
        (self.dir.parent / "mute").touch()
        run = self._run("replay", "1")
        self.assertEqual((run.returncode, self._call()), (1, ""))
        self.assertIn("muted", run.stderr)

    def test_hook_tells_the_service_that_it_notes_itself(self):
        # speech_service.py would otherwise write a second entry when Claude Code runs in an
        # ssh session (note_foreign_job)
        (self.tmp / "speak.sh").write_text(
            f'printf "%s\\n" "$SPEAK_HISTORY_NOTED" > "{self.log_file}"\n', encoding="utf-8")
        self._run("stop", payload={"session_id": "abc",
                                   "last_assistant_message": "<!-- speak: Hello. -->"})
        self.assertEqual(self._call(), "1\n")

    def test_replay_reads_the_settings_file(self):
        self._create("1000-1", 1.0, "One.")
        config = self.tmp / ".config" / "voicemill" / "speak.conf"
        config.parent.mkdir(parents=True)
        config.write_text("SPEAK_TEMPO=1.3\n", encoding="utf-8")
        self.assertEqual(self._run("replay", "1").returncode, 0)
        self.assertTrue(self._call().startswith("-v colleague -t 1.3 "), self._call())

    # --- Whole answer (replay --full, /speak full) -----------------------------------------

    def test_stop_notes_the_whole_answer(self):
        reply = "| a | b |\n|---|---|\n| x | y |\n\n<!-- speak: Hello. -->"
        self._run("stop", payload={"session_id": "abc", "last_assistant_message": reply})
        [entry] = self._entries()
        self.assertEqual((entry["text"], entry["reply"]), ("Hello.", reply))
        [shown] = self._list()["entries"]
        self.assertTrue(shown["full"])
        self.assertNotIn("reply", shown)  # the app gets only the mark
        run = self._run("history")
        self.assertRegex(run.stdout, r"^\s+1\+ ")
        self.assertIn("replay --full N", run.stdout)

    def test_without_whole_answer_no_mark(self):
        self._create("1000-1", 1.0, "One.")
        self.assertFalse(self._list()["entries"][0]["full"])
        self.assertNotIn("--full", self._run("history").stdout)

    def test_long_answer_stored_shortened(self):
        reply = "x" * 40000 + "\n<!-- speak: Hello. -->"
        self._run("stop", payload={"session_id": "abc", "last_assistant_message": reply})
        self.assertEqual(len(self._entries()[0]["reply"]), 32000)

    def test_replay_full_reads_the_prepared_answer(self):
        self._create("1000-1", 1.0, "Old.", voice="lecturer",
                     reply="Old answer with `code`.\n<!-- speak: Old. -->")
        self._create("2000-1", 2.0, "New.", reply="## Title\n- Point\n<!-- speak: New. -->")
        run = self._run("replay", "--full")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(self._call(),
                         "-v colleague -t 1.0 --louder 8 --source history -\nTitle.\n\nPoint.")
        self.assertEqual(self._run("replay", "--full", "2").returncode, 0)
        self.assertEqual(self._call(), "-v lecturer -t 1.0 --louder 8 --source history -\n"
                         "Old answer with code.")
        self.assertEqual(self._run("replay", "--full", "--id", "2000-1").returncode, 0)
        self.assertTrue(self._call().endswith("\nTitle.\n\nPoint."))
        self.assertEqual(len(self._entries()), 2)

    def test_replay_full_without_answer_does_not_skip(self):
        # The newest entry counts, also without a whole answer; an older one does not sound
        # silently
        self._create("1000-1", 1.0, "Old.", reply="Old answer.")
        self._create("2000-1", 2.0, "New.")
        run = self._run("replay", "--full")
        self.assertEqual((run.returncode, self._call()), (1, ""))
        self.assertIn("only the short version", run.stderr)
        self._create("3000-1", 3.0, "Code.", reply="```\nx\n```\n<!-- speak: Code. -->")
        self._create("4000-1", 4.0, "Empty.", reply="<!-- speak: Empty. -->")
        run = self._run("replay", "--full")
        self.assertEqual((run.returncode, self._call()), (1, ""))
        self.assertIn("nothing to read out", run.stderr)
        # A code block alone is something to read out: the sentence that it is in the text
        self.assertEqual(self._run("replay", "--full", "2").returncode, 0)

    def test_replay_full_with_empty_history_and_muted(self):
        run = self._run("replay", "--full")
        self.assertEqual(run.returncode, 1)
        self.assertIn("The history is empty", run.stderr)
        self._create("1000-1", 1.0, "One.", reply="One in full.")
        (self.dir.parent / "mute").touch()
        run = self._run("replay", "--full")
        self.assertEqual((run.returncode, self._call()), (1, ""))
        self.assertIn("muted", run.stderr)

    def test_turn_of_speak_full_notes_no_answer(self):
        # Otherwise replay --full would afterwards only read "I am reading … out"
        self._run("start", payload={"session_id": "abc", "source": "startup"})
        self.assertEqual(self._run("prompt", payload={"session_id": "abc",
                                                      "prompt": "/speak full"}).stdout, "")
        self._run("stop", payload={"session_id": "abc", "last_assistant_message":
                                   "I am reading out.\n<!-- speak: The long version. -->"})
        self.assertEqual([("reply" in e, e["text"]) for e in self._entries()],
                         [(False, "The long version.")])
        # The next turn notes again
        self._run("prompt", payload={"session_id": "abc", "prompt": "Go on"})
        self._run("stop", payload={"session_id": "abc",
                                   "last_assistant_message": "New.\n<!-- speak: New. -->"})
        self.assertTrue(self._entries()[-1].get("reply"))
        # Another input after /speak full lifts the note, also without a stop in between
        self._run("prompt", payload={"session_id": "abc", "prompt": "/speak full"})
        self._run("prompt", payload={"session_id": "abc", "prompt": "Never mind"})
        self._run("stop", payload={"session_id": "abc",
                                   "last_assistant_message": "Two.\n<!-- speak: Two. -->"})
        self.assertTrue(self._entries()[-1].get("reply"))

    def test_history_complete_only_matching_entry(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import claude_speak as c
        with mock.patch.dict(os.environ, {"HOME": str(self.tmp)}):
            now = time.time()
            self._create("1000-1", now - 10, "Question?")
            self._create("2000-1", now - 5, "Question?", source="others")
            self._create("3000-1", now - 2 * 24 * 3600, "Old?")
            c.history_complete("abc", "Question?", "Whole answer.")
            c.history_complete("abc", "Old?", "Too late.")
            c.history_complete("abc", "Does not exist", "Nothing.")
        entries = {e["text"] + e["source"]: e.get("reply") for e in self._entries()}
        self.assertEqual(entries, {"Question?abc": "Whole answer.", "Question?others": None,
                                   "Old?abc": None})


class Pause(unittest.TestCase):
    """key-pause and what is different in the pause of the service. HOME in the test directory, a
    fake speak.sh; the state file of the service is written by the test."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="pause"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.log_file = self.tmp / "call.txt"
        self.state = self.tmp / "service.state"
        self._service('echo "Paused."')
        (self.tmp / "bin").mkdir()
        # This device is in use right now, in the CI too
        self._program("ioreg", "echo '\"HIDIdleTime\" = 1000000000'")
        self.env = {"VOICEMILL_DIR": str(self.tmp), "PATH": f"{self.tmp / 'bin'}:/usr/bin:/bin",
                    "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "SPEECH_SERVICE_SOCKET": str(self.tmp / "service.sock")}

    def _service(self, body: str) -> None:
        (self.tmp / "speak.sh").write_text(
            f'printf "%s\\n" "$*" >> "{self.log_file}"\n{body}\n', encoding="utf-8")

    def _program(self, name: str, body: str) -> None:
        file = self.tmp / "bin" / name
        file.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        file.chmod(0o755)

    def _python(self) -> None:
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("", encoding="utf-8")

    def _paused(self, field: str = "pause", pid: int | None = None) -> None:
        self.state.write_text(json.dumps({"pid": pid or os.getpid(), field: {}}),
                              encoding="utf-8")

    def _run(self, *arguments: str, payload: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *arguments],
                              input=json.dumps(payload or {}), text=True, capture_output=True,
                              env=self.env, timeout=30)

    def test_key_pause_passes_on_sentence_and_refusal(self):
        # Without .venv no service runs here, say on a device that only plays
        run = self._run("key-pause")
        self.assertEqual((run.returncode, run.stdout, self.log_file.exists()), (1, "", False))
        self.assertIn("only on a device", run.stderr)
        self._python()
        run = self._run("key-pause")
        self.assertEqual((run.returncode, run.stdout), (0, "Paused.\n"))
        self.assertEqual(self.log_file.read_text(encoding="utf-8"), "--pause-toggle\n")
        self._service('echo "12:00:00 Before" >&2; echo "12:00:01 Nothing there" >&2; exit 1')
        run = self._run("key-pause")
        self.assertEqual((run.returncode, run.stdout, run.stderr), (1, "", "Nothing there\n"))

    def test_answer_carries_its_id(self):
        for devices in (None, "here"):
            with self.subTest(devices=devices):
                self.log_file.unlink(missing_ok=True)
                shutil.rmtree(self.tmp / ".cache", ignore_errors=True)
                if devices:
                    self.env["SPEAK_DEVICES"] = devices
                self._run("stop", payload={"session_id": "a", "last_assistant_message":
                                           "<!-- speak: Hello. -->"})
                deadline = time.monotonic() + 15
                while not self.log_file.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                [entry] = (self.tmp / ".cache" / "voicemill" / "history").glob("*.json")
                self.assertIn(f"--history-id {entry.stem} ",
                              self.log_file.read_text(encoding="utf-8"))

    def test_replay_and_missed_wait_for_the_end(self):
        dir = self.tmp / ".cache" / "voicemill"
        (dir / "history").mkdir(parents=True)
        (dir / "last.pcm").write_bytes(b"PCM")
        (dir / "history" / "1-1.json").write_text(json.dumps(
            {"time": time.time(), "project": "a", "voice": "colleague", "source": "a",
             "text": "One.", "silent": ""}), encoding="utf-8")
        self.env["SPEAK_PLAYER"] = "cat"
        for field in ("pause", "microphone_busy"):
            self._paused(field)
            for command in (("replay",), ("replay", "1"), ("missed",)):
                with self.subTest(field=field, command=command):
                    run = self._run(*command)
                    self.assertEqual(run.returncode, 1)
                    self.assertIn("paused", run.stderr)
        self.assertFalse(self.log_file.exists())
        # A crashed service leaves the file behind, its PID no longer exists
        ended = subprocess.Popen([sys.executable, "-c", ""])
        ended.wait()
        self._paused(pid=ended.pid)
        self.assertEqual(self._run("replay", "1").returncode, 0)

    def test_pause_does_not_count_towards_the_limit(self):
        import claude_speak as c
        self._python()
        self._service('cat >/dev/null; sleep 1.2; echo \'{"aborted": false, "audio_s": 2}\'')
        job = {"args": [], "text": "Long.", "source": c.MISSED_SOURCE}
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "LIMIT_BASE", 0.3), \
                mock.patch.object(c, "LIMIT_PER_CHAR", 0), \
                mock.patch.object(c, "WAIT_TICK", 0.1):
            self._paused()
            self.assertEqual(c._here_await(job), "played")
            self.state.unlink()
            self.assertEqual(c._here_await(job), "aborted")
        self.assertIn("--stop --source missed", self.log_file.read_text(encoding="utf-8"))

    def test_expired_delivery_counts_as_missed(self):
        self._delivery("cat", "cat >/dev/null\nexit 79", "pause")

    def test_player_without_headphones_counts_as_missed(self):
        self._program("silent", "cat >/dev/null\nexit 78")
        self._delivery("silent", "cat >/dev/null\nprintf PCM", "headphones")

    def test_service_without_headphones_is_no_abort(self):
        import claude_speak as c
        job = {"args": [], "text": "Hello.", "source": "missed"}
        for silent, expected in (("headphones", "silent"), ("", "aborted")):
            (self.tmp / "speak.sh").write_text(
                "cat >/dev/null\n"
                f'echo \'{{"aborted": true, "silent": "{silent}"}}\'\n', encoding="utf-8")
            with mock.patch.dict(os.environ, self.env):
                self.assertEqual(c._here_await(job), expected)

    def _delivery(self, player: str, ssh: str, expected: str) -> None:
        """An answer that another computer delivers and player plays here; afterwards expected
        stands in the history as the reason."""
        self.env.update(SPEAK_DEVICES="here", SPEAK_REMOTE="computer", SPEAK_PLAYER=player)
        self._program("ssh", ssh)
        self._run("stop", payload={"session_id": "a", "last_assistant_message":
                                   "<!-- speak: Hello. -->"})
        [entry] = (self.tmp / ".cache" / "voicemill" / "history").glob("*.json")
        deadline = time.monotonic() + 15
        silent = ""
        while not silent and time.monotonic() < deadline:
            time.sleep(0.05)
            silent = json.loads(entry.read_text(encoding="utf-8"))["silent"]
        self.assertEqual(silent, expected)
        listing = json.loads(self._run("missed", "--json").stdout)
        self.assertEqual([e["silent"] for e in listing["entries"]], [expected])


class Missed(unittest.TestCase):
    """missed: missed answers. HOME in the test directory; a fake speak.sh records every call and
    with --wait reports the result from the file result."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="missed"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.cache = self.tmp / ".cache" / "voicemill"
        self.cache.mkdir(parents=True)
        self.log_file = self.tmp / "call.txt"
        self.result = self.tmp / "result"
        self.result.write_text('{"aborted": false, "audio_s": 2.5}\n', encoding="utf-8")
        self.wait = self.tmp / "wait"  # as long as it lies there, the service "plays"
        (self.tmp / "speak.sh").write_text(
            f'text=$(cat)\nprintf "%s|%s\\n" "$*" "$text" >> "{self.log_file}"\n'
            f'case "$*" in *--wait*) while [ -e "{self.wait}" ]; do sleep 0.05; done\n'
            f'cat "{self.result}";; esac\nexit $(cat "{self.tmp}/rc" 2>/dev/null || echo 0)\n',
            encoding="utf-8")
        self.env = {"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run")}

    def _run(self, *arguments: str, payload: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *arguments],
                              input=json.dumps(payload or {}), text=True, capture_output=True,
                              env=self.env, timeout=30)

    def _missed(self, session: str, text: str, ago: float = 60, silent: str = "muted",
                noted: bool = True, **fields) -> str:
        """Entry in the history with the note the stop hook writes; returns the ID."""
        import claude_speak as c
        moment = time.time() - ago
        entry_id = f"{int(moment * 1e9)}-1"
        with mock.patch.dict(os.environ, self.env):
            dir = c.history_dir()
            dir.mkdir(parents=True, exist_ok=True)
            (dir / f"{entry_id}.json").write_text(json.dumps(
                {"time": moment, "project": session, "voice": "colleague", "source": session,
                 "text": text, "silent": silent, **fields}), encoding="utf-8")
            if noted:
                c.spoken_record(session, text, c.SPOKEN_STOP)
        return entry_id

    def _silent(self, entry_id: str) -> str:
        return json.loads((self.cache / "history" / f"{entry_id}.json").read_text(
            encoding="utf-8"))["silent"]

    def _list(self) -> tuple[list[str], int]:
        run = self._run("missed", "--json")
        self.assertEqual(run.returncode, 0, run.stderr)
        data = json.loads(run.stdout)
        return [e["preview"] for e in data["entries"]], data["skipped"]

    def _spoken(self) -> list[str]:
        if not self.log_file.exists():
            return []
        return [z.split("|", 1)[1] for z in self.log_file.read_text(encoding="utf-8").splitlines()
                if "--wait" in z]

    def _until(self, condition, message: str) -> None:
        deadline = time.monotonic() + 15
        while not condition():
            if time.monotonic() > deadline:
                log = self.cache / "playback.log"
                self.fail(f"{message}; {log.read_text() if log.exists() else 'no log'}")
            time.sleep(0.05)

    def _to_the_end(self) -> None:
        self._until(lambda: not json.loads(self._run("missed", "--json").stdout)["running"],
                    "playing missed answers did not end")

    def test_list_takes_per_session_only_the_missed_last_answer(self):
        self._missed("old", "Too old.", ago=12 * 3600 + 60)
        self._missed("close", "Just in time.", ago=12 * 3600 - 60)
        self._missed("two", "Earlier.", ago=500)
        self._missed("two", "Last.", ago=400, silent="no-device")
        self._missed("heard", "Missed.", ago=300)
        self._missed("heard", "Played afterwards.", ago=200, silent="")
        self._missed("answered", "Answered already.", noted=False)
        # The same wording twice: the played second answer counts, not the silent first one
        self._missed("same", "Done.", ago=80)
        self._missed("same", "Done.", ago=70, silent="")
        # An interim sentence after the answer does not hide it
        self._missed("interim", "Answer.", ago=100)
        self._missed("interim", "I am taking a look.", ago=90, noted=False, interim=True,
                     silent="")
        self.assertEqual(self._list(), (["Just in time.", "Last.", "Answer."], 0))

    def test_silent_projects_stay_out_and_count(self):
        self._missed("a", "Project was muted.", silent="project")
        self._missed("b", "Not in the solo.", silent="solo")
        self._missed("c", "Project is muted now.")
        self._missed("d", "Audible.")
        (self.cache / "muted-projects").write_text(f"{int(time.time()) + 600}\tc\n",
                                                   encoding="utf-8")
        self.assertEqual(self._list(), (["Audible."], 3))
        (self.cache / "muted-projects").unlink()
        (self.cache / "solo-projects").write_text(f"{int(time.time()) + 600}\tc\n",
                                                  encoding="utf-8")
        self.assertEqual(self._list(), (["Project is muted now."], 3))

    @unittest.skipIf(getattr(os, "geteuid", lambda: 1)() == 0, "root reads every directory")
    def test_empty_is_not_unreadable(self):
        run = self._run("missed")
        self.assertEqual((run.returncode, run.stdout), (0, "Nothing missed.\n"))
        self._missed("a", "One.")
        dir = self.cache / "history"
        dir.chmod(0)
        self.addCleanup(dir.chmod, 0o700)
        run = self._run("missed", "--json")
        self.assertEqual((run.returncode, json.loads(run.stdout)["ok"]), (1, False))
        run = self._run("missed")
        self.assertEqual(run.returncode, 1)
        self.assertIn("not readable", run.stderr)
        self.assertEqual(self._run("missed", "--does-not-exist").returncode, 2)

    def test_plays_in_order_and_empties_the_note(self):
        second = self._missed("dta-agent", "Second.", ago=60)
        first = self._missed("notes", "First.", ago=120)
        run = self._run("missed")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("2 missed answers", run.stdout)
        self._until(lambda: self._silent(second) == "", "the second answer does not count as heard")
        self._to_the_end()
        self.assertEqual(self._spoken(), ["Two missed answers. From project Notes. First.",
                                          "From project Dta agent. Second."])
        self.assertIn("--source missed", self.log_file.read_text(encoding="utf-8"))
        self.assertEqual(self._silent(first), "")
        self.assertEqual(self._list(), ([], 0))

    def test_without_sound_or_aborted_it_stays_missed(self):
        entry_id = self._missed("a", "One.", ago=120)
        self._missed("b", "Two.")
        for result in ('{"aborted": true, "audio_s": 1.0}',
                       '{"aborted": false, "audio_s": 0.0}', "", '{"aborted": true}'):
            with self.subTest(result=result):
                self.log_file.unlink(missing_ok=True)
                self.result.write_text(result, encoding="utf-8")
                self._run("missed")
                self._until(self._spoken, "nothing played")
                self._to_the_end()
                self.assertEqual(len(self._spoken()), 1)  # the run ends entirely
                self.assertEqual(self._silent(entry_id), "muted")

    def test_stop_ends_the_whole_run(self):
        # Each of the three ways while the first answer sounds; the fake service reports nothing
        # afterwards, as after a stop that hit another answer
        for way in (("key-stop",), ("prompt", "shh"), ("prompt", "/speak mute")):
            with self.subTest(way=way):
                self.log_file.unlink(missing_ok=True)
                (self.cache / "mute").unlink(missing_ok=True)
                entry_id = self._missed("a", "One.", ago=120)
                self._missed("b", "Two.")
                self.wait.touch()
                self._run("missed")
                self._until(self._spoken, "nothing played")
                self._run(way[0], payload={"session_id": "x", "prompt": way[-1]})
                self._to_the_end()
                self.wait.unlink()
                self.assertEqual(len(self._spoken()), 1)
                self.assertEqual(self._silent(entry_id), "muted")
                self.assertIn("--stop --source missed",
                              self.log_file.read_text(encoding="utf-8"))

    def test_stop_between_two_entries(self):
        import claude_speak as c
        self._missed("a", "One.", ago=120)
        self._missed("b", "Two.")
        played = []

        def play(entry, preamble, begin):
            played.append(entry["text"])
            c.missed_end()  # the stop comes when nothing sounds any more
            return "played"

        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_missed_play", play):
            (self.cache / c.MISSED_LOCK).touch()
            self.assertEqual(c._missed_run(time.time_ns()), 0)
        self.assertEqual(played, ["One."])

    def test_if_the_note_fails_nothing_repeats(self):
        import claude_speak as c
        self._missed("a", "One.")
        played = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "history_silent"), \
                mock.patch.object(c, "_missed_play",
                                  lambda e, v, b: played.append(e["text"]) or "played"):
            c._missed_run(time.time_ns())
        self.assertEqual(played, ["One."])

    def test_muted_project_at_the_computer_does_not_hold_up_the_run(self):
        # In remote mode only the computer that computes knows the list; it reports exit 76
        import claude_speak as c
        self._missed("a", "One.", ago=120)
        self._missed("b", "Two.")
        outcomes = {"One.": "project", "Two.": "played"}
        played = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_missed_play",
                                  lambda e, v, b: played.append(v) or outcomes[e["text"]]):
            c._missed_run(time.time_ns())
        self.assertEqual(played, ["Two missed answers. From project A.",
                                  "One missed answer. From project B."])

    def test_longer_than_the_deadline_of_a_hook(self):
        # invoke gives up after TIMEOUT; playing missed answers waits up to the upper limit
        import claude_speak as c
        job = {"args": [], "text": "Long.", "source": c.MISSED_SOURCE}
        self.wait.touch()
        free = threading.Timer(1.0, self.wait.unlink)
        free.start()
        self.addCleanup(free.join)
        with mock.patch.dict(os.environ, self.env), mock.patch.object(c, "TIMEOUT", 0.2), \
                mock.patch.object(c, "WAIT_TICK", 0.1):
            self.assertEqual(c._here_await(job), "played")
        self.assertGreater(c.LIMIT_BASE, c.TIMEOUT)

    def test_input_starts_and_keeps_the_own_missed_one(self):
        entry_id = self._missed("own", "Missed here.")
        run = self._run("prompt", payload={"session_id": "own", "prompt": "shh"})
        self.assertEqual(self._list()[0], ["Missed here."])
        run = self._run("prompt", payload={"session_id": "own", "prompt": "/speak missed"})
        reply = json.loads(run.stdout)
        self.assertEqual(reply["decision"], "block")
        self.assertIn("1 missed answer", reply["reason"])
        self._until(lambda: self._silent(entry_id) == "", "not played")
        self._to_the_end()
        # The mode of the session stays as it was, and a real input clears up
        self.assertFalse((self.tmp / "run" / "voicemill" / "mode").exists())
        self._missed("own", "One more.")
        self._run("prompt", payload={"session_id": "own", "prompt": "Keep going"})
        self.assertEqual(self._list()[0], [])

    def test_muted_or_already_running_starts_nothing(self):
        self._missed("a", "One.")
        (self.cache / "mute").touch()
        run = self._run("missed")
        self.assertEqual(run.returncode, 1)
        self.assertIn("muted", run.stderr)
        (self.cache / "mute").unlink()
        self.wait.touch()
        self._run("missed")
        self._until(self._spoken, "nothing played")
        run = self._run("missed")
        self.assertEqual(run.returncode, 1)
        self.assertIn("playing already", run.stderr)
        self.wait.unlink()
        self._to_the_end()
        self.assertEqual(len(self._spoken()), 1)

    def test_over_a_player_on_another_device(self):
        # No device in use: the entry stays missed, with its old reason
        entry_id = self._missed("a", "One.")
        self.env["SPEAK_DEVICES"] = "does-not-exist.invalid"
        self.env["PATH"] = str(self.tmp / "bin") + ":/usr/bin:/bin"
        (self.tmp / "bin").mkdir()
        ssh = self.tmp / "bin" / "ssh"
        ssh.write_text("#!/bin/sh\nexit 255\n", encoding="utf-8")
        ssh.chmod(0o755)
        self._run("missed")
        self._until(lambda: "silent" in self._log(), "the run did not end with silent")
        self._to_the_end()
        self.assertEqual((self._silent(entry_id), self._spoken()), ("muted", []))
        # In use and played: ssh accepts the query and reads the sound
        ssh.write_text("#!/bin/sh\ncase \"$*\" in *ioreg*) echo 1;; *) cat >/dev/null;; esac\n",
                       encoding="utf-8")
        self._run("missed")
        self._until(lambda: self._silent(entry_id) == "", "not noted as heard")
        self._to_the_end()

    def _log(self) -> str:
        paths = list(self.tmp.rglob("playback.log"))
        return paths[0].read_text(encoding="utf-8") if paths else ""

    # --- from a point in the history (--since, --since-id) ---

    def _since(self, *arguments: str) -> list[str]:
        """missed with these arguments until the run ends; returns what was spoken."""
        self.log_file.unlink(missing_ok=True)
        run = self._run("missed", *arguments)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.start = run.stdout
        self._until(lambda: "Playing from a point done" in self._log(), "the run did not end")
        for path in self.tmp.rglob("playback.log"):
            path.write_text("", encoding="utf-8")
        self._to_the_end()
        return self._spoken()

    def test_since_plays_everything_from_the_point_also_what_was_heard(self):
        self._missed("notes", "Before.", ago=500, silent="")
        first = self._missed("notes", "One.", ago=400, silent="")
        self._missed("notes", "Two.", ago=300, silent="")
        self._missed("dta-agent", "Three.", ago=200, silent="muted")
        self._missed("notes", "Four.", ago=100, silent="")
        # The project only at the first one and on a change
        expected = ["Four answers from the history. From project Notes. One.", "Two.",
                    "From project Dta agent. Three.", "From project Notes. Four."]
        self.assertEqual(self._since("--since", "4"), expected)
        self.assertTrue(self.start.startswith("4 answers from "), self.start)
        self.assertIn("(project Notes)", self.start)
        self.assertIn("--source missed", self.log_file.read_text(encoding="utf-8"))
        self.assertEqual(self._since("--since-id", first), expected)
        self.assertEqual(self._since("--since", "1"),
                         ["One answer from the history. From project Notes. Four."])
        self.assertTrue(self.start.startswith("1 answer from "), self.start)

    def test_since_leaves_out_interim_sentences_and_announcements(self):
        import claude_speak as c
        announcements = ["Claude is waiting for your approval.",
                         "Claude would like to have the plan approved.",
                         "Claude has a question for you. First: Yes. Second: No.",
                         "Claude asks: Go on? First: Yes. Second: No.",
                         "Claude asks about Way back. First: Yes. Second: No.",
                         "Claude is waiting for your approval for a command: Start the tests.",
                         "The weekly limit is reached. It continues at five AM.",
                         c.ABORT_OTHER, c.ABORT_SENTENCES["server_error"]]
        answers = [c.FALLBACK, "All green. Claude asks: Go on? First: Yes.",
                   "Claude is waiting for your approval, says the test.", "Claude asks back."]
        self.assertEqual([t for t in announcements + answers if c.announcement_only(t)],
                         announcements)
        self._missed("a", "Let me look.", ago=900, silent="", interim=True)
        for i, text in enumerate(announcements + answers):
            self._missed("a", text, ago=800 - i, silent="")
        # The chosen entry is an interim sentence: it begins at the next younger one
        spoken = self._since("--since", str(1 + len(announcements + answers)))
        self.assertEqual(spoken, [
            f"Four answers from the history. From project A. {answers[0]}", *answers[1:]])

    def test_since_recognizes_what_the_hook_really_announces(self):
        # Against the functions that build the announcements, so that a new wording shows here
        import claude_speak as c
        options = [{"label": "Yes"}, {"label": "No"}]
        for question in ({"question": "Go on?", "header": "Way", "options": options},
                         {"question": "Long " * 40, "header": "Way", "options": options},
                         {"question": "Long " * 40, "header": "", "options": options}, {}):
            sentence = c.question_sentence({"tool_name": "AskUserQuestion",
                                            "tool_input": {"questions": [question]}})
            self.assertTrue(sentence and c.announcement_only(sentence), sentence)
        for tool in ("Bash", "Write", "mcp__x__y", "Unknown"):
            for reason in ("", "Start the tests"):
                payload = {"tool_name": tool, "tool_input": {"description": reason}}
                sentence = c.approval_sentence(payload)
                self.assertTrue(sentence and c.announcement_only(sentence), sentence)
        limit = "You've hit your {} limit · resets 11:40pm (Europe/Berlin)"
        for kind in ("5-hour", "weekly"):
            sentence = c.abort_sentence({"error": "rate_limit",
                                         "last_assistant_message": limit.format(kind)})
            self.assertIn("continues", sentence)
            self.assertTrue(c.announcement_only(sentence), sentence)

    def test_since_leaves_out_silent_projects_and_names_the_number(self):
        self._missed("muted", "Muted now.", ago=500, silent="")
        self._missed("back-then", "Was muted.", ago=400, silent="project")
        self._missed("solo", "Not in the solo.", ago=300, silent="solo")
        self._missed("a", "Audible.", ago=200, silent="")
        (self.cache / "muted-projects").write_text(f"{int(time.time()) + 600}\tmuted\n",
                                                   encoding="utf-8")
        self.assertEqual(self._since("--since", "4"),
                         ["One answer from the history. From project A. Audible."])
        self.assertIn("3 more from silent projects stay out", self.start)
        # Solo now: everything else stays out
        (self.cache / "muted-projects").unlink()
        (self.cache / "solo-projects").write_text(f"{int(time.time()) + 600}\tmuted\n",
                                                  encoding="utf-8")
        self.assertEqual(self._since("--since", "4"),
                         ["One answer from the history. From project Muted. Muted now."])

    def test_since_without_anything_to_play_is_exit_1(self):
        self.assertEqual(self._run("missed", "--since", "1").returncode, 1)  # empty history
        self._missed("a", "Was muted.", ago=300, silent="project")
        self._missed("a", "Claude is waiting for your approval.", ago=200, silent="")
        run = self._run("missed", "--since", "2")
        self.assertEqual((run.returncode, run.stdout), (1, ""))
        self.assertIn("nothing to play. 1 from silent projects stays out", run.stderr)
        run = self._run("missed", "--since", "1")
        self.assertEqual(run.returncode, 1)
        self.assertNotIn("silent projects", run.stderr)
        self.assertEqual(self._spoken(), [])

    def test_since_wrong_call_and_unknown_entry(self):
        entry_id = self._missed("a", "One.")
        for wrong in (("--since", "0"), ("--since", "-1"), ("--since", "x"), ("--since",),
                      ("--since", "1", "--json"), ("--since-id", entry_id, "--json"),
                      ("--since", "1", "--since-id", entry_id)):
            with self.subTest(wrong=wrong):
                self.assertEqual(self._run("missed", *wrong).returncode, 2)
        # In the app exit 2 would mean "installation too old"
        for unknown in (("--since", "2"), ("--since-id", "1-1"), ("--since-id", "../x"),
                        ("--since-id", "")):
            with self.subTest(unknown=unknown):
                run = self._run("missed", *unknown)
                self.assertEqual(run.returncode, 1)
                self.assertIn("does not exist in the history", run.stderr)
        self.assertEqual(self._spoken(), [])

    def _since_in_process(self, play, start: str, until: str) -> list[tuple[str, str]]:
        """_missed_run in the test process; play(entry) returns the outcome."""
        import claude_speak as c
        played = []

        def replacement(entry, preamble, begin):
            played.append((preamble, entry["text"]))
            return play(entry)

        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(c, "_missed_play", replacement):
            positions = {e["id"]: c.history_position(e) for e in c.history_read()}
            (self.cache / c.MISSED_LOCK).touch()
            self.assertEqual(c._missed_run(time.time_ns(), positions[start], positions[until]), 0)
        return played

    def test_since_ends_at_the_newest_entry_of_the_start(self):
        # What comes in meanwhile speaks by itself; deleted limits do not disturb
        first = self._missed("a", "One.", ago=300, silent="")
        self._missed("a", "Two.", ago=200, silent="")
        last = self._missed("a", "Three.", ago=100, silent="")
        dir = self.cache / "history"

        def play(entry):
            if entry["text"] == "One.":
                self._missed("a", "New.", ago=0, silent="")
                (dir / f"{first}.json").unlink()
                (dir / f"{last}.json").unlink()
            return "played"

        self.assertEqual([t for _, t in self._since_in_process(play, first, last)],
                         ["One.", "Two."])

    def test_since_stop_between_two_entries(self):
        import claude_speak as c
        first = self._missed("a", "One.", ago=200, silent="")
        last = self._missed("a", "Two.", ago=100, silent="")

        def play(entry):
            c.missed_end()
            return "played"

        self.assertEqual([t for _, t in self._since_in_process(play, first, last)], ["One."])

    def test_since_project_after_one_left_out(self):
        # If the computer that computes drops the answer in between, the project before it still
        # applies
        first = self._missed("a", "One.", ago=300, silent="")
        self._missed("b", "Muted.", ago=200, silent="")
        last = self._missed("a", "Three.", ago=100, silent="")
        played = self._since_in_process(
            lambda e: "project" if e["text"] == "Muted." else "played", first, last)
        self.assertEqual(played, [("Three answers from the history. From project A.", "One."),
                                  ("From project B.", "Muted."), ("", "Three.")])

    def test_since_rewrites_only_entries_with_a_note(self):
        # The clearing up counts from the modification time
        heard = self._missed("a", "One.", ago=300, silent="")
        missed = self._missed("a", "Two.", ago=200, silent="no-device")
        paths = [self.cache / "history" / f"{k}.json" for k in (heard, missed)]
        for path in paths:
            os.utime(path, (1_000_000_000, 1_000_000_000))
        self._since_in_process(lambda e: "played", heard, missed)
        self.assertEqual(paths[0].stat().st_mtime, 1_000_000_000)
        self.assertGreater(paths[1].stat().st_mtime, 1_000_000_000)
        self.assertEqual(self._silent(missed), "")


class MuteSwitch(unittest.TestCase):
    """/speak mute and unmute via a fake ssh that runs the command with HOME under
    device.<target>; "asleep" is not reachable. The Mac that computes has its fake speak.sh
    under remote/."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mute"))
        self.bin = self.tmp / "bin"
        self.log_file = self.tmp / "calls.txt"
        files = {
            "bin/ssh": '#!/bin/sh\ntarget=""; last=""\n'
                       'for a; do target="$last"; last="$a"; done\n'
                       'printf "ssh %s\\n" "$target" >> "$LOG_FILE"\n'
                       '[ "$target" = asleep ] && exit 255\n'
                       'mkdir -p "$ROOT/device.$target"\n'
                       'HOME="$ROOT/device.$target" exec /bin/sh -c "$last"\n',
            "repo/speak.sh": 'printf "here %s\\n" "$*" >> "$LOG_FILE"\n',
            "repo/.venv/bin/python": "",
            "remote/speak.sh": '#!/bin/sh\nprintf "remote %s\\n" "$*" >> "$LOG_FILE"\n',
        }
        for name, content in files.items():
            file = self.tmp / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
            file.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "VOICEMILL_DIR": str(self.tmp / "repo"),
                    "SPEAK_REMOTE": "mac", "SPEAK_REMOTE_REPO": str(self.tmp / "remote"),
                    "SPEAK_DEVICES": "here office asleep",
                    "LOG_FILE": str(self.log_file), "ROOT": str(self.tmp)}

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _prompt(self, text: str) -> str:
        run = subprocess.run([sys.executable, str(SCRIPT), "prompt"], text=True,
                             input=json.dumps({"prompt": text, "session_id": "abc"}),
                             capture_output=True, env=self.env, timeout=30)
        self.assertEqual(run.returncode, 0, run.stderr)
        reply = json.loads(run.stdout)
        self.assertEqual(reply["decision"], "block")
        return reply["reason"]

    def _mute(self, place: str = "") -> Path:
        base = self.tmp / f"device.{place}" if place else self.tmp
        return base / ".cache" / "voicemill" / "mute"

    def test_mute_and_unmute_on_all_devices(self):
        self.assertEqual(self._prompt("/speak mute"),
                         "Conversation mode: muted here and on office, mac. /speak unmute lifts "
                         "it. Not reached: asleep; it keeps playing there.")
        for place in ("", "office", "mac"):
            self.assertTrue(self._mute(place).exists(), place)
        calls = self.log_file.read_text(encoding="utf-8")
        # The service here and the one on the Mac empty their queue completely
        self.assertIn("here --stop\n", calls)
        self.assertIn("remote --stop\n", calls)
        self.assertIn("Mute switch on",
                      (self.tmp / "run" / "voicemill" / "playback.log").read_text())
        self.log_file.unlink()
        self.assertEqual(self._prompt("/speak unmute"),
                         "Conversation mode: unmuted again here and on office, mac. Not reached: "
                         "asleep; it stays muted there until /speak unmute reaches it.")
        for place in ("", "office", "mac"):
            self.assertFalse(self._mute(place).exists(), place)
        self.assertNotIn("--stop", self.log_file.read_text(encoding="utf-8"))
        # The mute switch does not touch the mode of the session
        self.assertFalse((self.tmp / "run" / "voicemill" / "mode").exists())

    def test_each_device_only_once(self):
        # The Mac often also stands in the device choice
        self.env["SPEAK_DEVICES"] = "office mac"
        self.assertEqual(self._prompt("/speak mute"),
                         "Conversation mode: muted here and on office, mac. /speak unmute lifts it.")
        self.assertEqual(self.log_file.read_text(encoding="utf-8").count("ssh mac\n"), 1)

    def _lines(self, place: str = "") -> list[str]:
        return self._mute(place).read_text(encoding="utf-8").splitlines()

    def _key_run(self, *duration: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), "key-mute", *duration], text=True,
                              capture_output=True, env=self.env, timeout=30)

    def _key(self, *duration: str) -> str:
        run = self._key_run(*duration)
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout.strip()

    def test_key_ends_selected_text_first_when_muted(self):
        # Selected text sounds despite mute. Whoever presses then means it and not the answers
        self.env["SPEAK_DEVICES"] = "office"
        self._prompt("/speak mute")
        core = self.tmp / "repo" / "speak.sh"
        call = core.read_text(encoding="utf-8")
        for reply, stays in (("ended", True), ("none", False)):
            with self.subTest(reply=reply):
                core.write_text(f"{call}echo {reply}\n", encoding="utf-8")
                self.log_file.unlink()
                sentence = self._key()
                self.assertEqual((self._mute().exists(), self._mute("office").exists()),
                                 (stays, stays))
                self.assertEqual("stays muted" in sentence, stays)
                self.assertIn("here --stop --selected\n",
                              self.log_file.read_text(encoding="utf-8"))
        # Unmuted it sounds like everything else: mute switches and stops, as before
        self.log_file.unlink()
        self._key()
        self.assertTrue(self._mute().exists())
        self.assertNotIn("--selected", self.log_file.read_text(encoding="utf-8"))

    def test_key_with_duration_always_mutes(self):
        # The menu "Mute for" of the app: muted with a deadline on all devices, even if it is
        # muted already; SPEAK_MUTE_DURATION does not count then
        self.env["SPEAK_DEVICES"] = "office"
        self._prompt("/speak mute")
        self.assertEqual(len(self._lines()), 1)
        previous = int(time.time())
        # The app reads an empty stdout as a core without a duration; a new core always says
        # something
        self.assertRegex(self._key("30m"), r"^Conversation mode: muted here and on office, mac "
                                           r"until (tomorrow )?\d\d:\d\d\. ")
        for place in ("", "office", "mac"):
            with self.subTest(place=place):
                self.assertLessEqual(abs(int(self._lines(place)[1]) - previous - 1800), 5)
        conf = self.tmp / ".config" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPEAK_MUTE_DURATION=2h\n", encoding="utf-8")
        # Muted already: no toggling, the new deadline applies, a shorter one too
        self._key("15m")
        self.assertLessEqual(abs(int(self._lines()[1]) - time.time() - 900), 5)
        # Several words as with /speak mute
        self.assertIn(" until ", self._key("until", "17:30"))
        self.assertLess(0, int(self._lines()[1]) - time.time(), 24 * 3600 + 5)

    def test_key_with_duration_not_understood_switches_nothing(self):
        for duration, sentence in (("soon", '"soon" is not a duration'),
                                   ("", "duration missing"), ("-h", '"-h" is not a duration')):
            with self.subTest(duration=duration):
                run = self._key_run(duration)
                self.assertEqual((run.returncode, run.stdout), (2, ""))
                # The app shows the last line of stderr, therefore without a timestamp before it
                self.assertTrue(run.stderr.splitlines()[-1].startswith("key-mute: "),
                                run.stderr)
                self.assertIn(sentence, run.stderr)
        self.assertFalse(self._mute().exists())
        self.assertFalse(self.log_file.exists())

    def _command(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *arguments], text=True,
                              capture_output=True, env=self.env, timeout=30)

    def _only_in_the_file(self) -> None:
        """Devices only in the settings file, the way the app calls the command."""
        conf = self.tmp / ".config" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("".join(f"{name}={self.env.pop(name)}\n" for name in (
            "SPEAK_DEVICES", "SPEAK_REMOTE", "SPEAK_REMOTE_REPO")), encoding="utf-8")

    def test_key_unmute_knows_the_devices_of_the_settings_file(self):
        self.env["SPEAK_DEVICES"] = "office"
        self._only_in_the_file()
        for previous in ("muted", "unmuted"):
            with self.subTest(previous=previous):
                for place in ("", "office", "mac") if previous == "muted" else ():
                    self._mute(place).parent.mkdir(parents=True, exist_ok=True)
                    self._mute(place).write_text("1700000000\n", encoding="utf-8")
                run = self._command("key-unmute")
                self.assertEqual((run.returncode, run.stdout), (
                    0, "Conversation mode: unmuted again here and on office, mac.\n"), run.stderr)
                for place in ("", "office", "mac"):
                    self.assertFalse(self._mute(place).exists(), place)

    def test_key_unmute_takes_no_argument(self):
        self._key("30m")
        run = self._command("key-unmute", "30m")
        self.assertEqual((run.returncode, run.stdout), (2, ""))
        self.assertTrue(self._mute().exists())

    def test_key_fails_when_this_device_does_not_follow(self):
        # A directory in the place of the file: neither to be replaced nor deleted, not even for
        # root as in Docker. The command switches the other devices anyway
        self.env["SPEAK_DEVICES"] = "office"
        self._mute().mkdir(parents=True)
        for command, there in ((("key-mute", "30m"), True), (("key-unmute",), False),
                               (("key-mute",), False)):
            with self.subTest(command=command):
                run = self._command(*command)
                self.assertEqual((run.returncode, run.stdout), (1, ""), run.stderr)
                # The app shows the last line
                self.assertIn("Not reached: here", run.stderr.splitlines()[-1])
                self.assertEqual(self._mute("office").exists(), there)

    def test_key_does_not_take_the_next_press_for_a_failure(self):
        # The call waits up to eight seconds for other devices; if a second one switches back in
        # that time, the first one still did what it should
        ssh = self.bin / "ssh"
        ssh.write_text('#!/bin/sh\nrm -f "$ROOT/.cache/voicemill/mute"\nexit 0\n',
                       encoding="utf-8")
        for command in (("key-mute", "30m"), ("key-mute",)):
            with self.subTest(command=command):
                run = self._command(*command)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertFalse(self._mute().exists())

    def test_key_knows_the_computer_from_settings_json(self):
        # /speak mute in a session reaches it; without reading the file it would stay muted
        self.env["SPEAK_DEVICES"] = "office"
        settings = self.tmp / ".claude" / "settings.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"env": {
            "SPEAK_REMOTE": self.env.pop("SPEAK_REMOTE")}}), encoding="utf-8")
        for command, muted in ((("key-mute", "30m"), True), (("key-unmute",), False)):
            with self.subTest(command=command):
                self.assertIn("on office, mac", self._command(*command).stdout)
                self.assertEqual(self._mute("mac").exists(), muted)

    def test_key_succeeds_even_when_another_device_sleeps(self):
        for command in (("key-mute", "30m"), ("key-unmute",)):
            with self.subTest(command=command):
                run = self._command(*command)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn("Not reached: asleep", run.stdout)

    def test_deadline_on_all_devices(self):
        previous = int(time.time())
        self.assertRegex(self._prompt("/speak mute 30m"),
                         r"^Conversation mode: muted here and on office, mac until (tomorrow )?"
                         r"\d\d:\d\d\. /speak unmute lifts it earlier\. Not reached: asleep; it "
                         r"keeps playing there\.$")
        for place in ("", "office", "mac"):
            with self.subTest(place=place):
                start, deadline = (int(z) for z in self._lines(place))
                self.assertLessEqual(previous, start)
                self.assertEqual(deadline, int(self._lines()[1]))
                self.assertLessEqual(abs(deadline - previous - 1800), 5)
                # Written under an intermediate name and renamed; nothing stays behind
                self.assertEqual(sorted(p.name for p in self._mute(place).parent.iterdir()
                                        if "mute" in p.name), ["mute"])
        # A second mute applies, also without a deadline
        self._prompt("/speak mute")
        self.assertEqual(len(self._lines()), 1)
        self.assertEqual(len(self._lines("office")), 1)

    def test_duration_not_understood_mutes_anyway(self):
        self.env["SPEAK_DEVICES"] = "office"
        self.assertEqual(self._prompt("/speak mute please"),
                         "Conversation mode: muted here and on office, mac. /speak unmute lifts "
                         "it. I did not understand the duration \"please\", muted without a "
                         "deadline.")
        self.assertEqual(len(self._lines()), 1)
        # After unmute no further word counts
        self.assertTrue(self._prompt("/speak unmute 30m").startswith(
            "Conversation mode: unmuted again here"))
        self.assertFalse(self._mute().exists())

    def test_default_duration_only_from_the_settings_file(self):
        self.env["SPEAK_DEVICES"] = "office"
        # In the environment it does not apply: the app calls key-mute without it
        self.env["SPEAK_MUTE_DURATION"] = "2h"
        self._prompt("/speak mute")
        self.assertEqual(len(self._lines()), 1)
        del self.env["SPEAK_MUTE_DURATION"]
        conf = self.tmp / ".config" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPEAK_MUTE_DURATION=2h\n", encoding="utf-8")
        for payload in ("/speak mute", "/speak mute please"):
            with self.subTest(payload=payload):
                sentence = self._prompt(payload)
                self.assertIn(" until ", sentence)
                self.assertLessEqual(abs(int(self._lines()[1]) - time.time() - 7200), 5)
        self.assertTrue(sentence.endswith("not understand the duration \"please\", the default "
                                          "deadline applies."), sentence)
        # An explicit duration goes first
        self._prompt("/speak mute 10 min")
        self.assertLessEqual(abs(int(self._lines()[1]) - time.time() - 600), 5)
        # key-mute: mute is on, so unmuted; then muted again with the default deadline
        self.assertTrue(self._key().startswith("Conversation mode: unmuted again here"))
        self.assertRegex(self._key(), r"^Conversation mode: muted here and on office, mac until ")
        self.assertEqual(len(self._lines("office")), 2)
        # A value that is not a duration does not apply and stands in the log
        conf.write_text("SPEAK_MUTE_DURATION=soon\n", encoding="utf-8")
        self._prompt("/speak mute")
        self.assertEqual(len(self._lines()), 1)
        self.assertIn("SPEAK_MUTE_DURATION='soon' is not a duration",
                      (self.tmp / "run" / "voicemill" / "playback.log").read_text())

    def test_expired_deadline_counts_as_unmuted(self):
        self.env["SPEAK_DEVICES"] = "office"
        self._mute().parent.mkdir(parents=True)
        self._mute().write_text("1700000000\n1700000100\n", encoding="utf-8")
        # key-mute sees an unmuted device and mutes, without a deadline
        self.assertEqual(self._key(), "Conversation mode: muted here and on office, mac. "
                                      "/speak unmute lifts it.")
        self.assertEqual(len(self._lines()), 1)


class Duration(unittest.TestCase):
    """/speak mute DURATION: mute_duration and _until_text against a fixed time, in a time zone
    with daylight saving time like Europe/Berlin, as a POSIX rule (needs no tzdata)."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        old = os.environ.get("TZ")
        os.environ["TZ"] = "CET-1CEST,M3.5.0,M10.5.0/3"
        time.tzset()

        def restore():
            if old is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = old
            time.tzset()
        self.addCleanup(restore)
        self.now = time.mktime((2026, 12, 2, 14, 10, 0, 0, 0, -1))

    def _until(self, text: str, now: float | None = None) -> str | None:
        now = self.now if now is None else now
        deadline, rest = self.c.mute_duration(text, now)
        if deadline is None:
            self.assertEqual(rest, " ".join(text.split()))
            return None
        self.assertEqual(rest, "")
        return self.c._until_text(deadline, now)

    def test_durations(self):
        for text, expected in (
                ("30m", "until 14:40"), ("30 min", "until 14:40"), ("30 Minutes", "until 14:40"),
                ("1 minute", "until 14:11"), ("30", "until 14:40"), ("2h", "until 16:10"),
                ("2 h", "until 16:10"), ("2 hr", "until 16:10"), ("1 Hour", "until 15:10"),
                ("2 hours", "until 16:10"), ("An hour", "until 15:10"),
                ("Half hour", "until 14:40"), ("half an hour", "until 14:40"),
                ("1h30", "until 15:40"), ("1 hour 30", "until 15:40"), ("1,5h", "until 15:40"),
                ("1.5h", "until 15:40"), ("for 30 Minutes.", "until 14:40"),
                ("10h", "until tomorrow 00:10"), ("24h", "until tomorrow 14:10")):
            with self.subTest(text=text):
                self.assertEqual(self._until(text), expected)

    def test_times_of_day(self):
        for text, expected in (
                ("until 17", "until 17:00"), ("until 17:30", "until 17:30"),
                ("until 17.30", "until 17:30"), ("until 17 o'clock", "until 17:00"),
                ("until 17h", "until 17:00"),
                # Reached, even exactly now: tomorrow
                ("until 14:10", "until tomorrow 14:10"), ("until 5", "until tomorrow 05:00"),
                ("until tomorrow 7", "until tomorrow 07:00"),
                ("until tomorrow 17:30", "until tomorrow 17:30")):
            with self.subTest(text=text):
                self.assertEqual(self._until(text), expected)

    def test_not_understood_too_short_or_too_long(self):
        for text in ("0", "30s", "48h", "25h", "until soon", "until 25", "until 17:60",
                     "please", "soon\nand more"):
            with self.subTest(text=text):
                self.assertIsNone(self._until(text))
        self.assertEqual(self.c.mute_duration("", self.now), (None, ""))
        long = "x" * 100
        self.assertEqual(self.c.mute_duration(long, self.now), (None, long[:40]))

    def test_tomorrow_over_the_clock_change(self):
        # Saturday 2026-10-24 17:30, in the night daylight saving time ends: until tomorrow 17
        # are 24.5 hours, the time of day is right anyway
        now = time.mktime((2026, 10, 24, 17, 30, 0, 0, 0, -1))
        deadline, _ = self.c.mute_duration("until 17", now)
        self.assertEqual(deadline - now, 24.5 * 3600)
        self.assertEqual(time.strftime("%d.%m. %H:%M", time.localtime(deadline)), "25.10. 17:00")
        self.assertEqual(self.c._until_text(deadline, now), "until tomorrow 17:00")

    def test_until_text_with_date(self):
        self.assertEqual(self.c._until_text(int(self.now) + 3 * 86400, self.now),
                         "until 12/05 14:10")

    def test_input(self):
        self.assertEqual(self.c.mute_from_input("/speak mute 30m", self.now),
                         ("mute", int(self.now) + 1800, ""))
        self.assertEqual(self.c.mute_from_input("$speak Mute. until soon", self.now),
                         ("mute", None, "until soon"))
        self.assertEqual(self.c.mute_from_input("/speak unmute 30m", self.now),
                         ("unmute", None, ""))
        self.assertEqual(self.c.mute_from_input("/speak mute", self.now),
                         ("mute", None, ""))
        self.assertEqual(self.c.mute_from_input("/speak off", self.now), (None, None, ""))

    def test_duration_for_the_setting(self):
        self.assertEqual([self.c.duration_seconds(w) for w in ("2h", "1h30", "30", "until 17", "")],
                         [7200, 5400, 1800, None, None])


class MuteRead(unittest.TestCase):
    """mute_read and muted_since against a file under a HOME of its own."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="muteread"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.mute = self.tmp / "mute"
        patch = mock.patch.object(claude_speak, "player_lock",
                                  return_value=self.tmp / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def test_without_file_unmuted(self):
        self.assertIsNone(self.c.mute_read())
        self.assertIsNone(self.c.muted_since())

    def test_without_deadline_or_broken_muted(self):
        for content, expected in (("", (0.0, None)), ("1700000000\n", (1700000000.0, None)),
                                  ("1700000000\nsoon\n", (1700000000.0, None)),
                                  ("1700000000\n+5\n", (1700000000.0, None)),
                                  ("x\n1900000000\n", (0.0, 1900000000))):
            with self.subTest(content=content):
                self.mute.write_text(content, encoding="utf-8")
                self.assertEqual(self.c.mute_read(), expected)
                self.assertEqual(self.c.muted_since(), expected[0])
                self.assertTrue(self.mute.exists())

    def test_expired_unmuted_and_cleared_away(self):
        self.mute.write_text("1700000000\n1700000100\n", encoding="utf-8")
        # mute_read changes nothing (check), muted_since clears away
        self.assertEqual(self.c.mute_read(), (1700000000.0, 1700000100))
        self.assertTrue(self.mute.exists())
        self.assertIsNone(self.c.muted_since())
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_new_mute_while_clearing_away_comes_back(self):
        # Between reading and renaming a /speak mute with a new deadline came: it stays
        new = f"1700000000\n{int(time.time()) + 600}\n"
        self.mute.write_text(new, encoding="utf-8")
        self.c._clear_expired(self.mute)
        self.assertEqual(self.mute.read_text(encoding="utf-8"), new)
        self.assertEqual([p.name for p in self.tmp.iterdir()], ["mute"])


class SessionStart(unittest.TestCase):
    """start: the SessionStart hook prints the rules from speak.md as context."""

    def test_rules_as_context_without_confirmation(self):
        with tempfile.TemporaryDirectory() as dir:
            run = subprocess.run([sys.executable, str(SCRIPT), "start"],
                                 input=json.dumps({"session_id": "abc", "source": "startup"}),
                                 text=True, capture_output=True, timeout=20,
                                 env={**os.environ, "XDG_RUNTIME_DIR": dir, "HOME": dir})
        self.assertEqual(run.returncode, 0)
        output = json.loads(run.stdout)["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "SessionStart")
        context = output["additionalContext"]
        self.assertIn("from the start", context)
        self.assertIn("<!-- speak:", context)
        # Guard for the two headings in speak.md by which rules() finds the section: if one
        # is missing, stdout stays empty and json.loads above fails
        self.assertIn("### Brief", context)
        self.assertIn("### What else applies", context)
        self.assertNotIn("With `full`", context)
        self.assertNotIn("Confirm", context)
        self.assertNotIn("## With `file`", context)

    def test_without_section_no_context_and_no_abort(self):
        import claude_speak
        with tempfile.TemporaryDirectory() as dir:
            file = Path(dir) / "speak.md"
            file.write_text("# Just a heading\n", encoding="utf-8")
            with mock.patch.object(claude_speak, "COMMAND", file):
                self.assertEqual(claude_speak.rules(), "")
                with mock.patch.object(sys, "argv", ["claude_speak.py", "start"]), \
                        mock.patch("sys.stdin", io.StringIO("{}")), \
                        mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                    self.assertEqual(claude_speak.main(), 0)
                self.assertEqual(out.getvalue(), "")

    def test_missing_file_no_abort(self):
        import claude_speak
        with mock.patch.object(claude_speak, "COMMAND", Path("/does/not/exist/speak.md")), \
                mock.patch.object(sys, "argv", ["claude_speak.py", "start"]), \
                mock.patch("sys.stdin", io.StringIO("{}")), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(claude_speak.main(), 0)
        self.assertEqual(out.getvalue(), "")


class DeviceChoice(unittest.TestCase):
    """SPEAK_DEVICES: a fake ssh reports per device the idle time from IDLE_<device>,
    after SLEEP_<device> seconds, and writes what a player there would get to sound.<device>;
    a fake ioreg reports the idle time of this device, a fake speak.sh computes
    here."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="devices"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log_file = self.tmp / "calls.txt"
        self.log = self.tmp / "run" / "voicemill" / "playback.log"
        files = {
            "bin/ssh": '#!/bin/sh\nprintf "ssh %s\\n" "$*" >> "$LOG_FILE"\n'
                       'second_last=""; last=""\n'
                       'for a; do second_last="$last"; last="$a"; done\n'
                       'case "$last" in\n'
                       '  *HIDIdleTime*) eval "delay=\\"\\${SLEEP_$second_last:-}\\""\n'
                       '    if [ -n "$delay" ]; then sleep "$delay"; fi\n'
                       '    eval "printf \'%s\' \\"\\${IDLE_$second_last:-}\\"";;\n'
                       '  *--deliver*) cat > /dev/null; printf PCM;;\n'
                       '  *ffplay*) cat > "$SOUND.$second_last";;\n'
                       'esac\n',
            "bin/ioreg": '#!/bin/sh\necho "    | |   \\"HIDIdleTime\\" = $IOREG_NS"\n',
            "repo/speak.sh": '#!/bin/sh\nprintf "speak.sh %s\\n" "$*" >> "$LOG_FILE"\n'
                             # Only for the tests of the chain: ID from the environment
                             'if [ -n "${CHAIN_FILE:-}" ]; then\n'
                             '  printf "%s\\n" "${SPEAK_CHAIN:-}" >> "$CHAIN_FILE"\n'
                             'fi\n'
                             'case "$*" in *--deliver*) cat > /dev/null; printf PCM;;\n'
                             '*) cat > /dev/null;; esac\n'
                             'exit "${SPEAK_RC:-0}"\n',
        }
        for name, content in files.items():
            file = self.tmp / name
            file.parent.mkdir(exist_ok=True)
            file.write_text(content, encoding="utf-8")
            file.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp),
                    "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                    "VOICEMILL_DIR": str(self.tmp / "repo"),
                    "LOG_FILE": str(self.log_file), "SOUND": str(self.tmp / "sound")}

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _stop(self, **env: str) -> None:
        run = subprocess.run([sys.executable, str(SCRIPT), "stop"], text=True,
                             input=json.dumps({"session_id": "abc", "last_assistant_message":
                                               "<!-- speak: Hello. -->"}),
                             capture_output=True, env={**self.env, **env}, timeout=20)
        self.assertEqual(run.returncode, 0)

    def _wait(self, condition) -> bool:
        import time
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if condition():
                time.sleep(0.1)  # the background process is still writing
                return True
            time.sleep(0.05)
        return False

    def _sound(self, device: str) -> Path:
        return self.tmp / f"sound.{device}"

    def test_plays_on_the_last_used_device(self):
        self._stop(SPEAK_REMOTE="mac", SPEAK_DEVICES="home office",
                   IDLE_home="11325", IDLE_office="0")
        self.assertTrue(self._wait(lambda: self._sound("office").exists()))
        self.assertEqual(self._sound("office").read_bytes(), b"PCM")
        self.assertFalse(self._sound("home").exists())

    def test_all_long_unused_stays_silent(self):
        self._stop(SPEAK_REMOTE="mac", SPEAK_DEVICES="home office",
                   IDLE_home="5000", IDLE_office="4000", SPEAK_IDLE="600")
        self.assertTrue(self._wait(lambda: self.log.exists() and
                                   "silent" in self.log.read_text(encoding="utf-8")))
        self.assertNotIn("--deliver", self.log_file.read_text(encoding="utf-8"))
        # The history has the answer anyway, with a note
        history = self.tmp / ".cache" / "voicemill" / "history"
        [entry] = [json.loads(p.read_text(encoding="utf-8")) for p in history.glob("*.json")]
        self.assertEqual((entry["text"], entry["silent"]), ("Hello.", "no-device"))

    def test_without_remote_computes_here_and_plays_there(self):
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="100000000000", IDLE_office="3")
        self.assertTrue(self._wait(lambda: self._sound("office").exists()))
        self.assertEqual(self._sound("office").read_bytes(), b"PCM")
        self.assertIn("speak.sh -v", self.log_file.read_text(encoding="utf-8"))

    # --- Measuring points of the chain in play ------------------------------------------------

    def _chains(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(z.split("claude_speak: Chain: ", 1)[1])
                for z in self.log.read_text(encoding="utf-8").splitlines()
                if "claude_speak: Chain: " in z]

    def _part(self, part: str) -> list[dict]:
        return [z for z in self._chains() if z["part"] == part]

    def test_chain_here_with_the_id_at_the_service(self):
        chain_file = self.tmp / "chain.txt"
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="2000000000", IDLE_office="300",
                   CHAIN_FILE=str(chain_file))
        self.assertTrue(self._wait(lambda: self._part("play")))
        [hook], [line] = self._part("hook"), self._part("play")
        self.assertEqual((line["chain"], line["path"], line["device"]),
                         (hook["chain"], "here", "here"))
        row = [line[f"{n}_ms"] for n in ("begin", "devices", "call", "accepted")]
        self.assertEqual(row, sorted(row))
        self.assertEqual(chain_file.read_text(encoding="utf-8").split()[0], hook["chain"])
        self.assertGreaterEqual(line["mono_ms"], hook["mono_ms"] + hook["before_popen_ms"])

    def test_chain_when_delivering(self):
        chain_file = self.tmp / "chain.txt"
        # office 30 s, not fresh: otherwise the order of the answers would decide on immediate
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="100000000000", IDLE_office="30",
                   CHAIN_FILE=str(chain_file))
        self.assertTrue(self._wait(lambda: self._part("done")))
        [hook], [line], [done] = (self._part("hook"), self._part("play"),
                                  self._part("done"))
        self.assertEqual((line["path"], line["device"], done["outcome"]),
                         ("deliver", "office", "done"))
        # None freshly used: waited for all
        self.assertEqual((line["choice"], done["choice"]), ("all", "all"))
        self.assertEqual({line["chain"], done["chain"]}, {hook["chain"]})
        self.assertLessEqual(line["lock_ms"], line["call_ms"])
        self.assertEqual(chain_file.read_text(encoding="utf-8").split()[0], hook["chain"])

    def test_chain_reports_an_error_of_the_call(self):
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="2000000000", IDLE_office="300",
                   SPEAK_RC="1")
        self.assertTrue(self._wait(lambda: self._part("play")))
        self.assertEqual([z["path"] for z in self._part("play")], ["error"])

    def test_chain_even_when_play_is_ended_while_waiting(self):
        import fcntl
        import signal
        dir = self.tmp / "run" / "voicemill"
        dir.mkdir(parents=True, exist_ok=True)
        with open(dir / "playback.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # another session is playing right now
            self._stop(SPEAK_DEVICES="here office", IOREG_NS="100000000000",
                       IDLE_office="3")
            self.assertTrue(self._wait(lambda: self.log.exists() and "Device choice"
                                       in self.log.read_text(encoding="utf-8")))
            [marker] = dir.glob("running-*")
            time.sleep(0.2)  # waits at the lock now
            os.kill(int(marker.name.rsplit("-", 1)[1]), signal.SIGTERM)
            self.assertTrue(self._wait(lambda: self._part("play")))
        [line] = self._part("play")
        self.assertEqual((line["path"], line["device"]), ("ended", "office"))
        self.assertNotIn("lock_ms", line)

    def test_here_without_remote_the_service_speaks_itself(self):
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="2000000000", IDLE_office="300")
        self.assertTrue(self._wait(lambda: self.log_file.exists() and
                                   "speak.sh -v" in self.log_file.read_text(encoding="utf-8")))
        calls = self.log_file.read_text(encoding="utf-8")
        self.assertNotIn("--deliver", calls)
        self.assertTrue(calls.rstrip().endswith("-"), calls)

    def test_linux_with_gnome_via_dbus(self):
        # Without ioreg the command asks the Mutter IdleMonitor; gdbus reports milliseconds
        import claude_speak
        (self.bin / "ioreg").unlink()
        gdbus = self.bin / "gdbus"
        gdbus.write_text('#!/bin/sh\necho "(uint64 42000,)"\n', encoding="utf-8")
        gdbus.chmod(0o755)
        with mock.patch.dict(os.environ, {**self.env, "IDLE_office": "100"}):
            self.assertEqual(claude_speak.choose_device(["here", "office"]), "here")
        with mock.patch.dict(os.environ, {**self.env, "IDLE_office": "41"}):
            self.assertEqual(claude_speak.choose_device(["here", "office"]), "office")

    def test_prompt_ends_the_playback_also_without_remote(self):
        import claude_speak
        run_dir = self.tmp / "run" / "voicemill"
        run_dir.mkdir(parents=True)
        running = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                    "claude_speak"], start_new_session=True)
        (run_dir / f"running-{claude_speak._ident('abc')}-{running.pid}").touch()
        try:
            run = subprocess.run([sys.executable, str(SCRIPT), "prompt"],
                                 input=json.dumps({"session_id": "abc", "prompt": "Shh"}),
                                 text=True,
                                 capture_output=True, timeout=20,
                                 env={**self.env, "SPEAK_DEVICES": "here office"})
            self.assertEqual(run.returncode, 0)
            self.assertIsNotNone(running.wait(timeout=5))
        finally:
            running.kill()
            running.wait()
        self.assertIn("speak.sh --stop --source abc", self.log_file.read_text(encoding="utf-8"))

    def test_no_device_answers(self):
        import claude_speak
        with mock.patch.dict(os.environ, self.env):
            self.assertIsNone(claude_speak.choose_device(["asleep"]))

    # --- Choose immediately whoever is in use right now ----------------------------------

    def _choose(self, **env: str) -> tuple[str | None, float, list[str]]:
        """choose_device(["here", "office"]) in this process: result, duration in s and the
        lines of the log, stragglers collected."""
        import claude_speak
        with mock.patch.dict(os.environ, {**self.env, **env}), \
                self.assertLogs("claude_speak", level="INFO") as log:
            begin = time.monotonic()
            device = claude_speak.choose_device(["here", "office"])
            duration = time.monotonic() - begin
            claude_speak.stragglers_collect()
        return device, duration, log.output

    def test_freshly_used_applies_immediately(self):
        import claude_speak
        device, duration, lines = self._choose(IOREG_NS="2000000000", IDLE_office="3",
                                               SLEEP_office="2")
        self.assertEqual(device, "here")
        self.assertLess(duration, 1.5)
        self.assertEqual(claude_speak._CHOICE["kind"], "immediate")
        text = "\n".join(lines)
        self.assertIn("immediate, office not waited for", text)
        self.assertIn("Device choice late: office 3 s", text)
        self.assertNotIn("missed", text)
        self.assertEqual(claude_speak._STRAGGLERS, {})

    def test_without_fresh_input_waits_for_all(self):
        import claude_speak
        device, duration, lines = self._choose(IOREG_NS="100000000000", IDLE_office="3",
                                               SLEEP_office="0.5")
        self.assertEqual(device, "office")
        self.assertGreaterEqual(duration, 0.5)
        self.assertEqual(claude_speak._CHOICE["kind"], "all")
        self.assertNotIn("Device choice late", "\n".join(lines))

    def test_missed_if_the_straggler_is_unused_for_less_time(self):
        device, _, lines = self._choose(IOREG_NS="5000000000", IDLE_office="0",
                                        SLEEP_office="1")
        self.assertEqual(device, "here")
        self.assertIn("Device choice immediate missed: office 0 s, chosen here 5 s",
                      "\n".join(lines))

    def test_invalid_speak_idle_is_reported(self):
        import claude_speak as c
        for value in ("2h", "nan", "-5", ""):
            with mock.patch.dict(os.environ, {"SPEAK_IDLE": value}), \
                    self.assertLogs(c.log, "ERROR") as log_file:
                self.assertEqual(c.idle_limit(), c.IDLE_MAX, value)
            self.assertIn("SPEAK_IDLE", log_file.output[0])
        with mock.patch.dict(os.environ, {"SPEAK_IDLE": "7200"}):
            self.assertEqual(c.idle_limit(), 7200)

    def test_speak_idle_also_limits_the_shortcut(self):
        import claude_speak
        device, _, _ = self._choose(IOREG_NS="7000000000", IDLE_office="5000",
                                    SPEAK_IDLE="5")
        self.assertIsNone(device)
        self.assertEqual(claude_speak._CHOICE["kind"], "all")

    def test_turned_off_waits_for_all(self):
        import claude_speak
        with mock.patch.object(claude_speak, "IDLE_IMMEDIATE", -1):
            device, duration, _ = self._choose(IOREG_NS="2000000000", IDLE_office="300",
                                               SLEEP_office="0.5")
        self.assertEqual(device, "here")
        self.assertGreaterEqual(duration, 0.5)
        self.assertEqual(claude_speak._CHOICE["kind"], "all")

    def test_deadline_ends_what_does_not_answer(self):
        import claude_speak
        with mock.patch.object(claude_speak, "DETECT_TIMEOUT", 0.5):
            device, duration, lines = self._choose(IOREG_NS="100000000000", IDLE_office="3",
                                                   SLEEP_office="3")
        self.assertEqual(device, "here")
        self.assertLess(duration, 2)
        self.assertEqual(claude_speak._CHOICE["kind"], "deadline")
        self.assertIn("office no answer until the deadline", "\n".join(lines))

    def test_chain_names_the_kind_of_choice(self):
        self._stop(SPEAK_DEVICES="here office", IOREG_NS="2000000000", IDLE_office="300",
                   SLEEP_office="2")
        # play collects the straggler after the handover; only then is it done
        self.assertTrue(self._wait(lambda: self.log.exists() and "Device choice late"
                                   in self.log.read_text(encoding="utf-8")))
        [line] = self._part("play")
        self.assertEqual((line["device"], line["choice"]), ("here", "immediate"))
        self.assertLess(line["devices_ms"] - line["begin_ms"], 1000)


class Check(unittest.TestCase):
    """check: reads the hooks from settings.json under HOME and asks via a fake ssh. The
    ssh answers --status, git describe and the query per device; a device named "asleep"
    is not reachable."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="check"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        ssh = self.bin / "ssh"
        ssh.write_text(
            '#!/bin/sh\ntarget=""; last=""\n'
            'for a; do target="$last"; last="$a"; done\n'
            '[ "$target" = asleep ] && { echo "ssh: connect: Operation timed out" >&2; exit 255; }\n'
            'case "$last" in\n'
            '  *--status*) echo \'{"ok": true, "state": "ready"}\';;\n'
            '  *describe*) echo v9.9.9;;\n'
            '  *\'echo "idle\'*) echo "idle 12"; echo "player ffmpeg"\n'
            '              [ "$target" = muted ] && echo "mute 1700000000"\n'
            '              [ "$target" = expired ] && echo "mute 1700000000 1700000100";;\n'
            'esac\n', encoding="utf-8")
        ssh.chmod(0o755)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp)}
        # check reports hooks whose script does not exist; the entries below point here
        script = self.tmp / "vm" / "integrations" / "claude-code" / "claude_speak.py"
        script.parent.mkdir(parents=True)
        script.write_text("", encoding="utf-8")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _settings(self, hooks: dict) -> None:
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({"hooks": hooks}),
                                                            encoding="utf-8")

    @staticmethod
    def _hook(command: str) -> list:
        return [{"hooks": [{"type": "command", "command": command}]}]

    def _default(self, devices: str = "office") -> None:
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        prefix = f"SPEAK_REMOTE=mac SPEAK_DEVICES='{devices}'"
        self._settings({
            "Stop": self._hook(f"{prefix} {script} stop"),
            "StopFailure": self._hook(f"{prefix} {script} abort"),
            "UserPromptSubmit": self._hook(f"SPEAK_REMOTE=mac {script} prompt")})

    def _check(self, **env: str) -> tuple[int, str]:
        run = subprocess.run([sys.executable, str(SCRIPT), "check"], stdin=subprocess.DEVNULL,
                             text=True, capture_output=True, env={**self.env, **env}, timeout=30)
        return run.returncode, run.stdout

    def test_all_present(self):
        self._default()
        rc, out = self._check()
        self.assertEqual(rc, 0, out)
        self.assertIn("Variable  SPEAK_DEVICES=office", out)
        self.assertIn("Compute   mac: ssh ok, v9.9.9", out)
        self.assertIn("Service ready", out)
        self.assertIn("Device    office: Idle 12 s, Player ffmpeg", out)
        self.assertIn("Notification missing (optional)", out)
        self.assertTrue(out.rstrip().endswith("Result: all present"), out)

    def test_speak_off_is_a_notice(self):
        self._default()
        rc, out = self._check(SPEAK_OFF="1")
        self.assertEqual(rc, 0, out)
        self.assertIn("Notice: SPEAK_OFF=1: all hooks do nothing", out)
        self.assertNotIn("Variable  SPEAK_OFF=1\n", out)  # only once, as a notice

    def test_voices_per_project(self):
        # Without remote mode this clone computes, and its voices/ count
        vm = self.tmp / "vm"
        (vm / "voices").mkdir(parents=True)
        for name in ("lecturer", "marketing"):
            (vm / "voices" / f"{name}.wav").write_bytes(b"")
        (vm / "speak.sh").write_text('echo \'{"ok": true, "state": "ready"}\'\n',
                                     encoding="utf-8")
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        self._settings({"Stop": self._hook(f"{script} stop"),
                        "UserPromptSubmit": self._hook(f"{script} prompt")})
        local = {"VOICEMILL_DIR": str(vm)}
        rc, out = self._check(SPEAK_VOICES="notes=lecturer", **local)
        self.assertEqual(rc, 0, out)
        self.assertIn("Variable  SPEAK_VOICES=notes=lecturer", out)
        self.assertNotIn("Voice ", out)
        rc, out = self._check(SPEAK_VOICES="notes=lectrer broken", **local)
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: SPEAK_VOICES: broken is not a pair project=voice", out)
        self.assertIn("ERROR: SPEAK_VOICES: there is no lectrer for notes (lecturer, "
                      "marketing)", out)
        rc, out = self._check(SPEAK_NAMES="notes=Slips broken", **local)
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: SPEAK_NAMES: broken is not a folder=name pair", out)
        self.assertNotIn("SPEAK_NAMES: notes", out)
        # Voices from the private folder apply as well
        private = self.tmp / "private"
        private.mkdir()
        (private / "invented.wav").write_bytes(b"")
        rc, out = self._check(SPEAK_VOICES="notes=invented", VOICEMILL_VOICES=str(private),
                              **local)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Voice ", out)
        # In remote mode the voices lie on the Mac; only the form is checked here
        self._default()
        rc, out = self._check(SPEAK_VOICES="notes=own broken", **local)
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: SPEAK_VOICES: broken is not a pair project=voice", out)
        self.assertNotIn("own for notes", out)

    def test_sleeping_device_is_a_notice(self):
        self._default("office asleep")
        rc, out = self._check()
        self.assertEqual(rc, 0, out)
        self.assertIn("Notice: asleep: ssh does not answer (ssh: connect: Operation timed out)",
                      out)
        self.assertIn("Result: all present (1 notice)", out)

    def test_mute_is_a_notice(self):
        self._default("office muted")
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        mute.write_text("", encoding="utf-8")  # created by hand, without a time
        rc, out = self._check()
        self.assertEqual(rc, 0, out)
        self.assertIn("Mute      Notice: here, /speak unmute lifts it", out)
        self.assertRegex(out, r"Mute      Notice: muted since \d{4}-\d\d-\d\d \d\d:\d\d, ")
        self.assertNotIn("office since", out)
        self.assertIn("Result: all present (2 notices)", out)

    def test_quieter_is_a_notice(self):
        # At 0 % nothing plays, and the symbol in the menu bar does not show it
        self._default()
        file = self.tmp / ".cache" / "voicemill" / "volume"
        file.parent.mkdir(parents=True)
        for content, text in (("0\n", "at 0 %, so silent;"), ("40\n", "at 40 %;")):
            with self.subTest(content=content):
                file.write_text(content, encoding="utf-8")
                rc, out = self._check()
                self.assertEqual(rc, 0, out)
                self.assertIn(f"Volume    Notice: the voice plays here {text}", out)
                self.assertIn("Result: all present (1 notice", out)
        file.write_text("100\n", encoding="utf-8")
        self.assertNotIn("Volume", self._check()[1])

    def test_mute_with_deadline(self):
        # Running deadline here, expired one on a device: check names both and clears nothing
        self._default("office expired")
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        content = f"1700000000\n{int(time.time()) + 600}\n"
        mute.write_text(content, encoding="utf-8")
        rc, out = self._check()
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"Mute      Notice: here since \d{4}-\d\d-\d\d \d\d:\d\d until "
                              r"(tomorrow )?\d\d:\d\d, /speak unmute lifts it earlier")
        self.assertRegex(out, r"Mute      Notice: expired: deadline at \d\d:\d\d over, the file "
                              r"still lies there; an older version there stays muted")
        mute.write_text("1700000000\n1700000100\n", encoding="utf-8")
        rc, out = self._check()
        self.assertIn("Notice: here: deadline at", out)
        self.assertTrue(mute.exists())

    def test_mute_duration_from_the_file_and_elsewhere(self):
        self._default()
        conf = self.tmp / ".config" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("SPEAK_MUTE_DURATION=soon\n", encoding="utf-8")
        rc, out = self._check()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: SPEAK_MUTE_DURATION='soon' is not a duration", out)
        conf.write_text("SPEAK_MUTE_DURATION=2h\n", encoding="utf-8")
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        self._settings({
            "Stop": self._hook(f"SPEAK_DEVICES=office {script} stop"),
            "UserPromptSubmit": self._hook(f"SPEAK_MUTE_DURATION=1h {script} prompt")})
        rc, out = self._check()
        self.assertNotIn("is not a duration", out)
        self.assertIn("Notice: SPEAK_MUTE_DURATION in the prefix before the UserPromptSubmit hook "
                      "does not apply", out)

    def test_if_no_device_answers_it_is_a_problem(self):
        self._default("asleep")
        rc, out = self._check()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: asleep: ssh does not answer", out)
        self.assertIn("Result: 1 problem(s)", out)

    def test_mismatched_variables_between_hooks(self):
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        self._settings({
            "Stop": self._hook(f"SPEAK_REMOTE=mac SPEAK_DEVICES=office "
                               f"SPEAK_VOICE=a {script} stop"),
            # The prompt hook does not need SPEAK_DEVICES, only the remote mode
            "UserPromptSubmit": self._hook(f"SPEAK_REMOTE=mac {script} prompt"),
            "Notification": self._hook(f"SPEAK_DEVICES=office {script} notification")})
        rc, out = self._check()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: SPEAK_REMOTE differs: Stop mac, UserPromptSubmit mac, "
                      "Notification (not set)", out)
        self.assertIn("Notice: SPEAK_VOICE differs", out)
        self.assertNotIn("SPEAK_DEVICES differs", out)
        # The second notice: Notification without PreToolUse and PermissionRequest
        self.assertIn("Notice: Announcement while waiting only partly registered, missing "
                      "PreToolUse, PermissionRequest (register --announce-waiting adds them)", out)
        # The third: a setup from before the StopFailure hook
        self.assertIn("Notice: Without StopFailure an abort by an error stays silent, say at the "
                      "usage limit (register adds it)", out)
        self.assertIn("Result: 1 problem(s) (3 notices)", out)

    def test_settings_file_instead_of_prefix(self):
        # The same hook commands on every device, the values stand in the file
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        self._settings({"Stop": self._hook(f"{script} stop"),
                        "UserPromptSubmit": self._hook(f"{script} prompt"),
                        "Notification": self._hook(f"{script} notification")})
        file = self.tmp / ".config" / "voicemill" / "speak.conf"
        file.parent.mkdir(parents=True)
        file.write_text("SPEAK_REMOTE=mac\nSPEAK_DEVICES='office'\n", encoding="utf-8")
        rc, out = self._check()
        self.assertEqual(rc, 0, out)
        self.assertIn(f"File      {file}: 2 setting(s)", out)
        self.assertIn("Variable  SPEAK_DEVICES=office", out)
        self.assertIn("Compute   mac: ssh ok", out)
        self.assertNotIn("differs", out)
        # A prefix comes before the file, and then the hook differs
        self._settings({"Stop": self._hook(f"SPEAK_REMOTE=computer {script} stop"),
                        "UserPromptSubmit": self._hook(f"{script} prompt")})
        rc, out = self._check()
        self.assertIn("ERROR: SPEAK_REMOTE differs: Stop computer, UserPromptSubmit mac", out)
        # A line that does not count is an error and comes only once
        file.write_text("SPEAK_REMOTE=mac\nSPEAK_DEVICE=office\n", encoding="utf-8")
        run = subprocess.run([sys.executable, str(SCRIPT), "check"], stdin=subprocess.DEVNULL,
                             text=True, capture_output=True, env=self.env, timeout=30)
        self.assertIn("File      ERROR: Line 2: SPEAK_DEVICE is not a setting",
                      run.stdout)
        self.assertNotIn("Line 2", run.stderr)

    def test_missing_stop_hook_and_missing_settings(self):
        self._settings({"UserPromptSubmit": self._hook(
            "python3 x/integrations/claude-code/claude_speak.py prompt")})
        rc, out = self._check()
        self.assertEqual(rc, 1, out)
        self.assertIn("ERROR: Stop missing", out)
        (self.tmp / ".claude" / "settings.json").unlink()
        rc, out = self._check()
        self.assertEqual(rc, 1, out)
        self.assertIn("not readable", out)

    def test_prefix_comes_before_settings_and_environment(self):
        # As with the hook: environment, over it env from settings.json, over that the prefix
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps({
            "env": {"SPEAK_DEVICES": "asleep", "SPEAK_LOUDER": "5"},
            "hooks": {"Stop": self._hook(f"SPEAK_REMOTE=mac SPEAK_DEVICES=office "
                                         f"{script} stop"),
                      "UserPromptSubmit": self._hook(f"SPEAK_REMOTE=mac {script} prompt")}}),
            encoding="utf-8")
        rc, out = self._check(SPEAK_DEVICES="terminal", SPEAK_LOUDER="9",
                              SPEAK_TEMPO="1.2")
        self.assertEqual(rc, 0, out)
        self.assertIn("Variable  SPEAK_DEVICES=office", out)
        self.assertIn("Variable  SPEAK_LOUDER=5", out)
        self.assertIn("Variable  SPEAK_TEMPO=1.2", out)
        self.assertNotIn("asleep", out)
        self.assertNotIn("terminal", out)

    def _check_json(self) -> tuple[int, dict]:
        run = subprocess.run([sys.executable, str(SCRIPT), "check", "--json"],
                             stdin=subprocess.DEVNULL, text=True, capture_output=True,
                             env=self.env, timeout=30)
        return run.returncode, json.loads(run.stdout.splitlines()[-1])

    def test_invalid_tempo(self):
        # The Mac app reads the tempo from the line under Variable; the error line stands in an
        # area of its own, otherwise the app would read it as the tempo
        self._default()
        file = self.tmp / ".config" / "voicemill" / "speak.conf"
        file.parent.mkdir(parents=True)
        for value, valid in (("1,0", False), ("''", False), ("1.0", True), ("2.0", True)):
            with self.subTest(value=value):
                file.write_text(f"SPEAK_TEMPO={value}\n", encoding="utf-8")
                rc, result = self._check_json()
                lines = result["lines"]
                variable = [x for x in lines if x["area"] == "Variable"
                            and x["text"].startswith("SPEAK_TEMPO=")]
                self.assertEqual(len(variable), 1, lines)
                self.assertEqual(variable[0]["level"], "ok")
                errors = [x for x in lines if x["area"] == "Tempo"]
                self.assertEqual(len(errors), 0 if valid else 1, lines)
                self.assertEqual(rc, 0 if valid else 1, lines)
                if not valid:
                    self.assertEqual(errors[0]["level"], "error")

    def test_effective_value_as_in_check(self):
        # set --json reports under effective the same value that check shows as Variable
        import claude_speak
        script = "python3 $HOME/vm/integrations/claude-code/claude_speak.py"
        settings = {
            "env": {"SPEAK_TEMPO": "1.15", "SPEAK_LOUDER": "5"},
            "hooks": {"Stop": self._hook(f"SPEAK_REMOTE=mac SPEAK_TEMPO=1.2 {script} stop"),
                      "UserPromptSubmit": self._hook(f"SPEAK_REMOTE=mac {script} prompt"),
                      "Notification": self._hook(f"SPEAK_VOICE=lecturer {script} notification")}}
        (self.tmp / ".claude").mkdir(exist_ok=True)
        (self.tmp / ".claude" / "settings.json").write_text(json.dumps(settings),
                                                            encoding="utf-8")
        file = self.tmp / ".config" / "voicemill" / "speak.conf"
        file.parent.mkdir(parents=True)
        file.write_text("SPEAK_TEMPO=1.05\nSPEAK_LOUDER=7\nSPEAK_VOICE=devotional\n",
                        encoding="utf-8")
        _, result = self._check_json()
        shown = dict(x["text"].split("=", 1) for x in result["lines"]
                     if x["area"] == "Variable")
        environment, _, prefixes = claude_speak.hooks_read(settings)
        values, _ = claude_speak.config_read(file)
        for name in ("SPEAK_TEMPO", "SPEAK_LOUDER", "SPEAK_VOICE", "SPEAK_ANNOUNCE"):
            with self.subTest(name=name):
                self.assertEqual(hook_setup().effective_value(name, values, environment, prefixes),
                                 shown.get(name))
        self.assertEqual(shown["SPEAK_TEMPO"], "1.2")
        self.assertEqual(shown["SPEAK_VOICE"], "devotional")  # prefix only before Notification

    def test_hooks_read(self):
        import claude_speak
        environment, registered, prefixes = claude_speak.hooks_read({
            "env": {"SPEAK_LOUDER": 12, "SPEECH_SERVICE_IDLE": 3600, "OTHER": "x"},
            "hooks": {"Stop": self._hook("SPEAK_REMOTE_REPO='~/R/vm' python3 "
                                         "a/integrations/claude-code/claude_speak.py stop"),
                      "Notification": [{"matcher": "permission_prompt", "hooks": [
                          {"type": "command", "command": "python3 b/integrations/claude-code/"
                                                         "claude_speak.py notification"}]}],
                      "PreToolUse": self._hook("other.sh")}})
        self.assertEqual(environment, {"SPEAK_LOUDER": "12", "SPEECH_SERVICE_IDLE": "3600"})
        self.assertEqual(registered, {"Stop": ["stop"], "Notification": ["notification"]})
        self.assertEqual(prefixes, {"Stop": {"SPEAK_REMOTE_REPO": "~/R/vm"},
                                    "Notification": {}})
        # Broken entries that Claude Code itself rejected must not abort check
        self.assertEqual(claude_speak.hooks_read({
            "env": ["SPEAK_LOUDER=12"],
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": None}]}]}}),
            ({}, {}, {}))
        self.assertTrue(hook_setup()._service(0, "[1]", "")[1])

    def test_player_search_does_not_play(self):
        import claude_speak
        name = hook_setup().REMOTE_PLAYER_NAME
        self.assertNotIn("exec", name)
        for player in ("printf %s paplay;", "printf %s ffmpeg;", "printf %s ffplay;"):
            self.assertIn(player, name)
        self.assertNotIn("exec", claude_speak.REMOTE_STOP)


class CoreInBundle(unittest.TestCase):
    """speak.sh and the hook script in the bundle of the Mac app. Instead of Python a script
    lies there that prints environment and arguments; no service starts, nothing sounds."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bundle"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _core(self, dir: Path) -> Path:
        core = dir / "voicemill"
        (core / "tools").mkdir(parents=True)
        shutil.copy(SCRIPT.parents[2] / "speak.sh", core / "speak.sh")
        (core / "VERSION").write_text("v1.2.3\n", encoding="utf-8")
        py = dir / "python" / "bin" / "python3"
        py.parent.mkdir(parents=True)
        py.write_text('#!/bin/sh\necho "py=$0"\necho "args=$*"\n'
                      'echo "pythonpath=${PYTHONPATH-gone}"\n'
                      'echo "bytecode=${PYTHONDONTWRITEBYTECODE-}"\n', encoding="utf-8")
        py.chmod(0o755)
        return core

    def _run(self, core: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/bash", str(core / "speak.sh"), "--status"],
                              capture_output=True, text=True, timeout=30,
                              env={**os.environ, "PYTHONPATH": "/foreign"})

    def test_speak_sh_takes_the_python_in_the_bundle_shielded(self):
        core = self._core(self.tmp / "My voicemill.app" / "Contents" / "Resources")
        run = self._run(core)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(f"py={core.parent / 'python' / 'bin' / 'python3'}", run.stdout)
        self.assertIn("args=" + str(core / "tools" / "speech_service.py") + " --status",
                      run.stdout)
        self.assertIn("pythonpath=gone", run.stdout)
        self.assertIn("bytecode=1", run.stdout)

    def test_python_next_to_a_clone_does_not_count(self):
        core = self._core(self.tmp / "no-bundle")
        run = self._run(core)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Environment missing", run.stderr)

    def test_hook_script_shields_itself_in_the_bundle(self):
        import claude_speak
        core = self._core(self.tmp / "voicemill.app" / "Contents" / "Resources")
        previous = sys.dont_write_bytecode
        self.addCleanup(setattr, sys, "dont_write_bytecode", previous)
        with mock.patch.object(claude_speak, "REPO", core), \
                mock.patch.dict(os.environ, {"PYTHONPATH": "/foreign", "PYTHONHOME": "/foreign"}):
            claude_speak.bundle_shield()
            self.assertNotIn("PYTHONPATH", os.environ)
            self.assertNotIn("PYTHONHOME", os.environ)
            self.assertEqual(os.environ["PYTHONDONTWRITEBYTECODE"], "1")
            self.assertEqual(os.environ["PYTHONNOUSERSITE"], "1")

    def test_in_the_clone_the_environment_stays(self):
        import claude_speak
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/own"}):
            claude_speak.bundle_shield()  # REPO is this clone, without VERSION
            self.assertEqual(os.environ["PYTHONPATH"], "/own")

    def test_check_reports_missing_breath_attenuation(self):
        status = {"ok": True, "state": "ready", "version": "v1.2.3",
                  "core": "/Applications/voicemill.app/x/speech_service.py", "breath": "missing"}
        text, problem = hook_setup()._service(0, json.dumps(status), "")
        self.assertTrue(problem)
        self.assertIn("v1.2.3", text)
        self.assertIn("voicemill.app", text)
        self.assertIn("breath is not attenuated", text)
        status["breath"] = "on"
        self.assertFalse(hook_setup()._service(0, json.dumps(status), "")[1])
        # A service before Stimmwerk v0.20.0 does not know the fields
        text, problem = hook_setup()._service(
            0, '{"ok": true, "state": "ready", "pause": {"waiting": 1}}', "")
        self.assertIn("paused", text)
        self.assertFalse(problem)
        self.assertEqual(hook_setup()._service(0, '{"ok": true, "state": "ready"}', ""),
                         ("Service ready", False))


class Output(unittest.TestCase):
    """The line Output in check from the status of the service (audio output failing) and
    playback.log with a limit (log_rotate)."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="output"))
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_line_in_check(self):
        since = int(time.mktime((2026, 12, 10, 9, 38, 0, 0, 0, -1)) * 1000)
        ok = {"failing": False, "failures_in_row": 0, "since_ms": None, "message": "",
              "restarts": 0, "hung": False}
        status = {"ok": True, "state": "ready", "output": ok}
        self.assertIsNone(hook_setup()._output_check(status))
        # A service before this version, off or broken: no line
        for other in ({"ok": True, "state": "ready"}, {"ok": True, "state": "off"}, None):
            self.assertIsNone(hook_setup()._output_check(other))
        text, problem, notice = hook_setup()._output_check(
            {**status, "output": {**ok, "failures_in_row": 1, "since_ms": since,
                                  "message": "PaErrorCode -9986"}})
        self.assertEqual((problem, notice), (False, True))
        self.assertEqual(text, "last job without sound since 09:38 (PaErrorCode -9986)")
        text, problem, notice = hook_setup()._output_check(
            {**status, "output": {**ok, "failing": True, "failures_in_row": 3,
                                  "since_ms": since, "message": "PaErrorCode -9986"}})
        self.assertEqual((problem, notice), (True, False))
        self.assertTrue(text.startswith("Audio output failing since 09:38: 3 local jobs"))
        self.assertIn("speak.sh --quit", text)
        text, problem, _ = hook_setup()._output_check(
            {**status, "output": {**ok, "hung": True}})
        self.assertTrue(problem)
        self.assertIn("PortAudio hung", text)
        for call, what in (("abort", "the audio output does not respond"),
                           ("job", "the running job makes no progress")):
            text, problem, _ = hook_setup()._output_check(
                {**status, "output": {**ok, "hung": True},
                 "standstill": {"call": call, "since_s": 7}})
            self.assertTrue(problem)
            self.assertTrue(text.startswith(f"Service at a standstill for 7 s, {what}"))
        self.assertEqual(
            hook_setup()._output_check({**status, "recovered": {
                "time_ms": since, "call": "abort", "trace": "/x/hang-1.txt"}}),
            ("Service hung on 12/10 09:38 and restarted itself, "
             "trace /x/hang-1.txt", False, True))
        text, problem, _ = hook_setup()._output_check(
            {**status, "output": {**ok, "failing": True, "since_ms": since,
                                  "message": "Audio output not loadable: PortAudio missing"}})
        self.assertTrue(problem)
        self.assertTrue(text.startswith("Audio output failing since 09:38 (Audio output not "
                                        "loadable"))
        self.assertNotIn("0 local", text)
        self.assertEqual(hook_setup()._output_check({**status, "output": {**ok, "restarts": 2}}),
                         ("Audio output ok, PortAudio restarts: 2 (see the log)",
                          False, False))

    def test_hanging_core_audio(self):
        since = int(time.mktime((2026, 12, 24, 1, 47, 0, 0, 0, -1)) * 1000)
        status = {"ok": True, "state": "ready",
                  "output": {"failing": True, "failures_in_row": 2, "hung": False},
                  "core_audio": {"hung": True, "since_ms": since}}
        text, problem, _ = hook_setup()._output_check(status)
        self.assertTrue(problem)
        self.assertRegex(text, r"^Core Audio has not responded since (12/24 )?01:47 at the latest")
        # First SIGTERM, then -9; a restart of the service does not help and is not mentioned
        self.assertLess(text.index("sudo killall coreaudiod"),
                        text.index("sudo killall -9 coreaudiod"))
        self.assertNotIn("--quit", text)
        for hung in (False, None):
            status["core_audio"]["hung"] = hung
            self.assertTrue(
                hook_setup()._output_check(status)[0].startswith("Audio output failing"))
            self.assertIsNone(hook_setup()._core_audio_line(status))
        self.assertIsNone(hook_setup()._core_audio_line([1]))

    def test_generations_move_up(self):
        log = self.tmp / "playback.log"
        for name, content in (("playback.log", "now.." * 10), ("playback.log.1", "one"),
                              ("playback.log.3", "three")):
            (self.tmp / name).write_text(content, encoding="utf-8")
        self.c.log_rotate(log, limit=20, keep=3)
        files = {p.name: p.read_text(encoding="utf-8") for p in self.tmp.iterdir()
                 if not p.name.endswith(".lock")}
        self.assertEqual(files, {"playback.log.1": "now.." * 10, "playback.log.2": "one",
                                 "playback.log.3": "three"})

    def test_who_does_not_get_the_lock_does_not_rotate(self):
        log = self.tmp / "playback.log"
        log.write_text("long" * 10, encoding="utf-8")
        with open(self.tmp / "playback.log.lock", "a") as lock:
            self.c._lock(lock)
            self.c.log_rotate(log, limit=20)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()),
                         ["playback.log", "playback.log.lock"])

    def test_log_line_rotates_first(self):
        import functools
        dir = self.tmp / "voicemill"
        dir.mkdir()
        (dir / "playback.log").write_text("old" * 10, encoding="utf-8")
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp)}), \
                mock.patch.object(self.c, "log_rotate",
                                  functools.partial(self.c.log_rotate, limit=20)):
            self.c.log_line("new")
        self.assertEqual((dir / "playback.log.1").read_text(encoding="utf-8"), "old" * 10)
        self.assertTrue((dir / "playback.log").read_text(encoding="utf-8")
                        .endswith("claude_speak: new\n"))


class Display(unittest.TestCase):
    """Hook display (MessageDisplay) as a subprocess and the switch marker [on|off]."""

    REPLY = "Text\n<!-- speak: Hello. -->"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="display"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.switch = self.tmp / ".cache" / "voicemill" / "marker"

    def _run(self, payload, env: dict | None = None, *arguments: str):
        command = [sys.executable, str(SCRIPT), *(arguments or ("display",))]
        data = payload if isinstance(payload, str) else json.dumps(payload)
        return subprocess.run(command, input=data, text=True, capture_output=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                                   "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"), **(env or {})})

    def _payload(self, **fields) -> dict:
        return {"hook_event_name": "MessageDisplay", "message_id": "m", "index": 0,
                "final": True, "delta": self.REPLY, **fields}

    def test_shows_the_marker_as_a_quote_line(self):
        self.switch.parent.mkdir(parents=True)
        self.switch.touch()
        run = self._run(self._payload())
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), {"hookSpecificOutput": {
            "hookEventName": "MessageDisplay", "displayContent": "Text\n> 🔊 Hello."}})

    def test_stays_silent(self):
        self.switch.parent.mkdir(parents=True)
        self.switch.touch()
        for name, payload, env in (
                # The terminal sends line by line: index above 0 or final still false
                ("index", self._payload(index=1), None),
                ("not final", self._payload(final=False), None),
                ("without marker", self._payload(delta="Just text."), None),
                ("no text", self._payload(delta=None), None),
                ("SPEAK_OFF", self._payload(), {"SPEAK_OFF": "1"}),
                ("broken", "{no json", None),
                ("list", [1, 2], None)):
            with self.subTest(case=name):
                run = self._run(payload, env)
                self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))
        self.switch.unlink()
        run = self._run(self._payload())
        self.assertEqual((run.returncode, run.stdout), (0, ""))

    def test_switch(self):
        def marker(*arguments):
            run = self._run("", None, "marker", *arguments, "--json")
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)

        self.assertEqual(marker(), {"marker": False, "registered": False})
        self.assertEqual(marker("on"), {"marker": True, "registered": False})
        self.assertTrue(self.switch.exists())
        (self.tmp / "claude").mkdir()
        command = f"/usr/bin/python3 /x/{'integrations/claude-code/claude_speak.py'} display"
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {
            "MessageDisplay": [{"hooks": [{"type": "command", "command": command}]}]}}),
            encoding="utf-8")
        self.assertEqual(marker(), {"marker": True, "registered": True})
        self.assertEqual(marker("off"), {"marker": False, "registered": True})
        self.assertFalse(self.switch.exists())
        run = self._run("", None, "marker", "unmute")
        self.assertEqual(run.returncode, 2)


class InterimSentence(unittest.TestCase):
    """Marker <!-- interim: … -->: the hook display sees it before the first tool and starts the
    subcommand interim, which hands it to speak.sh with --interim."""

    MARKER = "<!-- interim: Let me look. -->"
    TEXT = f"A quick look.\n{MARKER}"

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="interim"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.log_file = self.tmp / "call.txt"
        # Under another name first: the call comes from a background process, the test waits for
        # the finished file
        (self.tmp / "speak.sh").write_text(
            f'{{ printf "%s|%s\\n" "${{SPEAK_PROJECT-}}" "$*"; cat; }} > "{self.log_file}.new"\n'
            f'mv "{self.log_file}.new" "{self.log_file}"\n', encoding="utf-8")

    def _env(self, env: dict | None = None) -> dict:
        return {"VOICEMILL_DIR": str(self.tmp), "PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                "CLAUDE_CONFIG_DIR": str(self.tmp / "claude"), **(env or {})}

    def _payload(self, **fields) -> dict:
        return {"hook_event_name": "MessageDisplay", "session_id": "abc", "index": 0,
                "final": True, "delta": self.TEXT, "cwd": "/x/notes", **fields}

    def _run(self, event: str, payload: dict, env: dict | None = None):
        return subprocess.run([sys.executable, str(SCRIPT), event], input=json.dumps(payload),
                              text=True, capture_output=True, timeout=30, env=self._env(env))

    def _call(self) -> str:
        """The call of speak.sh; it deletes the log."""
        if not self.log_file.exists():
            return ""
        text = self.log_file.read_text(encoding="utf-8")
        self.log_file.unlink()
        return text

    def _history(self) -> list[dict]:
        dir = self.tmp / ".cache" / "voicemill" / "history"
        return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(dir.glob("*.json"))]

    def _transcript(self, *texts: str) -> str:
        path = self.tmp / "transcript.jsonl"
        lines = [{"type": "user", "message": {"role": "user", "content": "Go"}}]
        lines += [{"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}
                  for t in texts]
        path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
        return str(path)

    def test_the_markers_are_not_confused(self):
        self.assertIsNone(self.c.marker_find(self.TEXT))
        self.assertIsNone(self.c.marker_find("<!-- speak: Done. -->", self.c.INTERIM_MARKER))
        self.assertEqual(self.c.marker_find(self.TEXT, self.c.INTERIM_MARKER), "Let me look.")

    def test_which_marker_counts(self):
        for name, delta, expected in (
                ("at the end", self.TEXT, ("Let me look.", "")),
                ("with a voice", "<!-- interim lecturer: Let me look. -->",
                 ("Let me look.", "lecturer")),
                ("in a code block", f"{FENCE3}\n{self.MARKER}\n{FENCE3}\nText", ("", "")),
                ("in backticks", f"The marker `{self.MARKER}` is an example.", ("", "")),
                ("empty", "Text\n<!-- interim: -->", ("", "")),
                # With a speech marker it is the finished answer or the text before a question
                ("both markers", f"{self.TEXT}\n<!-- speak: Done. -->", ("", ""))):
            with self.subTest(case=name):
                self.assertEqual(self.c.interim_sentence(self._payload(delta=delta)), expected)

    def test_in_the_terminal_the_transcript_decides(self):
        # Only the line with the marker comes there; whether it stands in a code block, only the
        # whole text shows
        line = {"index": 1, "delta": self.MARKER}
        path = self._transcript("Before it.", self.TEXT)
        self.assertEqual(self.c.interim_sentence(self._payload(**line, transcript_path=path)),
                         ("Let me look.", ""))
        with mock.patch.object(self.c, "TRANSCRIPT_WAIT", 0):
            for text in (f"{FENCE3}\n{self.MARKER}\n{FENCE3}", "Without a marker",
                         f"{self.TEXT}\n<!-- speak: Done. -->"):
                path = self._transcript(text)
                self.assertEqual(
                    self.c.interim_sentence(self._payload(**line, transcript_path=path)),
                    ("", ""), text)
            self.assertEqual(self.c.interim_sentence(self._payload(**line)), ("", ""))

    def test_display_starts_the_interim_sentence(self):
        before = time.time_ns() // 1_000_000
        run = self._run("display", self._payload())
        self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))
        deadline = time.monotonic() + 20
        while not self.log_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        head, text = self._call().split("\n", 1)
        self.assertEqual(text, "Let me look.")
        self.assertTrue(head.startswith("notes|-v colleague -t 1.0 --louder 8 --source abc "
                                        "--announce From Notes. --interim "), head)
        # MS is the start of the hook, not that of the second process
        self.assertLessEqual(before, int(head.split("--interim ")[1].split()[0]))
        [entry] = self._history()
        self.assertEqual((entry["text"], entry["interim"]), ("Let me look.", True))

    def test_interim_sentence_writes_its_line_of_the_chain(self):
        # Without the stopwatch in _command it would be missing silently, and chain.py would see no
        # interim sentences
        run = self._run("interim", self._payload())
        self.assertEqual((run.returncode, self._call().split("\n", 1)[1]),
                         (0, "Let me look."))
        [log] = (self.tmp / "run").rglob("playback.log")
        chains = [json.loads(z.split("Chain: ", 1)[1])
                  for z in log.read_text(encoding="utf-8").splitlines() if "Chain: " in z]
        self.assertEqual([k["event"] for k in chains], ["interim"])

    def test_display_starts_nothing_without_a_reason(self):
        with mock.patch.object(self.c.subprocess, "Popen") as popen, \
                mock.patch.object(self.c, "playback_log", return_value=self.tmp / "log"):
            for payload in (self._payload(delta="Only text."), self._payload(delta=None),
                            self._payload(delta="Text\n<!-- speak: Done. -->"),
                            self._payload(agent_id="a1")):  # subagents do not speak
                self.c.interim_launch(payload)
            popen.assert_not_called()
            self.c.interim_launch(self._payload())
            popen.assert_called_once()

    def test_display_shows_it_as_a_quote_line(self):
        with mock.patch.object(self.c, "marker_show_on", return_value=True):
            self.assertEqual(self.c.display(self._payload()),
                             "A quick look.\n> 🔊 Let me look.")

    def test_stays_silent(self):
        secret = "<!-- interim: The password: Summer2026! works. -->"
        for name, payload, env in (
                ("switched off", self._payload(), {"SPEAK_INTERIM": "0"}),
                ("SPEAK_OFF", self._payload(), {"SPEAK_OFF": "1"}),
                ("credentials", self._payload(delta=secret), None),
                ("without a marker", self._payload(delta="Text"), None),
                ("no payload", [], None)):
            with self.subTest(case=name):
                self.assertEqual(self._run("interim", payload, env).returncode, 0)
                self.assertEqual(self._call(), "")
        for mode in ("off", "file"):
            self._run("prompt", {"session_id": "abc", "prompt": f"/speak {mode}"},
                      {"SPEAK_PRESTART": "0"})
            self._run("interim", self._payload())
            self.assertEqual(self._call(), "", mode)
        self.assertEqual(self._history(), [])

    def test_muted_only_into_the_history(self):
        dir = self.tmp / ".cache" / "voicemill"
        dir.mkdir(parents=True)
        (dir / "muted-projects").write_text(f"{int(time.time()) + 600}\tnotes\n",
                                            encoding="utf-8")
        self._run("interim", self._payload())
        (dir / "muted-projects").unlink()
        (dir / "mute").write_text(f"{time.time():.0f}\n", encoding="utf-8")
        self._run("interim", self._payload())
        self.assertEqual(self._call(), "")
        self.assertEqual([e["silent"] for e in self._history()], ["project", "muted"])

    def test_stop_speaks_afterwards_as_always(self):
        self._run("start", {"session_id": "abc", "source": "startup"},
                  {"SPEAK_PRESTART": "0"})
        self._run("interim", self._payload())
        self.assertIn("Let me look.", self._call())
        # The same text as an answer sounds anyway, and without a speech marker the fallback
        # sentence comes
        self._run("stop", self._payload(
            last_assistant_message="Text\n<!-- speak: Let me look. -->"))
        self.assertIn("Let me look.", self._call())
        self._run("stop", self._payload(last_assistant_message=self.TEXT))
        self.assertIn("Done, the answer is in the text.", self._call())

    def test_variables_in_front_of_the_stop_hook_apply(self):
        (self.tmp / "claude").mkdir()
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command":
                        "SPEAK_VOICE=lecturer /usr/bin/python3 "
                        "/x/integrations/claude-code/claude_speak.py stop"}]}]}}),
            encoding="utf-8")
        self._run("interim", self._payload())
        self.assertIn("-v lecturer ", self._call())

    def test_outdated(self):
        now = time.time_ns() // 1_000_000
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            def outdated(age_s: float) -> bool:
                return self.c.interim_outdated(
                    {"source": "abc", "interim": now - round(age_s * 1000)})

            self.assertFalse(outdated(1))
            self.assertTrue(outdated(self.c.INTERIM_MAX + 1))
            for job in ({}, {"interim": 0}, {"interim": True}, {"interim": "1"}):
                self.assertFalse(self.c.interim_outdated(job), job)
            # A speech marker after it means: Claude has moved on
            self.c.spoken_record("abc", "Done.", self.c.SPOKEN_STOP)
            self.assertTrue(outdated(1))
            self.assertFalse(outdated(-5))

    def test_play_drops_an_outdated_one(self):
        job = {"args": ["-v", "colleague"], "text": "Let me look.", "source": "abc"}
        now = time.time_ns() // 1_000_000
        with mock.patch.object(self.c, "invoke", return_value=0) as invoke, \
                mock.patch.object(self.c, "devices", return_value=["here"]), \
                mock.patch.object(self.c, "choose_device", return_value="here"), \
                mock.patch.object(self.c, "state_dir", return_value=self.tmp), \
                mock.patch.object(self.c, "muted_since", return_value=None), \
                mock.patch.object(self.c, "WINDOWS", False), \
                mock.patch.dict(os.environ):
            os.environ.pop("SPEAK_REMOTE", None)
            self.assertEqual(self.c.play({**job, "interim": now - 60_000}), 0)
            invoke.assert_not_called()
            self.assertEqual(self.c.play({**job, "interim": now}), 0)
        self.assertEqual(invoke.call_args.args[0],
                         ["-v", "colleague", "--interim", str(now), "-"])

    def test_delivered_the_point_in_time_comes_as_environment(self):
        # As an option an older speak.sh on the computer there would abort
        ssh = self.tmp / "bin" / "ssh"
        ssh.parent.mkdir()
        ssh.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" > "{self.tmp}/ssh.txt"\ncat >/dev/null\n'
                       "printf PCM\n", encoding="utf-8")
        ssh.chmod(0o755)
        now = time.time_ns() // 1_000_000
        job = {"args": ["-v", "colleague", "--source", "abc"], "text": "Let me look.",
               "source": "abc"}
        env = {"SPEAK_REMOTE": "mac", "SPEAK_PLAYER": "/bin/sh -c 'cat >/dev/null'",
               "PATH": f"{ssh.parent}:/usr/bin:/bin"}
        self._run("play", {**job, "interim": now}, env)
        call = (self.tmp / "ssh.txt").read_text(encoding="utf-8")
        self.assertIn(f"env SPEAK_INTERIM_SENTENCE={now} ", call)
        self.assertNotIn("--interim", call)
        # An answer never carries it, not even inherited
        self._run("play", job, {**env, "SPEAK_INTERIM_SENTENCE": "1"})
        self.assertNotIn("INTERIM_SENTENCE", (self.tmp / "ssh.txt").read_text(encoding="utf-8"))

    def test_rules_only_with_the_hook(self):
        def context(env: dict | None = None) -> str:
            run = self._run("start", {"session_id": "abc", "source": "startup"},
                            {"SPEAK_PRESTART": "0", **(env or {})})
            return json.loads(run.stdout)["hookSpecificOutput"]["additionalContext"]

        without = context()
        self.assertNotIn("interim:", without)
        self.assertIn("### What else applies", without)
        (self.tmp / "claude").mkdir()
        command = "/usr/bin/python3 /x/integrations/claude-code/claude_speak.py display"
        (self.tmp / "claude" / "settings.json").write_text(json.dumps({"hooks": {
            "MessageDisplay": [{"hooks": [{"type": "command", "command": command}]}]}}),
            encoding="utf-8")
        with_hook = context()
        self.assertTrue(with_hook.startswith(without))
        self.assertIn("<!-- interim: ", with_hook)
        self.assertEqual(context({"SPEAK_INTERIM": "0"}), without)

    def test_full_passes_over_it(self):
        self._run("stop", self._payload(
            last_assistant_message="The whole answer.\n<!-- speak: Done. -->"))
        self._run("interim", self._payload())
        self._call()
        run = subprocess.run([sys.executable, str(SCRIPT), "replay", "--full"], text=True,
                             capture_output=True, timeout=30, env=self._env())
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("The whole answer.", self._call())

    def test_limit_as_in_the_service(self):
        service = (SCRIPT.parents[2] / "tools" / "speech_service.py").read_text(encoding="utf-8")
        self.assertIn(f"\nINTERIM_MAX = {self.c.INTERIM_MAX}\n", service)

    def test_half_an_emoji_in_the_interim_sentence(self):
        run = self._run("interim", self._payload(
            delta="Go \U0000d83d\n<!-- interim: I am taking \U0000d83d a look. -->"))
        self.assertEqual((run.returncode, "Traceback" in run.stderr), (0, False), run.stderr)
        self.assertTrue(self._call().endswith("I am taking a look."))


class Setup(unittest.TestCase):
    """register, unregister and set against settings.json in a CLAUDE_CONFIG_DIR of its own;
    the real setup stays untouched."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="setup"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.config = self.tmp / "claude"
        self.config.mkdir()
        self.settings = self.config / "settings.json"
        # Without SPEAK_* from the environment of the developer: it would come before the
        # settings file, and a device choice or remote mode would make check ask real devices.
        # Without VOICEMILL_VOICES: the private voices of the developer would otherwise count as
        # existing
        own = {k: v for k, v in os.environ.items()
               if not k.startswith("SPEAK_") and k != "VOICEMILL_VOICES"}
        self.env = {**own, "CLAUDE_CONFIG_DIR": str(self.config), "HOME": str(self.tmp),
                    "XDG_CONFIG_HOME": str(self.tmp / "xdg")}

    def _run(self, *arguments: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *arguments], capture_output=True,
                              text=True, timeout=30, env=self.env, stdin=subprocess.DEVNULL)

    def _json(self, *arguments: str) -> tuple[int, dict]:
        run = self._run(*arguments, "--json")
        return run.returncode, json.loads(run.stdout)

    def _write(self, data) -> str:
        text = json.dumps(data) if not isinstance(data, str) else data
        self.settings.write_text(text, encoding="utf-8")
        return text

    def test_empty_setup_and_back(self):
        rc, plan = self._json("register")
        self.assertEqual(rc, 0)
        self.assertFalse(self.settings.exists())  # without --apply only shown
        rc, result = self._json("register", "--apply", plan["check_value"])
        self.assertEqual(rc, 0, result)
        self.assertTrue(result["applied"])
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        # StopFailure belongs to the base set: without it an abort by an error would stay silent
        self.assertEqual(sorted(data["hooks"]), ["Stop", "StopFailure", "UserPromptSubmit"])
        abort = data["hooks"]["StopFailure"][0]
        self.assertNotIn("matcher", abort)
        self.assertTrue(abort["hooks"][0]["async"])
        self.assertTrue(abort["hooks"][0]["command"].endswith("claude_speak.py abort"))
        self.assertTrue((self.config / "commands" / "speak.md").is_symlink())
        rc, second = self._json("register", "--apply")
        self.assertEqual(rc, 0)
        self.assertFalse(second["change"])  # no second entry
        rc, _ = self._json("unregister", "--apply")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {})
        self.assertFalse((self.config / "commands" / "speak.md").exists())

    def test_foreign_stays_and_unregister_restores_the_content(self):
        previous = {"env": {"FOO": "1"}, "model": "x", "hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "echo foreign"}]}],
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "w"}]}]}}
        self._write(previous)
        rc, _ = self._json("register", "--always-on", "--announce-waiting", "--apply")
        self.assertEqual(rc, 0)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["env"], {"FOO": "1"})
        self.assertEqual(data["hooks"]["Stop"][0]["hooks"][0]["command"], "echo foreign")
        self.assertEqual(data["hooks"]["Notification"][0]["matcher"],
                         "permission_prompt|elicitation_dialog|elicitation_url_dialog")
        self.assertTrue(data["hooks"]["Stop"][1]["hooks"][0]["async"])
        # Question and approval: a group of their own next to the foreign PreToolUse hook
        question = data["hooks"]["PreToolUse"][1]
        self.assertEqual(question["matcher"], "AskUserQuestion|ExitPlanMode")
        self.assertTrue(question["hooks"][0]["command"].endswith("claude_speak.py question"))
        approval = data["hooks"]["PermissionRequest"][0]
        self.assertNotIn("matcher", approval)
        self.assertTrue(approval["hooks"][0]["async"])
        self.assertTrue(approval["hooks"][0]["command"].endswith("claude_speak.py approval"))
        rc, _ = self._json("unregister", "--apply")
        self.assertEqual(rc, 0)
        # Equal in content, not byte for byte: json.dump writes with its own indentation
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), previous)

    def test_display_only_with_option(self):
        rc, plan = self._json("register", "--display")
        self.assertEqual(rc, 0)
        rc, result = self._json("register", "--display", "--apply", plan["check_value"])
        self.assertEqual(rc, 0, result)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(sorted(data["hooks"]),
                         ["MessageDisplay", "Stop", "StopFailure", "UserPromptSubmit"])
        display = data["hooks"]["MessageDisplay"][0]
        self.assertNotIn("matcher", display)
        # Synchronous with a short deadline: Claude Code shows what the hook prints
        self.assertNotIn("async", display["hooks"][0])
        self.assertEqual(display["hooks"][0]["timeout"], 2)
        self.assertTrue(display["hooks"][0]["command"].endswith("claude_speak.py display"))
        run = self._run("marker", "--json")
        self.assertEqual(json.loads(run.stdout)["registered"], True)
        rc, _ = self._json("unregister", "--apply")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), {})

    def test_stopfailure_gets_the_prefix_of_the_stop_hook_and_foreign_stays(self):
        # A setup from before the StopFailure hook with remote mode before the stop hook and
        # the StopFailure hook of another program (such as iTerm2)
        self._json("register", "--apply")
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        stop = data["hooks"]["Stop"][0]["hooks"][0]
        guard, call = stop["command"].split("; ", 1)
        stop["command"] = f"{guard}; SPEAK_REMOTE=mac {call}"
        data["hooks"]["StopFailure"] = [{"hooks": [{"type": "command", "command": "it2 hook"}]}]
        self._write(data)
        rc, _ = self._json("register", "--apply")
        self.assertEqual(rc, 0)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        groups = data["hooks"]["StopFailure"]
        self.assertEqual(groups[0]["hooks"][0]["command"], "it2 hook")
        self.assertIn("; SPEAK_REMOTE=mac ", groups[1]["hooks"][0]["command"])
        self.assertTrue(groups[1]["hooks"][0]["command"].endswith("claude_speak.py abort"))
        # check sees StopFailure like Stop (the prompt hook without a prefix it reports rightly)
        run = self._run("check")
        self.assertIn("Stop mac, StopFailure mac,", run.stdout)
        self.assertNotIn("Without StopFailure", run.stdout)

    def test_other_installation_is_a_conflict_and_switch_keeps_the_prefix(self):
        foreign = ("SPEAK_DEVICES='here macbook' /old/.venv/bin/python "
                   "/old/integrations/claude-code/claude_speak.py stop")
        text = self._write({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "async": True, "command": foreign}]}]}})
        rc, plan = self._json("register", "--apply")
        self.assertEqual(rc, 1)
        self.assertTrue(plan["conflicts"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)  # nothing written
        rc, _ = self._json("register", "--switch", "--apply")
        self.assertEqual(rc, 0)
        import claude_speak
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        command = data["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("SPEAK_DEVICES='here macbook' ", command)
        self.assertIn(str(SCRIPT), command)
        self.assertTrue(data["hooks"]["Stop"][0]["hooks"][0]["async"])
        # check still reads the prefix as a variable, not as a command name
        _, _, prefixes = claude_speak.hooks_read(data)
        self.assertEqual(prefixes["Stop"], {"SPEAK_DEVICES": "here macbook"})

    def test_invalid_json_stays_untouched(self):
        text = self._write('{"hooks": ')
        run = self._run("register", "--apply")
        self.assertEqual(run.returncode, 1)
        self.assertIn("not readable", run.stdout)
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_changed_check_value_writes_nothing(self):
        self._write({"env": {}})
        _, plan = self._json("register")
        text = self._write({"env": {"NEW": "1"}})  # Claude Code wrote in the meantime
        rc, result = self._json("register", "--apply", plan["check_value"])
        self.assertEqual(rc, 1)
        self.assertIn("differ from the plan", result["error"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_file_instead_of_link_stays(self):
        (self.config / "commands").mkdir()
        own = self.config / "commands" / "speak.md"
        own.write_text("my version", encoding="utf-8")
        rc, plan = self._json("register", "--apply")
        self.assertEqual(rc, 1)
        self.assertEqual(plan["link"]["action"], "kept")
        self.assertEqual(own.read_text(encoding="utf-8"), "my version")

    def test_backup_is_never_overwritten(self):
        self._write({"env": {"A": "1"}})
        self.assertEqual(self._json("register", "--apply")[0], 0)
        self.assertEqual(self._json("unregister", "--apply")[0], 0)
        backups = sorted(self.config.glob("settings.json.voicemill-*"))
        self.assertEqual(len(backups), 2)
        contents = {s.read_text(encoding="utf-8") for s in backups}
        self.assertIn('{"env": {"A": "1"}}', contents)  # the original file

    def test_command_with_spaces_in_the_path_can_be_parsed_again(self):
        import claude_speak
        python = Path("/Programs with spaces/voicemill.app/python/bin/python3")
        with mock.patch.object(claude_speak, "core_python", return_value=python):
            command = hook_setup().hook_command("stop", "SPEAK_LOUDER=12")
        entry = claude_speak.entry_parse("Stop", 0, 0, command)
        self.assertEqual(entry.python, str(python))
        self.assertEqual(entry.prefix, "SPEAK_LOUDER=12")
        self.assertEqual(entry.subcommand, "stop")
        self.assertTrue(entry.own)

    def test_guard_lets_the_hook_end_quietly(self):
        # The Python is missing, say after deleting the app: exit 0 instead of an error with
        # every input in Claude Code
        import claude_speak
        with mock.patch.object(claude_speak, "core_python",
                               return_value=Path("/does/not/exist/python3")):
            command = hook_setup().hook_command("prompt")
        run = subprocess.run(["/bin/sh", "-c", command], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stderr, b"")

    def test_set_writes_a_line_and_reports_overriding(self):
        conf = self.tmp / "xdg" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        conf.write_text("# my note\nSPEAK_TEMPO=1.1\nSPEAK_VOICE=lecturer\n",
                        encoding="utf-8")
        self._write({"env": {"SPEAK_VOICE": "devotional"}})
        rc, result = self._json("set", "SPEAK_VOICE=marketing")
        self.assertEqual(rc, 0, result)
        self.assertEqual(conf.read_text(encoding="utf-8"),
                         "# my note\nSPEAK_TEMPO=1.1\nSPEAK_VOICE=marketing\n")
        self.assertEqual(result["overridden"], ["env in settings.json"])
        self.assertEqual(self._json("set", "SPEAK_TEMPO=")[0], 0)  # removed
        self.assertNotIn("SPEAK_TEMPO", conf.read_text(encoding="utf-8"))

    def test_set_rejects_wrong_input(self):
        self.assertEqual(self._run("set", "DOES_NOT_EXIST=1").returncode, 2)
        self.assertEqual(self._run("set", "SPEAK_VOICE=nobody").returncode, 1)
        self.assertEqual(self._run("set").returncode, 2)

    def test_set_checks_the_tempo(self):
        # A tempo the service rejects would make every answer fail
        conf = self.tmp / "xdg" / "voicemill" / "speak.conf"
        for value in ("0.5", "0.85", "1.0", "2.0"):
            with self.subTest(value=value):
                rc, result = self._json("set", f"SPEAK_TEMPO={value}")
                self.assertEqual(rc, 0, result)
                self.assertEqual(conf.read_text(encoding="utf-8"), f"SPEAK_TEMPO={value}\n")
        for value in ("1,0", "abc", "0.49", "2.01", "nan", "inf"):
            with self.subTest(value=value):
                rc, result = self._json("set", f"SPEAK_TEMPO={value}")
                self.assertEqual(rc, 1, result)
                self.assertIn("not a number", result["error"])
                self.assertEqual(conf.read_text(encoding="utf-8"), "SPEAK_TEMPO=2.0\n")

    def test_set_checks_louder_and_idle(self):
        for name, good, wrong in (
                ("SPEAK_LOUDER", ("0", "8", "15"), ("loud", "-1", "15.5", "nan")),
                ("SPEAK_IDLE", ("0", "7200"), ("2h", "-1", "nan", "inf"))):
            for value in good:
                self.assertEqual(self._json("set", f"{name}={value}")[0], 0, value)
            for value in wrong:
                rc, result = self._json("set", f"{name}={value}")
                self.assertEqual(rc, 1, value)
                self.assertIn("not a number", result["error"])

    def test_check_reports_values_that_do_not_apply(self):
        # Entered by hand, or a voice that no longer exists: with the first two every answer
        # fails, with the third the default applies silently
        self._write({"env": {"SPEAK_VOICE": "nobody", "SPEAK_LOUDER": "loud",
                             "SPEAK_IDLE": "2h"}})
        errors = {z["area"]: z["text"] for z in
                  json.loads(self._run("check", "--json").stdout)["lines"]
                  if z["level"] == "error"}
        self.assertIn("there is no nobody", errors.get("Voice", ""))
        self.assertIn("'loud' is not a number", errors.get("Louder", ""))
        self.assertIn("'2h' is not a number", errors.get("Idle", ""))
        self._write({"env": {"SPEAK_VOICE": "colleague", "SPEAK_LOUDER": "8",
                             "SPEAK_IDLE": "7200"}})
        errors = {z["area"] for z in
                  json.loads(self._run("check", "--json").stdout)["lines"]
                  if z["level"] == "error"}
        self.assertFalse(errors & {"Voice", "Louder", "Idle"}, errors)

    def test_set_checks_the_mute_duration(self):
        # Applies only from the file: env in settings.json does not override it
        conf = self.tmp / "xdg" / "voicemill" / "speak.conf"
        self._write({"env": {"SPEAK_MUTE_DURATION": "1h"}})
        rc, result = self._json("set", "SPEAK_MUTE_DURATION=2h")
        self.assertEqual((rc, result["effective"], result["overridden"]), (0, "2h", []), result)
        for value in ("soon", "30s", "48h", "until 17"):
            with self.subTest(value=value):
                rc, result = self._json("set", f"SPEAK_MUTE_DURATION={value}")
                self.assertEqual(rc, 1, result)
                self.assertEqual(conf.read_text(encoding="utf-8"), "SPEAK_MUTE_DURATION=2h\n")

    def test_set_reports_what_applies(self):
        # The Mac app sets its check mark from it: file, above it env, above that the prefix
        # before Stop
        rc, result = self._json("set", "SPEAK_TEMPO=1.2")
        self.assertEqual((rc, result["effective"], result["overridden"]), (0, "1.2", []))
        self._write({"env": {"SPEAK_TEMPO": "1.0"}})
        rc, result = self._json("set", "SPEAK_TEMPO=1.25")
        self.assertEqual((rc, result["effective"]), (0, "1.0"))
        self.assertEqual(result["overridden"], ["env in settings.json"])
        rc, result = self._json("set", "SPEAK_TEMPO=")
        self.assertEqual((rc, result["effective"]), (0, "1.0"))
        # A prefix only before the Notification hook does not override the answers
        def hook(command: str) -> list:
            return [{"hooks": [{"type": "command", "command": command}]}]

        self._write({"hooks": {
            "Stop": hook(f"{sys.executable} {SCRIPT} stop"),
            "Notification": hook(f"SPEAK_TEMPO=0.9 {sys.executable} {SCRIPT} notification")}})
        rc, result = self._json("set", "SPEAK_TEMPO=1.15")
        self.assertEqual((rc, result["effective"]), (0, "1.15"))
        self.assertEqual(result["overridden"], ["the prefix before the Notification hook"])
        rc, result = self._json("set", "SPEAK_TEMPO=")
        self.assertEqual((rc, result["effective"]), (0, None))

    def test_check_reports_double_installation_and_missing_script(self):
        own = f"{sys.executable} {SCRIPT} stop"
        foreign = "python3 /gone/integrations/claude-code/claude_speak.py stop"
        self._write({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": own},
                                                   {"type": "command", "command": foreign}]}]}})
        run = self._run("check", "--json")
        result = json.loads(run.stdout)
        texts = " | ".join(z["text"] for z in result["lines"] if z["level"] == "error")
        self.assertIn("which does not exist", texts)
        self.assertIn("twice", texts)
        self.assertEqual(len(result["hooks_core"]), 2)

    def test_check_tells_unreadable_from_nothing_registered(self):
        # With null the Mac app keeps core and voice; with [] it takes its own
        self.assertFalse(self.settings.exists())
        self.assertEqual(self._json("check")[1]["hooks_core"], [])
        self._write({})
        self.assertEqual(self._json("check")[1]["hooks_core"], [])
        for content in (b"", b'{"hooks": ', b"[]", b"\xff"):
            with self.subTest(content=content):
                self.settings.write_bytes(content)
                rc, result = self._json("check")
                self.assertEqual((rc, result["hooks_core"]), (1, None))
                first = result["lines"][0]
                self.assertEqual((first["area"], first["level"]), ("Hooks", "error"))

    def test_check_reports_stimmwerk_next_to_it(self):
        # Both hook scripts read both markers: registered side by side, every answer would
        # speak twice, once in English and once in German
        own = f"{sys.executable} {SCRIPT} stop"
        original = "/s/.venv/bin/python /s/integrationen/claude-code/claude_sprechen.py stop"
        self._write({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": own},
                                                   {"type": "command", "command": original}]}]}})
        result = json.loads(self._run("check", "--json").stdout)
        texts = " | ".join(z["text"] for z in result["lines"] if z["level"] == "error")
        self.assertIn("Stimmwerk is registered too (Stop)", texts)
        self.assertEqual(len(result["hooks_core"]), 1)  # Stimmwerk is no installation of this

    def test_symlink_stays_and_permissions_stay(self):
        # settings.json from a repo with dotfiles: the target is written, the link stays
        dotfiles = self.tmp / "dotfiles"
        dotfiles.mkdir()
        real = dotfiles / "settings.json"
        real.write_text('{"env": {"TOKEN": "secret"}}', encoding="utf-8")
        real.chmod(0o600)
        self.settings.symlink_to(real)
        self.assertEqual(self._json("register", "--apply")[0], 0)
        self.assertTrue(self.settings.is_symlink())
        self.assertIn("Stop", json.loads(real.read_text(encoding="utf-8"))["hooks"])
        self.assertEqual(real.stat().st_mode & 0o777, 0o600)
        for backup in self.config.glob("settings.json.voicemill-*"):
            self.assertEqual(backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(dotfiles.iterdir()), [real])  # no intermediate file, no backup

    def test_backups_have_a_limit(self):
        self._write({"env": {}})
        for _ in range(hook_setup().BACKUPS + 2):
            self.assertEqual(self._json("register", "--apply")[0], 0)
            self.assertEqual(self._json("unregister", "--apply")[0], 0)
        self.assertEqual(len(list(self.config.glob("settings.json.voicemill-*"))),
                         hook_setup().BACKUPS)

    def _in_process(self, *arguments: str) -> tuple[int, dict]:
        """As _json, but in the test process, so that a test gets in between the steps."""
        out = io.StringIO()
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(sys, "stdout", out):
            command, *rest = [*arguments, "--json"]
            rc = (hook_setup().config_set(rest) if command == "set"
                  else hook_setup().setup(command, rest))
        return rc, json.loads(out.getvalue())

    def test_if_claude_code_writes_in_between_its_version_stays(self):
        import claude_speak
        foreign = '{"permissions": {"allow": ["Bash(ls)"]}}'
        real = os.chmod
        for previous in ('{"env": {}}', None):
            for command in ("register",) if previous is None else ("register", "unregister"):
                with self.subTest(previous=previous, command=command):
                    shutil.rmtree(self.config)
                    self.config.mkdir()
                    if previous is not None:
                        self._write(previous)
                    if command == "unregister":
                        self.assertEqual(self._json("register", "--apply")[0], 0)
                    backups = sorted(self.config.glob("settings.json.voicemill-*"))

                    def chmod(*args, **kw):  # the last step before replacing
                        real(*args, **kw)
                        self._write(foreign)

                    with mock.patch.object(claude_speak.os, "chmod", chmod):
                        rc, result = self._in_process(command, "--apply")
                    self.assertEqual(rc, 1)
                    self.assertIn("differ from the plan", result["error"])
                    self.assertFalse(result["applied"])
                    self.assertEqual(self.settings.read_text(encoding="utf-8"), foreign)
                    # No surplus backup and no intermediate file
                    self.assertEqual(sorted(self.config.glob("settings.json.voicemill-*")),
                                     backups)
                    self.assertEqual(list(self.config.glob(".settings.json*")), [])
        # The next run takes the new version and adds to it
        self.assertEqual(self._json("register", "--apply")[0], 0)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(data["permissions"], {"allow": ["Bash(ls)"]})
        self.assertIn("Stop", data["hooks"])

    def test_simultaneous_setups_lose_nothing(self):
        calls = (["--announce-waiting"], ["--display"], ["--always-on"])
        for _ in range(3):
            shutil.rmtree(self.config)
            self.config.mkdir()
            runs = [subprocess.Popen([sys.executable, str(SCRIPT), "register", *options,
                                      "--apply"], stdout=subprocess.PIPE, text=True,
                                     stderr=subprocess.STDOUT, env=self.env)
                    for options in calls]
            outputs = [p.communicate(timeout=30)[0] for p in runs]
            self.assertEqual([p.returncode for p in runs], [0] * 3, outputs)
            hooks = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]
            self.assertLessEqual({"Notification", "PermissionRequest", "PreToolUse",
                                  "MessageDisplay", "SessionStart", "Stop"}, set(hooks))

    def test_simultaneous_set_loses_no_line(self):
        import claude_speak
        values = {"SPEAK_TEMPO": "1.1", "SPEAK_LOUDER": "3", "SPEAK_IDLE": "7200",
                  "SPEAK_MUTE_DURATION": "2h", "SPEAK_ANNOUNCE": "0"}
        self.assertLessEqual(set(values), set(claude_speak.CONFIG_NAMES))
        file = self.tmp / "xdg" / "voicemill" / "speak.conf"
        for _ in range(3):
            file.unlink(missing_ok=True)
            runs = [subprocess.Popen([sys.executable, str(SCRIPT), "set", f"{n}={w}"],
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                     text=True, env=self.env) for n, w in values.items()]
            outputs = [p.communicate(timeout=30)[0] for p in runs]
            self.assertEqual([p.returncode for p in runs], [0] * len(values), outputs)
            self.assertEqual(sorted(file.read_text(encoding="utf-8").splitlines()),
                             sorted(f"{n}={w}" for n, w in values.items()))

    def test_hanging_lock_does_not_hold_up_forever(self):
        self._write({"env": {}})
        for lock, arguments in (
                (hook_setup().SETUP_LOCK, ("register", "--apply")),
                (hook_setup().SET_LOCK, ("set", "SPEAK_TEMPO=1.1"))):
            with self.subTest(lock=lock), \
                    mock.patch.object(hook_setup(), "LOCK_WAIT", 0.2):
                with mock.patch.dict(os.environ, self.env, clear=True):
                    holder = hook_setup()._alone(lock)
                with holder:
                    rc, result = self._in_process(*arguments)
                self.assertEqual(rc, 1)
                self.assertIn("locked", result["error"])
                self.assertEqual(self._in_process(*arguments)[0], 0)  # free again afterwards
        self.assertEqual(self._json("register")[0], 0)

    def test_guard_also_ends_quietly_without_script(self):
        # Python stays, the clone is moved: without the guard exit 2, and Claude Code would
        # discard every input
        import claude_speak
        with mock.patch.object(claude_speak, "SCRIPT", Path("/gone/claude_speak.py")):
            command = hook_setup().hook_command("prompt")
        run = subprocess.run(["/bin/sh", "-c", command], capture_output=True, timeout=10)
        self.assertEqual((run.returncode, run.stderr), (0, b""))

    def test_switch_keeps_env_cd_and_subcommand(self):
        import claude_speak
        old = "/old/integrations/claude-code/claude_speak.py"
        for command, stays in (
                (f"env SPEAK_LOUDER=4 /old/.venv/bin/python {old} stop",
                 "env SPEAK_LOUDER=4 "),
                (f'export SPEAK_DEVICES="here mb"; /old/.venv/bin/python {old} stop',
                 'export SPEAK_DEVICES="here mb"; '),
                (f"cd /tmp && nice -n 5 /old/.venv/bin/python {old} stop", "cd /tmp && nice -n 5 "),
                (f"(cd /tmp; /old/.venv/bin/python {old} stop)", "(cd /tmp; "),
                # If the user checks a file themselves, that is not the guard
                (f"[ -f /tmp/on ] || exit 0; /old/.venv/bin/python {old} stop",
                 "[ -f /tmp/on ] || exit 0; ")):
            e = claude_speak.entry_parse("Stop", 0, 0, command)
            new = hook_setup().switched(e)
            self.assertIn(stays, new)
            self.assertNotIn("/old/", new)
            self.assertEqual(claude_speak.entry_parse("Stop", 0, 0, new).subcommand,
                             "stop")
            self.assertTrue(claude_speak.entry_parse("Stop", 0, 0, new).own)
            self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", new]).returncode, 0, new)

    def test_two_foreign_give_one_entry(self):
        commands = [f"python3 /{n}/integrations/claude-code/claude_speak.py stop"
                    for n in ("a", "b")]
        self._write({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": b}]}
                                        for b in commands]}})
        rc, result = self._json("register", "--switch", "--apply")
        self.assertEqual(rc, 0, result)
        data = json.loads(self.settings.read_text(encoding="utf-8"))
        self.assertEqual(len(data["hooks"]["Stop"]), 1)  # otherwise every answer would speak twice

    def test_compound_command_stays_on_unregister(self):
        import claude_speak
        own = f"{sys.executable} {SCRIPT} stop"
        self._write({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": f"afplay /x.aiff && {own}"}]}]}})
        text = self.settings.read_text(encoding="utf-8")
        rc, result = self._json("unregister", "--apply")
        self.assertEqual(rc, 1)
        self.assertTrue(result["conflicts"])
        self.assertEqual(self.settings.read_text(encoding="utf-8"), text)
        # With text after it, it still counts as own: register creates no second one
        e = claude_speak.entry_parse("Stop", 0, 0, f"{own}; echo ok")
        self.assertTrue(e.own)
        self.assertFalse(e.simple)

    def test_own_entry_without_guard_gets_it(self):
        # Registered by hand or before v0.3.0: register puts the guard in front, the rest stays
        old = f"SPEAK_LOUDER=6 {sys.executable} {SCRIPT} stop"
        self._write({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "async": True, "command": old}]}]}})
        rc, plan = self._json("register")
        self.assertEqual(rc, 0, plan)
        self.assertIn("guarded", [s["action"] for s in plan["steps"]])
        self.assertEqual(self._json("register", "--apply", plan["check_value"])[0], 0)
        hook = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"][0]
        self.assertTrue(hook["command"].startswith(f"[ -x {sys.executable} ] && [ -f {SCRIPT} ]"))
        self.assertTrue(hook["command"].endswith(old))
        self.assertTrue(hook["async"])
        self.assertEqual(subprocess.run(["/bin/sh", "-n", "-c", hook["command"]]).returncode, 0)
        _, second = self._json("register")
        self.assertEqual([s["action"] for s in second["steps"] if s["event"] == "Stop"],
                         ["present"])

    def test_wrong_subcommand_is_corrected(self):
        # argparse passes over "Stop" quietly: the hook would run at every answer and never speak
        for old, new, action in (
                (f"SPEAK_LOUDER=6 {sys.executable} {SCRIPT} Stop",
                 f"SPEAK_LOUDER=6 {sys.executable} {SCRIPT} stop", "corrected"),
                (f"{sys.executable} {SCRIPT}", f"{sys.executable} {SCRIPT} stop", "corrected"),
                (f"{sys.executable} {SCRIPT} stop", f"{sys.executable} {SCRIPT} stop",
                 "guarded")):
            with self.subTest(old=old):
                self._write({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", "async": True, "command": old}]}]}})
                for expected in (action, "present"):
                    rc, result = self._json("register", "--apply")
                    self.assertEqual(rc, 0, result)
                    self.assertEqual([s["action"] for s in result["steps"]
                                      if s["event"] == "Stop"], [expected])
                hooks = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]
                hook, = hooks["Stop"][0]["hooks"]
                self.assertTrue(hook["command"].endswith(f"exit 0; {new}"), hook["command"])
                self.assertTrue(hook["async"])
                # StopFailure speaks like Stop and takes over its variables
                self.assertEqual("SPEAK_LOUDER=6 " in hooks["StopFailure"][0]["hooks"][0][
                    "command"], "SPEAK_LOUDER=6 " in old)

    def test_wrong_subcommand_next_to_the_right_one(self):
        # The right one stays with its prefix, no matter at which place it stands
        wrong, right = (f"{v}{sys.executable} {SCRIPT} {u}"
                        for v, u in (("", "Stop"), ("SPEAK_LOUDER=6 ", "stop")))
        self._write({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": b} for b in (wrong, right)]}]}})
        self.assertEqual(self._json("register", "--apply")[0], 0)
        hook, = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"]
        self.assertTrue(hook["command"].endswith(right), hook["command"])

    def test_wrong_subcommand_in_a_foreign_command_is_a_conflict(self):
        for hook in ({"command": f"{sys.executable} {SCRIPT} Stop; echo ok"},
                     {"command": sys.executable, "args": [str(SCRIPT), "Stop"]}):
            with self.subTest(hook=hook):
                text = self._write({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", **hook}]}]}})
                rc, result = self._json("register", "--apply")
                self.assertEqual((rc, len(result["conflicts"])), (1, 1), result)
                self.assertEqual(self.settings.read_text(encoding="utf-8"), text)

    def test_switch_corrects_the_subcommand(self):
        self._write({"hooks": {"Stop": [{"hooks": [{"type": "command", "command":
            "python3 /old/integrations/claude-code/claude_speak.py Stop"}]}]}})
        self.assertEqual(self._json("register", "--switch", "--apply")[0], 0)
        hook, = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"][0]["hooks"]
        self.assertTrue(hook["command"].endswith(f"{SCRIPT} stop"), hook["command"])

    def test_guard_takes_paths_as_written(self):
        # ~ and $HOME stay unquoted, otherwise the guard would check a path that never exists
        import claude_speak
        script = "~/r/integrations/claude-code/claude_speak.py"
        e = claude_speak.entry_parse("Stop", 0, 0,
                                     f'"$HOME/r/.venv/bin/python" {script} stop')
        new = hook_setup().with_guard(e)
        self.assertTrue(new.startswith(f'[ -x "$HOME/r/.venv/bin/python" ] && [ -f {script} ]'))
        # An old guard with only -x is replaced, a new one stays
        old = claude_speak.entry_parse(
            "Stop", 0, 0, f"[ -x /p/python ] || exit 0; /p/python {script} stop")
        self.assertEqual(hook_setup().with_guard(old),
                         f"[ -x /p/python ] && [ -f {script} ] || exit 0; /p/python {script} stop")
        self.assertIsNone(hook_setup().with_guard(
            claude_speak.entry_parse("Stop", 0, 0, hook_setup().with_guard(old))))

    def test_guard_finds_python_without_a_path_in_the_search_path(self):
        # [ -x python3 ] checked a file in the directory of the project: the hook ended quietly,
        # and the speech output stayed silent
        import claude_speak
        with tempfile.TemporaryDirectory() as t:
            dir = Path(t).resolve()
            script = dir / "integrations" / "claude-code" / "claude_speak.py"
            python = dir / "bin" / "python3"
            for file in (script, python):
                file.parent.mkdir(parents=True)
            script.touch()
            python.write_text("#!/bin/sh\necho ran\n", encoding="utf-8")
            python.chmod(0o755)
            (dir / "empty").mkdir()
            (dir / "environment").write_text(f"PATH={python.parent}\n", encoding="utf-8")
            with_it, without = str(python.parent), str(dir / "empty")
            for command, search_path, expected in (
                    (f"python3 {script} stop", with_it, "ran\n"),
                    (f"python3 {script} stop", without, ""),
                    (f"SPEAK_REMOTE=mac 'python3' {script} stop", with_it, "ran\n"),
                    # The guard of earlier versions is repaired
                    (f"[ -x python3 ] && [ -f {script} ] || exit 0; python3 {script} stop",
                     with_it, "ran\n"),
                    # Only the command itself sets the search path, the guard does not see it
                    (f"PATH={with_it} python3 {script} stop", without, "ran\n"),
                    (f"export PATH={with_it}; python3 {script} stop", without, "ran\n"),
                    (f". {dir}/environment; python3 {script} stop", without, "ran\n")):
                with self.subTest(command=command, search_path=search_path):
                    new = hook_setup().with_guard(
                        claude_speak.entry_parse("Stop", 0, 0, command))
                    run = subprocess.run(["/bin/sh", "-c", new], capture_output=True, text=True,
                                         cwd=without, env={"PATH": search_path}, timeout=10)
                    self.assertEqual((run.returncode, run.stdout, run.stderr),
                                     (0, expected, ""), new)
                    # The next run recognizes it and changes nothing any more
                    e = claude_speak.entry_parse("Stop", 0, 0, new)
                    self.assertEqual((e.script, e.subcommand), (str(script), "stop"))
                    self.assertIsNone(hook_setup().with_guard(e))

    def test_registering_twice_gives_one_entry(self):
        # If the second run does not recognize the guard of the first, every answer would speak
        # twice
        for old in (f"python3 {SCRIPT} stop", f"PATH=/x:$PATH python3 {SCRIPT} stop",
                    f"{SCRIPT} stop"):
            with self.subTest(old=old):
                self._write({"hooks": {"Stop": [{"hooks": [
                    {"type": "command", "command": old}]}]}})
                for action in ("guarded", "present"):
                    rc, result = self._json("register", "--apply")
                    self.assertEqual(rc, 0, result)
                    self.assertEqual([s["action"] for s in result["steps"]
                                      if s["event"] == "Stop"], [action])
                groups = json.loads(self.settings.read_text(encoding="utf-8"))["hooks"]["Stop"]
                commands = [h["command"] for g in groups for h in g["hooks"]]
                self.assertEqual(len(commands), 1)
                self.assertTrue(commands[0].endswith(f"exit 0; {old}"), commands[0])

    def test_entry_from_windows_is_recognized(self):
        # This is how register writes on Windows: python.exe and paths with /
        import claude_speak
        py = "D:/Programs/Python312/python.exe"
        script = "D:/clones/voicemill/integrations/claude-code/claude_speak.py"
        e = claude_speak.entry_parse(
            "Stop", 0, 0, f"[ -x {py} ] && [ -f {script} ] || exit 0; {py} {script} stop")
        self.assertEqual((e.python, e.script, e.subcommand, e.simple), (py, script, "stop", True))

    def test_exec_form_is_recognized(self):
        self._write({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": sys.executable, "args": [str(SCRIPT), "stop"]}]}]}})
        _, plan = self._json("register")
        self.assertEqual([s["action"] for s in plan["steps"] if s["event"] == "Stop"],
                         ["present"])

    def test_foreign_project_with_the_same_file_name_does_not_count(self):
        import claude_speak
        for command in ("python3 /other/project/claude_speak.py stop",
                        f"echo {SCRIPT} stop",
                        "python3 integrations/claude-code/claude_speak.py stop"):
            e = claude_speak.entry_parse("Stop", 0, 0, command)
            self.assertFalse(e is not None and e.own, command)
        self.assertIsNone(claude_speak.entry_parse("Stop", 0, 0, f"echo {SCRIPT} stop"))

    def test_empty_of_the_user_stays(self):
        previous = {"hooks": {"PreToolUse": [], "Stop": [{"matcher": "", "hooks": []}]}}
        self._write(previous)
        self.assertEqual(self._json("register", "--apply")[0], 0)
        self.assertEqual(self._json("unregister", "--apply")[0], 0)
        self.assertEqual(json.loads(self.settings.read_text(encoding="utf-8")), previous)
        self._write({"hooks": {}})
        _, plan = self._json("unregister")
        self.assertFalse(plan["change"])

    def test_check_value_covers_the_options(self):
        _, plan = self._json("register", "--always-on")
        rc, result = self._json("register", "--apply", plan["check_value"])
        self.assertEqual(rc, 1)
        self.assertIn("differ from the plan", result["error"])
        self.assertFalse(self.settings.exists())

    def test_set_rejects_every_line_break_and_follows_the_link(self):
        conf = self.tmp / "xdg" / "voicemill" / "speak.conf"
        conf.parent.mkdir(parents=True)
        real = self.tmp / "dotfiles.conf"
        real.write_text("SPEAK_TEMPO=1.1\n", encoding="utf-8")
        real.chmod(0o600)
        conf.symlink_to(real)
        for value in ("a\rb", "a\x85b", "a\u2028b"):
            self.assertEqual(self._run("set", f"SPEAK_DEVICES={value}").returncode, 1)
        self.assertEqual(self._run("set", "SPEAK_LOUDER=6").returncode, 0)
        self.assertTrue(conf.is_symlink())
        self.assertEqual(real.read_text(encoding="utf-8"),
                         "SPEAK_TEMPO=1.1\nSPEAK_LOUDER=6\n")
        self.assertEqual(real.stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in conf.parent.iterdir()), ["speak.conf"])

    def test_from_the_dmg_nothing_is_registered(self):
        import claude_speak
        app = Path("/Volumes/voicemill/voicemill.app/Contents/Resources/voicemill")
        with mock.patch.object(claude_speak, "SCRIPT",
                               app / "integrations" / "claude-code" / "claude_speak.py"), \
                mock.patch.object(claude_speak, "REPO", app), \
                mock.patch.object(claude_speak, "in_bundle", return_value=True), \
                mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": str(self.config),
                                             "HOME": str(self.tmp)}), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = hook_setup().setup("register", ["--apply", "--json"])
        self.assertEqual(rc, 1)
        self.assertIn("Applications", out.getvalue())
        self.assertFalse(self.settings.exists())


class SetupAsModule(unittest.TestCase):
    """hook_setup.py: border to the hook script and loading only in the command."""

    HOOKS = ("main", "_command", "_hook_setup", "_hook_start", "_hook_prompt",
             "_hook_notification", "_hook_waiting", "_hook_abort", "_hook_stop", "_announce")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="module"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "speak.sh").write_text("exit 0\n", encoding="utf-8")

    def _run(self, *arguments: str, script: Path = SCRIPT, python: tuple = (),
             payload: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-B", *python, str(script), *arguments], input=payload,
            capture_output=True, encoding="utf-8", timeout=60, cwd=self.tmp,
            env={"HOME": str(self.tmp), "PATH": "/usr/bin:/bin", "VOICEMILL_DIR": str(self.tmp),
                 "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                 "XDG_CONFIG_HOME": str(self.tmp / "xdg"),
                 "CLAUDE_CONFIG_DIR": str(self.tmp / "claude")})

    @staticmethod
    def _locals(table: symtable.SymbolTable) -> set[str]:
        """Local names of a function together with those of the functions in it."""
        names = {s.get_name() for s in table.get_symbols() if s.is_local()}
        return names.union(*map(SetupAsModule._locals, table.get_children()))

    def test_no_local_name_hides_one_of_the_file(self):
        # In Stimmwerk on 2026-12-02 a variable notice in main() hid the function notice; the
        # notification hook broke off with UnboundLocalError, and no linter reported it
        import claude_speak
        file = symtable.symtable(SCRIPT.read_text(encoding="utf-8"), str(SCRIPT), "exec")
        functions = {k.get_name(): k for k in file.get_children()}
        for name in self.HOOKS:
            with self.subTest(function=name):
                self.assertEqual(self._locals(functions[name]) & set(vars(claude_speak)),
                                 set())
        wrong = symtable.symtable("def main():\n    notice = 1\n    return notice\n", "x", "exec")
        self.assertIn("notice",
                      self._locals(wrong.get_children()[0]) & set(vars(claude_speak)))

    def test_accesses_to_the_hook_script(self):
        # Only reading and only names that exist: a typo would otherwise show only in the branch
        # that uses it, and an assignment would not reach the hooks
        import claude_speak
        tree = ast.parse(Path(hook_setup().__file__).read_text(encoding="utf-8"))
        accesses = [n for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name) and n.value.id == "claude_speak"]
        self.assertGreater(len(accesses), 100)
        self.assertEqual([n.lineno for n in accesses if not isinstance(n.ctx, ast.Load)], [])
        self.assertEqual({n.attr for n in accesses} - set(vars(claude_speak)), set())

    def test_no_hook_loads_the_setup(self):
        # With a counter check: register loads it, but not the hook script a second time (__main__)
        def loaded(*arguments: str, payload: str = "") -> set[str]:
            run = self._run(*arguments, python=("-X", "importtime"), payload=payload)
            self.assertEqual(run.returncode, 0, run.stderr[-500:])
            names = {z.rsplit("|", 1)[-1].strip() for z in run.stderr.splitlines()
                     if z.startswith("import time:")}
            self.assertIn("argparse", names)
            return names & {"hook_setup", "claude_speak"}

        payload = json.dumps({"session_id": "abc", "prompt": "Go on", "index": 0, "final": True,
                              "delta": "x", "last_assistant_message": "<!-- speak: Yes. -->"})
        for event in ("stop", "prompt", "start", "notification", "question", "approval",
                      "abort", "display"):
            with self.subTest(event=event):
                self.assertEqual(loaded(event, payload=payload), set())
        self.assertEqual(loaded("register", "--json"), {"hook_setup"})

    def test_call_isolated_and_over_a_link(self):
        # With -I the folder of the script is not in the search path
        link = self.tmp / "link.py"
        link.symlink_to(SCRIPT)
        for name, script, python in (("normal", SCRIPT, ()), ("isolated", SCRIPT, ("-I",)),
                                     ("link", link, ()), ("link isolated", link, ("-I",))):
            with self.subTest(case=name):
                run = self._run("register", "--json", script=script, python=python)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual([s["action"] for s in json.loads(run.stdout)["steps"]],
                                 ["new"] * 3)

    def test_without_the_module_a_sentence_and_the_hooks_run(self):
        folder = self.tmp / "clone" / "integrations" / "claude-code"
        folder.mkdir(parents=True)
        script = Path(shutil.copy(SCRIPT, folder))
        for command in (["register"], ["unregister"], ["check"],
                        ["set", "SPEAK_TEMPO=1.1"]):
            with self.subTest(command=command):
                run = self._run(*command, "--json", script=script)
                self.assertEqual((run.returncode, run.stderr), (1, ""))
                self.assertIn("hook_setup.py", json.loads(run.stdout)["error"])
                run = self._run(*command, script=script)
                self.assertEqual((run.returncode, run.stdout), (1, ""))
                self.assertIn("hook_setup.py", run.stderr)
                self.assertNotIn("Traceback", run.stderr)
        run = self._run("prompt", script=script,
                        payload=json.dumps({"session_id": "abc", "prompt": "Shh"}))
        self.assertEqual(json.loads(run.stdout)["decision"], "block")


class Prestart(unittest.TestCase):
    """The prompt hook prestarts the service in conversation mode if it runs here and is
    off."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="prestart"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / ".venv" / "bin").mkdir(parents=True)
        (self.tmp / ".venv" / "bin" / "python").write_text("#!/bin/sh\n", encoding="utf-8")
        (self.tmp / ".venv" / "bin" / "python").chmod(0o755)
        self.log_file = self.tmp / "calls"
        (self.tmp / "speak.sh").write_text(f'#!/bin/sh\necho "$*" >> {self.log_file}\n',
                                           encoding="utf-8")

    def _prestart(self, wait: float = 5.0, **env: str) -> str:
        import claude_speak
        environment = {"VOICEMILL_DIR": str(self.tmp), "HOME": str(self.tmp),
                       "SPEECH_SERVICE_SOCKET": str(self.tmp / "none.sock"), "SPEAK_PRESTART": "1",
                       **env}
        with mock.patch.dict(os.environ, environment):
            if "SPEAK_REMOTE" not in env:
                os.environ.pop("SPEAK_REMOTE", None)
            claude_speak.prestart()
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline and not self.log_file.exists():
            time.sleep(0.05)
        return self.log_file.read_text(encoding="utf-8") if self.log_file.exists() else ""

    def test_starts_the_service_without_waiting(self):
        self.assertEqual(self._prestart().strip(), "--prestart")

    # Without prestart: wait one second whether a call comes after all; the real one came in
    # the test above after less than 0.2 s
    def test_not_in_remote_mode(self):
        self.assertEqual(self._prestart(1.0, SPEAK_REMOTE="mac"), "")

    def test_not_when_turned_off(self):
        self.assertEqual(self._prestart(1.0, SPEAK_PRESTART="0"), "")

    def test_not_when_muted(self):
        mute = self.tmp / ".cache" / "voicemill" / "mute"
        mute.parent.mkdir(parents=True)
        mute.write_text("0\n", encoding="utf-8")
        self.assertEqual(self._prestart(1.0), "")


class Volume(unittest.TestCase):
    """volume [PERCENT] [--json]: writes the file next to player.lock on this device only, 100
    deletes it; the slider of the app reads the result as JSON."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="volume"))
        self.file = self.tmp / "voicemill" / "volume"
        patch = mock.patch.object(claude_speak, "player_lock",
                                  return_value=self.tmp / "voicemill" / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(shutil.rmtree, self.tmp)

    def _call(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.volume_command(list(arguments))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def test_set_read_and_100_deletes(self):
        self.assertEqual(self._call("--json"), (0, '{"volume": 100}\n'))
        self.assertEqual(self._call("40", "--json"), (0, '{"volume": 40}\n'))
        self.assertEqual(self.file.read_text(encoding="utf-8"), "40\n")
        self.assertEqual(self._call(), (0, "Volume 40 %\n"))
        self.assertEqual(self._call("0 %"), (0, "Volume 0 %\n"))
        self.assertEqual(self._call("100"), (0, "Volume 100 %\n"))
        self.assertFalse(self.file.exists())

    def test_wrong_value_writes_nothing(self):
        self._call("30")
        for value in ("101", "-1", "loud", "", "4.5", "²"):
            with self.subTest(value=value):
                self.assertEqual(self._call(value, "--json"), (2, ""))
        self.assertEqual(self.file.read_text(encoding="utf-8"), "30\n")

    def test_read_as_the_holder(self):
        # Same rules as LOCK_PY and the service: broken means 100, above 100 means 100
        self.file.parent.mkdir(parents=True)
        for content, value in (("55\nrest", 55), ("", 100), ("loud", 100), (" 7 \n", 7),
                               ("250", 100), ("-3", 100)):
            with self.subTest(content=content):
                self.file.write_text(content, encoding="utf-8")
                self.assertEqual(self.c.volume_read(), value)

    def test_app_names_the_same_file(self):
        import re
        identity = (SCRIPT.parent.parent.parent / "app" / "Sources" / "voicemill"
                    / "Identity.swift").read_text(encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual(values.get("volumeFile"), self.c.VOLUME)


class Stock(unittest.TestCase):
    """stock [on|off|clear|redo-last] [--json]: switch next to player.lock, recordings in the
    cache of the service; place and names as in the service and in the app."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="stock"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = self.tmp / "stock"
        self.dir.mkdir()
        for name, value in (("player_lock", self.tmp / "voicemill" / "player.lock"),
                            ("stock_dir", self.dir)):
            patch = mock.patch.object(claude_speak, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def _call(self, *arguments: str) -> tuple[int, dict | str]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.stock_command(list(arguments))
            except SystemExit as e:
                rc = e.code
        text = out.getvalue()
        return rc, json.loads(text) if "--json" in arguments and text else text

    def test_on_off(self):
        self.assertEqual(self._call("--json"),
                         (0, {"stock": True, "recordings": 0, "deleted": 0}))
        self.assertEqual(self._call("off", "--json")[1]["stock"], False)
        self.assertTrue((self.tmp / "voicemill" / "stock-off").exists())
        self.assertEqual(self._call("on", "--json")[1]["stock"], True)
        self.assertEqual(self._call("away")[0], 2)

    def test_clear_and_last(self):
        names = [f"{z * 32}.wav" for z in "abc"]
        for name in names:
            (self.dir / name).write_bytes(b"x")
        (self.dir / "last").write_text(names[1] + "\n", encoding="utf-8")
        self.assertEqual(self._call("redo-last", "--json")[1],
                         {"stock": True, "recordings": 2, "deleted": 1})
        self.assertFalse((self.dir / names[1]).exists())
        # A name that is no file name of the service deletes nothing
        (self.dir / "last").write_text("../player.lock\n", encoding="utf-8")
        self.assertEqual(self._call("redo-last", "--json")[1]["deleted"], 0)
        self.assertEqual(self._call("clear", "--json")[1],
                         {"stock": True, "recordings": 0, "deleted": 2})
        self.assertTrue((self.dir / "last").exists())

    def test_service_and_app_name_the_same(self):
        import re
        sys.path.insert(0, str(SCRIPT.parent.parent.parent / "tools"))
        try:
            import stock
        except ImportError as e:
            self.skipTest(f"tools/stock.py not loadable: {e}")
        self.assertEqual(self.c.STOCK_OFF, stock.STOCK_OFF)
        self.assertEqual(self.c.STOCK_LAST, stock.LAST)
        mock.patch.stopall()
        if importlib.util.find_spec("numpy") and importlib.util.find_spec("soundfile"):
            import speech_service
            self.assertEqual(self.c.stock_dir(), speech_service.STOCK_DIR)
            self.assertEqual(self.c.player_lock().with_name(self.c.STOCK_OFF),
                             speech_service.STOCK_SWITCH)
        identity = (SCRIPT.parent.parent.parent / "app" / "Sources" / "voicemill"
                    / "Identity.swift").read_text(encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual(values.get("stockOffFile"), self.c.STOCK_OFF)


class LetFinishSwitch(unittest.TestCase):
    """let-finish [on|off] [--json]: "Let answers finish", on without a file; the name of the file
    as in the service and in the app, and the notice in check."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="letfinish"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.file = self.tmp / "voicemill" / "let-finish-off"
        patch = mock.patch.object(claude_speak, "player_lock",
                                  return_value=self.tmp / "voicemill" / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def _call(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.let_finish_command(list(arguments))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def test_on_off_and_read(self):
        self.assertEqual(self._call("--json"), (0, '{"let_finish": true}\n'))
        self.assertEqual(self._call("off", "--json"), (0, '{"let_finish": false}\n'))
        self.assertTrue(self.file.exists())
        self.assertEqual(self._call(), (0, "Let answers finish: off\n"))
        self.assertEqual(self._call("on"), (0, "Let answers finish: on\n"))
        self.assertFalse(self.file.exists())
        self.assertEqual(self._call("on", "--json"), (0, '{"let_finish": true}\n'))  # twice on
        self.assertEqual(self._call("gone"), (2, ""))

    def test_not_writable_is_an_error(self):
        # A file where the folder should be: fails as root too
        (self.tmp / "voicemill").write_text("", encoding="utf-8")
        with self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call("off", "--json"), (1, ""))

    def test_through_main_with_its_own_home(self):
        # If the branch in main() were missing, the call would end silently with 0
        environment = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp)}

        def run(*arguments: str):
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), "let-finish", *arguments],
                               stdin=subprocess.DEVNULL, text=True, capture_output=True,
                               env=environment, timeout=30)
            return p.returncode, p.stdout

        self.assertEqual(run("off", "--json"), (0, '{"let_finish": false}\n'))
        self.assertTrue((self.tmp / ".cache" / "voicemill" / "let-finish-off").exists())
        self.assertEqual(run("on"), (0, "Let answers finish: on\n"))
        self.assertFalse((self.tmp / ".cache" / "voicemill" / "let-finish-off").exists())
        self.assertEqual(run("gone")[0], 2)

    def _line(self, status: dict | None, target: str = "", windows: bool = False,
              python: Path | None = Path("/core/python3"), devices: str = "") -> str | None:
        with mock.patch.object(self.c, "WINDOWS", windows), \
                mock.patch.object(self.c, "core_python", return_value=python), \
                mock.patch.dict(os.environ, {"SPEAK_DEVICES": devices}):
            return hook_setup()._let_finish_check(target, status)

    def test_check_when_on(self):
        old = {"ok": True, "state": "ready"}
        self.assertIn("older", self._line(old))
        self.assertIsNone(self._line({**old, "let_finish": True}))
        self.assertIsNone(self._line({"ok": True, "state": "off"}))
        self.assertIsNone(self._line(None))
        self.assertIsNone(self._line(old, windows=True))
        self.assertIsNone(self._line(None, target="mac"))
        # Device choice without this device: the service computes here but never plays itself
        self.assertIsNone(self._line(old, devices="laptop office"))
        self.assertIn("older", self._line(old, devices="laptop here"))

    def test_check_when_off(self):
        self.file.parent.mkdir()
        self.file.touch()
        new = {"ok": True, "state": "ready", "let_finish": False}
        for status in (new, {"ok": True, "state": "ready"}, {"ok": True, "state": "off"}):
            self.assertIn("interrupt running answers", self._line(status))
        self.assertIn("interrupt running answers", self._line(new, devices="laptop here"))
        for case in ({"target": "mac"}, {"windows": True}, {"python": None},
                     {"devices": "laptop office"}):
            with self.subTest(case):
                self.assertIn("does not work here", self._line(new, **case))

    def test_service_and_app_name_the_same_file(self):
        import re
        self.assertEqual(self.c.LET_FINISH_OFF, self.file.name)
        identity = (SCRIPT.parent.parent.parent / "app" / "Sources" / "voicemill"
                    / "Identity.swift").read_text(encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual(values.get("letFinishOffFile"), self.c.LET_FINISH_OFF)
        if importlib.util.find_spec("numpy") and importlib.util.find_spec("soundfile"):
            sys.path.insert(0, str(SCRIPT.parent.parent.parent / "tools"))
            import speech_service
            self.assertEqual(speech_service.LET_FINISH_OFF, self.c.LET_FINISH_OFF)
            mock.patch.stopall()
            self.assertEqual(speech_service.LAST_PCM.parent, self.c.player_lock().parent)


class HolderWithHeadphones(unittest.TestCase):
    """The holder of the lock (LOCK_PY) with HEADPHONES_ONLY. Replaced are the query of Core Audio
    (headphones.py, here two files) and ffmpeg: a program of the same name that ignores SIGTERM
    like the real one when its device is gone."""

    CHECKER = ("import os, sys, time\n"
               "if sys.argv[1] == '--watch':\n"
               "    while os.path.exists({there!r}):\n"
               "        os.write(1, b'.'); time.sleep(0.05)\n"
               "    sys.exit(1)\n"
               "if {hangs}: time.sleep(30)\n"
               "sys.stdout.write(open({device!r}).read())\n")

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="headphones"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.dir = self.tmp / "dir"
        self.dir.mkdir()
        self.switch = self.dir / claude_speak.HEADPHONES_ONLY
        self.switch.touch()
        self.device, self.there = self.tmp / "device.json", self.tmp / "there"
        self.there.touch()
        self._device(True)
        self.played, self.call = self.tmp / "played", self.tmp / "call"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self._program("ffmpeg", f'cat > "{self.played}"')

    def _program(self, name: str, content: str) -> None:
        (self.bin / name).write_text(f'#!/bin/sh\necho "$*" > "{self.call}"\n{content}\n',
                                     encoding="utf-8")
        (self.bin / name).chmod(0o755)

    def _device(self, headphones) -> None:
        self.device.write_text(json.dumps({"name": "AirPods", "uid": "u-1", "index": 5,
                                           "headphones": headphones}), encoding="utf-8")

    def _holder(self, sound: bytes = b"PCM!", hangs: bool = False) -> subprocess.Popen:
        checker = self.CHECKER.format(there=str(self.there), device=str(self.device), hangs=hangs)
        code = self.c.LOCK_PY
        for old, new in ((ascii(self.c.HEADPHONES_PY), repr(checker)),
                         ("sys.platform == 'darwin'", "True"),
                         (self.c.APP_PYTHON, "/does/not/exist"),
                         (f"timeout={self.c.HEADPHONES_DEADLINE}", "timeout=1")):
            self.assertIn(old, code)
            code = code.replace(old, new)
        holder = subprocess.Popen(
            [sys.executable, "-c", code, str(self.dir / "player.lock"), "sh", "-c",
             f'cat > /dev/null; touch "{self.tmp}/unbound"'], stdin=subprocess.PIPE,
            env={**os.environ, "PATH": f"{self.bin}:/usr/bin:/bin"})

        def end():
            holder.kill()
            holder.wait()
            holder.stdin.close()
        self.addCleanup(end)
        holder.stdin.write(sound)
        holder.stdin.flush()
        return holder

    def _rc(self, holder: subprocess.Popen) -> int:
        holder.stdin.close()
        return holder.wait(timeout=15)

    def test_plays_bound_to_the_checked_device(self):
        self.assertEqual(self._rc(self._holder()), 0)
        self.assertEqual(self.played.read_bytes(), b"PCM!")
        self.assertIn("-audio_device_index 5 ", self.call.read_text(encoding="utf-8"))
        self.assertFalse((self.tmp / "unbound").exists())

    def test_without_the_switch_the_usual_player(self):
        self.switch.unlink()
        self._device(False)
        self.assertEqual(self._rc(self._holder()), 0)
        self.assertTrue((self.tmp / "unbound").exists())

    def _silent(self, **more) -> None:
        self.assertEqual(self._rc(self._holder(**more)), self.c.HEADPHONES_RC)
        self.assertFalse(self.call.exists() or (self.tmp / "unbound").exists())
        self.assertFalse((self.dir / "last.pcm").exists())

    def test_silent_when_in_doubt(self):
        self._device(False)
        self._silent()
        for content in ("", "[]", "{}",
                        '{"headphones": "yes", "uid": "u", "index": 1, "name": "x"}'):
            with self.subTest(content=content):
                self.device.write_text(content, encoding="utf-8")
                self._silent()
        self._device(True)
        self._silent(hangs=True)
        # If the device disappeared between the check and the start
        self.there.unlink()
        self._silent()

    def test_without_a_bound_player_silent(self):
        # ffplay or paplay cannot be bound to a device
        (self.bin / "ffmpeg").unlink()
        self._program("ffplay", "cat > /dev/null")
        self._silent()

    def test_checked_once_more_after_the_waiting(self):
        # Another one holds the lock for minutes, meanwhile the AirPods are in their case
        import fcntl
        with open(self.dir / "player.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            holder = self._holder()
            time.sleep(0.6)
            self.assertIsNone(holder.poll())
            self._device(False)
        self.assertEqual(self._rc(holder), self.c.HEADPHONES_RC)
        self.assertFalse(self.call.exists())

    def test_without_headphones_it_does_not_wait_for_the_lock(self):
        import fcntl
        self._device(False)
        with open(self.dir / "player.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self._silent()

    def _plays_and_hangs(self) -> subprocess.Popen:
        self._program("ffmpeg", "trap '' TERM\nwhile :; do sleep 0.1; done")
        holder = self._holder()
        deadline = time.monotonic() + 10
        while not self.call.exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(self.call.exists())
        return holder

    def test_device_disappears_in_the_middle_of_the_sentence(self):
        holder = self._plays_and_hangs()
        self.there.unlink()
        self.assertEqual(self._rc(holder), self.c.HEADPHONES_RC)

    def test_stop_also_ends_a_hanging_player(self):
        # Without that the holder would keep the lock, and nothing would sound on the device any more
        holder = self._plays_and_hangs()
        holder.terminate()
        self.assertEqual(holder.wait(timeout=8), 143)


class HeadphonesOnly(unittest.TestCase):
    """headphones [on|off|device-on|device-off] [--json] and who else heeds the switch. The output
    device is replaced by the test, the real query is checked by tests.test_headphones."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="headphones"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = self.tmp / "voicemill"
        self.device = {"name": "Box", "uid": "00-00-00-00-00-01:output", "headphones": False}
        for target, name, value in ((claude_speak, "player_lock", lambda: self.dir
                                     / "player.lock"),
                                    (claude_speak, "headphones_read", self._read),
                                    (claude_speak.sys, "platform", "darwin")):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def _read(self):
        if self.device is None:
            return None
        return {**self.device, "headphones": self.device["headphones"]
                or self.c._headphones_confirmed(self.device["uid"])}

    def _call(self, *arguments: str) -> tuple[int, dict]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.headphones_command([*arguments, "--json"])
            except SystemExit as e:
                rc = e.code
        return rc, json.loads(out.getvalue() or "{}")

    def test_on_off_and_read(self):
        off = {"headphones": False, "device": "Box", "present": False, "confirmed": False}
        self.assertEqual(self._call(), (0, off))
        self.assertEqual(self._call("on"), (0, {**off, "headphones": True}))
        self.assertTrue((self.dir / "headphones-only").exists())
        self.device = None
        self.assertEqual(self._call("off"), (0, {**off, "device": "", "present": None}))
        self.assertFalse((self.dir / "headphones-only").exists())
        self.assertEqual(self._call("loud"), (2, {}))

    def test_confirm_a_device_and_forget_it(self):
        file = self.dir / self.c.HEADPHONES_DEVICES
        self.dir.mkdir()
        self.c._replace(file, b"others\n")
        for _ in range(2):  # confirmed twice it stands there only once
            rc, state = self._call("device-on")
            self.assertEqual((rc, state["present"], state["confirmed"]), (0, True, True))
        self.assertEqual(file.read_text(encoding="utf-8"),
                         "others\n00-00-00-00-00-01:output\n")
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self._call("device-off")[1]["present"], False)
        self.assertEqual(file.read_text(encoding="utf-8"), "others\n")
        self.device = None
        with self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call("device-on"), (1, {}))

    def test_only_on_macos(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call("on")[0], 1)
        self.assertFalse((self.dir / "headphones-only").exists())

    def test_same_names_as_headphones_py(self):
        sys.path.insert(0, str(SCRIPT.parents[2] / "tools"))
        import headphones
        self.assertEqual(self.c.HEADPHONES_DEVICES, headphones.DEVICES)
        self.assertIn("def is_headphones", self.c.HEADPHONES_PY)

    def test_replay_history_and_missed_say_why(self):
        self.assertIsNone(self.c.headphones_missing())
        self._call("on")
        (self.dir / "last.pcm").write_bytes(b"PCM")
        entry = {"text": "Hello.", "voice": "colleague"}
        with mock.patch.object(self.c, "service_paused", return_value=False), \
                mock.patch.object(self.c, "player_command", return_value=["cat"]), \
                mock.patch.dict(os.environ), \
                mock.patch.object(self.c.subprocess, "Popen", side_effect=AssertionError), \
                mock.patch.object(self.c, "render", side_effect=AssertionError), \
                self.assertLogs("claude_speak", "ERROR") as logged:
            self.assertEqual((self.c.replay(), self.c.history_play(entry)), (1, 1))
            rc, sentence = self.c.missed_start()
        self.assertEqual(sum("Box" in z for z in logged.output), 2)
        self.assertEqual((rc, "Box" in sentence), (1, True))
        self.device["headphones"] = True
        self.assertIsNone(self.c.headphones_missing())

    def test_check(self):
        new = {"state": "ready", "headphones": {}}
        module = mock.Mock()
        module.soundsource_running.return_value = False
        with mock.patch.object(self.c, "duck_module", return_value=module):
            text, problem, notice = hook_setup()._headphones_check(new)
            self.assertIn("device-on", text)
            self.assertEqual((problem, notice), (False, True))
            self.assertIn("older", hook_setup()._headphones_check({"state": "ready"})[0])
            self.device["headphones"] = True
            self.assertEqual(hook_setup()._headphones_check(new), ("on, Box", False, False))
            self.assertEqual(hook_setup()._headphones_check({"state": "off"})[1:], (False, False))
            module.soundsource_running.return_value = True
            self.assertIn("SoundSource", hook_setup()._headphones_check(new)[0])
            self.device = None
            self.assertEqual(hook_setup()._headphones_check(new)[1:], (False, True))
        with mock.patch.object(self.c, "HEADPHONES_PY", ""):
            self.assertTrue(hook_setup()._headphones_check(new)[1])


class Microphone(unittest.TestCase):
    """microphone [on|off] [--json]: the switch of the pause while the microphone is busy next
    to player.lock, the list of exceptions only from the settings file and the line in check."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="microphone"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.file = self.tmp / "voicemill" / "microphone"
        for name, value in (("player_lock", self.tmp / "voicemill" / "player.lock"),
                            ("config_path", self.tmp / "speak.conf")):
            patch = mock.patch.object(claude_speak, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)

    def _call(self, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = self.c.microphone_command(list(arguments))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def test_on_off_and_read(self):
        with mock.patch.object(self.c, "microphone_possible", return_value=True):
            self.assertEqual(self._call("--json"), (0, '{"microphone": false}\n'))
            self.assertEqual(self._call("on", "--json"), (0, '{"microphone": true}\n'))
            self.assertTrue(self.file.exists())
            self.assertEqual(self._call(), (0, "Pause while the microphone is busy on\n"))
            self.assertEqual(self._call("off"), (0, "Pause while the microphone is busy off\n"))
        self.assertFalse(self.file.exists())

    def test_on_refuses_where_the_query_does_not_work(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call("on", "--json"), (1, ""))
        self.assertFalse(self.file.exists())
        self.assertEqual(self._call("loud"), (2, ""))

    def test_possible_only_on_macos(self):
        # On macOS this really asks microphone.py (macOS from 14.2), otherwise False; no skip
        self.assertEqual(self.c.microphone_possible(), sys.platform == "darwin")

    def test_exceptions_apply_only_from_the_file(self):
        settings = {"env": {self.c.MICROPHONE_IGNORE: "zoom.us"}}
        with mock.patch.object(self.c, "settings_read", return_value=(settings, b"")), \
                mock.patch("sys.stdout", io.StringIO()) as out:
            rc = hook_setup().config_set([f"{self.c.MICROPHONE_IGNORE}=com.apple.VoiceMemos rec",
                                    "--json"])
        self.assertEqual(rc, 0)
        result = json.loads(out.getvalue())
        self.assertEqual((result["overridden"], result["effective"]),
                         ([], "com.apple.VoiceMemos rec"))

    def _line(self, target: str = "", status: dict | None = None, run=None):
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "core_python", return_value=Path("/core/python3")), \
                mock.patch.object(self.c, "_run", side_effect=run or AssertionError):
            return hook_setup()._microphone_check(target, status)

    def test_check_with_running_service(self):
        ready = {"ok": True, "state": "ready"}
        free = {"on": True, "query": "ok", "busy": [], "since_s": None}
        self.assertEqual(self._line(status={**ready, "microphone": free}),
                         ("Pause on, microphone free", False, False))
        text, problem, notice = self._line(status={**ready, "microphone": {
            **free, "busy": ["zoom.us"], "since_s": 42}})
        self.assertIn("paused for 42 s: in use by zoom.us", text)
        self.assertIn(self.c.MICROPHONE_IGNORE, text)
        self.assertEqual((problem, notice), (False, True))
        self.assertEqual(self._line(status={**ready, "microphone": {**free, "query": "missing"}})
                         [1:], (True, False))
        self.assertIn("does not know it yet", self._line(status=ready)[0])

    def test_check_without_service_asks_microphone_py(self):
        calls = []

        def run(command, deadline):
            calls.append(command)
            return 0, json.dumps({"available": True, "busy": [
                {"pid": 1, "bundle": "us.zoom.xos", "name": "zoom.us", "display": "zoom.us"}]}), ""

        text, _, notice = self._line(status={"ok": True, "state": "off"}, run=run)
        self.assertEqual((calls[0][:3], calls[0][-1]),
                         (["/core/python3", "-I", "-B"], "--ignore="))
        self.assertIn("in use by zoom.us (us.zoom.xos)", text)
        self.assertTrue(notice)

    def test_app_names_the_same_file(self):
        import re
        identity = (SCRIPT.parent.parent.parent / "app" / "Sources" / "voicemill"
                    / "Identity.swift").read_text(encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual(values.get("microphoneFile"), self.c.MICROPHONE)

    def test_check_where_it_does_not_work(self):
        self.assertIn("does not work here", self._line(target="mac")[0])
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIn("only on macOS", hook_setup()._microphone_check("", None)[0])


class Shortcuts:
    """Stands for `shortcuts` together with SoundSource: list and run of "read" and "set" of
    the shortcuts from duck.py. No test starts a real `shortcuts`."""

    def __init__(self, module, sources=None, present=True):
        self.module = module
        self.sources = dict(sources or {})
        self.present = present

    def __call__(self, argv, payload, deadline):
        if argv[:2] == ["shortcuts", "list"]:
            return 0, (f"{self.module.SHORTCUT_READ} (L)\n{self.module.SHORTCUT_SET} (S)\n"
                       if self.present else "")
        if argv[:2] == ["shortcuts", "run"] and argv[2] == "L":
            target = Path(argv[argv.index("-o") + 1])
            target.write_text(self.module.HEADER_LINE + "\n" + "".join(
                f"{n}\t{v}\n" for n, v in self.sources.items()), encoding="utf-8")
            return 0, ""
        if argv[:2] == ["shortcuts", "run"] and argv[2] == "S":
            for name, value in json.loads(payload).items():
                name = name.replace(self.module.DOT, ".")
                if name in self.sources:
                    self.sources[name] = value
            return 1, ""
        raise AssertionError(f"unexpected call {argv}")


class Duck(unittest.TestCase):
    """duck [on|off|watch|shortcuts] and duck-level [PERCENT]: switch and level next to
    player.lock, restoring through SoundSource, the lines in check and the names that the app
    and duck.py name as well."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="duck"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = self.tmp / "voicemill"
        patch = mock.patch.object(claude_speak, "player_lock",
                                  return_value=self.dir / "player.lock")
        patch.start()
        self.addCleanup(patch.stop)

    def _call(self, command, *arguments: str) -> tuple[int, str]:
        out = io.StringIO()
        with mock.patch("sys.stdout", out), mock.patch("sys.stderr", io.StringIO()):
            try:
                rc = command(list(arguments))
            except SystemExit as e:
                rc = e.code
        return rc, out.getvalue()

    def test_on_off_and_read(self):
        command = self.c.duck_command
        with mock.patch.object(self.c.sys, "platform", "darwin"):
            self.assertEqual(self._call(command, "--json"), (0, '{"duck": false}\n'))
            self.assertEqual(self._call(command, "on", "--json"), (0, '{"duck": true}\n'))
            self.assertTrue((self.dir / "duck").exists())
            self.assertEqual(self._call(command), (0, "Duck other sounds on\n"))
            self.assertEqual(self._call(command, "off"), (0, "Duck other sounds off\n"))
        self.assertFalse((self.dir / "duck").exists())
        self.assertEqual(self._call(command, "unmute"), (2, ""))

    def test_only_on_macos(self):
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call(self.c.duck_command, "on"), (1, ""))
            self.assertEqual(self._call(self.c.duck_command, "watch"), (1, ""))
        self.assertFalse((self.dir / "duck").exists())
        # off clears away everywhere
        self.assertEqual(self._call(self.c.duck_command, "off", "--json"),
                         (0, '{"duck": false}\n'))

    def test_level_set_and_read(self):
        command = self.c.duck_level_command
        self.assertEqual(self._call(command, "--json"), (0, '{"duck_level": 50}\n'))
        self.assertEqual(self._call(command, "30%", "--json"), (0, '{"duck_level": 30}\n'))
        self.assertEqual((self.dir / "duck-level").read_text(), "30\n")
        self.assertEqual(self._call(command, "0"), (0, "Other sounds while speaking at 0 %\n"))
        for invalid in ("101", "-1", "much"):
            self.assertEqual(self._call(command, invalid)[0], 2)
        (self.dir / "duck-level").write_text("broken\n")
        self.assertEqual(self.c.duck_level_read(), self.c.DUCK_LEVEL_DEFAULT)

    def test_same_reading_as_duck_py(self):
        module = self.c.duck_module()
        self.dir.mkdir(parents=True)
        for content in ("", "75\n", "300\n", "x\n", " 12 \n"):
            (self.dir / "duck-level").write_text(content)
            self.assertEqual(self.c.duck_level_read(), module.level_read(self.dir), content)
        self.assertEqual((self.c.DUCK, self.c.DUCK_LEVEL, self.c.DUCK_LEVEL_DEFAULT),
                         (module.SWITCH, module.LEVEL, module.LEVEL_DEFAULT))

    def test_check(self):
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIn("only on macOS", hook_setup()._duck_check())
        module = self.c.duck_module()
        real = module.Shortcuts
        # live: switch for live activities of Shortcuts, False off, True on, None missing
        for watch, soundsource, present, on, live, expected in (
                (False, False, False, True, False, "no watch runs"),
                (True, False, False, True, False, "at 50 %; the Mac app ducks"),
                (True, True, False, True, False, "the shortcuts for it are missing"),
                (True, True, True, True, False, "the Mac app ducks through SoundSource"),
                (True, True, True, False, False, "SoundSource rests in this version"),
                (True, True, True, True, True, "as long as live activities for Shortcuts are "
                 "on, because then every call of a shortcut takes memory in a system process "
                 "that macOS does not free. Remedy: in System Settings under Menu Bar > Live "
                 "Activities turn off the switch for Shortcuts"),
                (True, True, True, True, None, "because there is no switch for live activities "
                 "of Shortcuts on this Mac"),
                (True, False, False, False, True, "at 50 %; the Mac app ducks")):
            fake = Shortcuts(module, present=present)
            with mock.patch.object(self.c.sys, "platform", "darwin"), \
                    mock.patch.object(self.c, "duck_module", return_value=module), \
                    mock.patch.object(module, "lock_check", return_value=(watch, "")), \
                    mock.patch.object(module, "soundsource_running", return_value=soundsource), \
                    mock.patch.object(module, "SOUNDSOURCE_DUCKS", on), \
                    mock.patch.object(module, "live_activities", return_value=live), \
                    mock.patch.object(module, "Shortcuts", lambda a=fake: real(a)):
                self.assertIn(expected, hook_setup()._duck_check())

    def with_backup(self, module):
        self.dir.mkdir(parents=True, exist_ok=True)
        module.backup_write(self.dir, {"since": 1_000_000, "ducked": {
            "Safari": {"normal": 100, "target": 25}}})

    def test_off_restores_when_no_watch_runs(self):
        module = self.c.duck_module()
        real = module.Shortcuts
        for watch, soundsource, expected in ((True, True, 25), (False, False, 25),
                                             (False, True, 100)):
            self.with_backup(module)
            fake = Shortcuts(module, {"Safari": 25})
            with mock.patch.object(self.c.sys, "platform", "darwin"), \
                    mock.patch.object(self.c, "duck_module", return_value=module), \
                    mock.patch.object(module, "lock_check", return_value=(watch, "")), \
                    mock.patch.object(module, "soundsource_running", return_value=soundsource), \
                    mock.patch.object(module, "Shortcuts", lambda a=fake: real(a)):
                self.assertEqual(self._call(self.c.duck_command, "off", "--json"),
                                 (0, '{"duck": false}\n'))
            self.assertEqual(fake.sources["Safari"], expected, (watch, soundsource))
        self.assertFalse((self.dir / module.BACKUP).exists())

    def test_shortcuts(self):
        module = self.c.duck_module()
        # While the ducking through SoundSource rests, the command sets up nothing
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "duck_module", return_value=module), \
                mock.patch.object(module, "SOUNDSOURCE_DUCKS", False), \
                mock.patch.object(module, "setup", side_effect=AssertionError):
            rc, out = self._call(self.c.duck_command, "shortcuts", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("rests in this version", json.loads(out)["message"])
        # Live activities for Shortcuts on (the default): nothing either, with the way to the switch
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "duck_module", return_value=module), \
                mock.patch.object(module, "live_activities", return_value=True), \
                mock.patch.object(module, "setup", side_effect=AssertionError):
            rc, out = self._call(self.c.duck_command, "shortcuts", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("Menu Bar > Live Activities", json.loads(out)["message"])
        module.live_activities = lambda: False
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "duck_module", return_value=module), \
                mock.patch.object(module, "soundsource_running", return_value=False):
            rc, out = self._call(self.c.duck_command, "shortcuts", "--json")
        self.assertEqual(rc, 1)
        self.assertIn("SoundSource is not running", json.loads(out)["message"])
        calls = []

        def setup(kb, dir, report):
            calls.append(dir)
            return True, "set up"

        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "duck_module", return_value=module), \
                mock.patch.object(module, "soundsource_running", return_value=True), \
                mock.patch.object(module, "setup", setup), \
                mock.patch.dict(os.environ, {"SPEECH_SERVICE_SOCKET": str(self.tmp / "d.sock")}):
            self.assertEqual(self._call(self.c.duck_command, "shortcuts", "--json"),
                             (0, '{"shortcuts": true, "message": "set up"}\n'))
        self.assertEqual(calls, [self.tmp / "shortcuts"])
        with mock.patch.object(self.c.sys, "platform", "linux"), \
                self.assertLogs("claude_speak", "ERROR"):
            self.assertEqual(self._call(self.c.duck_command, "shortcuts"), (1, ""))

    def test_backup_in_check_also_without_switch(self):
        module = self.c.duck_module()
        with mock.patch.object(self.c.sys, "platform", "darwin"), \
                mock.patch.object(self.c, "duck_module", return_value=module):
            self.assertIsNone(hook_setup()._soundsource_check())
            self.with_backup(module)
            self.assertIn("ducked in SoundSource", hook_setup()._soundsource_check())
        with mock.patch.object(self.c.sys, "platform", "linux"):
            self.assertIsNone(hook_setup()._soundsource_check())

    def test_app_names_the_same_files(self):
        import re
        identity = (SCRIPT.parent.parent.parent / "app" / "Sources" / "voicemill"
                    / "Identity.swift").read_text(encoding="utf-8")
        values = dict(re.findall(r'static let (\w+) = "([^"]*)"', identity))
        self.assertEqual((values.get("duckFile"), values.get("duckLevelFile")),
                         (self.c.DUCK, self.c.DUCK_LEVEL))
        default = re.search(r"static let duckLevelDefault = (\d+)", identity)
        self.assertEqual(int(default.group(1)), self.c.DUCK_LEVEL_DEFAULT)


class ProjectMute(unittest.TestCase):
    """Projects muted for a while: file, mark SPEAK_PROJECT, check in the stop branch,
    subcommands and prompt hook. A fake speak.sh records the mark and its arguments, a fake
    ssh as well."""

    def setUp(self):
        import claude_speak
        self.c = claude_speak
        self.tmp = Path(tempfile.mkdtemp(prefix="project"))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log_file = self.tmp / "call.txt"
        (self.tmp / "speak.sh").write_text(
            f'printf "%s|%s\\n" "${{SPEAK_PROJECT-}}" "$*" > "{self.log_file}"\n'
            f'cat >> "{self.log_file}"\n', encoding="utf-8")
        self.ssh = self.tmp / "ssh.txt"
        self._ssh('printf "%s\\n" "$*" >> "$SSH_LOG"; echo "Sentence from there"')
        self.file = self.tmp / ".cache" / "voicemill" / "muted-projects"
        patcher = mock.patch.dict(os.environ, {"HOME": str(self.tmp)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ssh(self, body: str) -> None:
        ssh = self.bin / "ssh"
        ssh.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
        ssh.chmod(0o755)

    def _env(self, env: dict | None = None) -> dict:
        return {"VOICEMILL_DIR": str(self.tmp), "PATH": f"{self.bin}:/usr/bin:/bin",
                "HOME": str(self.tmp), "XDG_RUNTIME_DIR": str(self.tmp / "run"),
                "SSH_LOG": str(self.ssh), **(env or {})}

    def _hook(self, event: str, payload: dict | None = None, *arguments: str,
              env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), event, *arguments],
                              input=json.dumps(payload or {}), text=True, capture_output=True,
                              env=self._env(env), timeout=30)

    def _call(self) -> str:
        return (without_id(self.log_file.read_text(encoding="utf-8"))
                if self.log_file.exists() else "")

    def _stop(self, dir: str, text: str = "<!-- speak: Hello. -->",
              env: dict | None = None) -> str:
        self.log_file.unlink(missing_ok=True)
        run = self._hook("stop", {"session_id": "abc", "cwd": f"/x/{dir}",
                                  "last_assistant_message": text}, env=env)
        self.assertEqual(run.returncode, 0, run.stderr)
        return self._call()

    def _history(self) -> list[dict]:
        return self.c.history_read()

    def test_key_for_directory_and_announcement(self):
        for name in ("dta-agent", "Dta agent", "DTA_Agent", "dta.agent", " dta  agent "):
            self.assertEqual(self.c.project_key(name), "dta agent", name)
        self.assertEqual(self.c.project_key("a--b"), self.c.project_key("A b"))
        # The same rule in the speech service; without numpy the import is missing, then the
        # comparison with announcement() is enough, from which foreign names come
        self.assertEqual(self.c.project_key(announcement({"cwd": "/x/dta-agent"})[5:-1]),
                         "dta agent")

    def test_switch_read_and_deadline(self):
        now = time.time()
        self.assertEqual(self.c.muted_projects_read(), {})
        self.c.project_mute_set("Dta agent", int(now) + 600)
        self.c.project_mute_set("notes", int(now) + 60)
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.c.project_muted_until("dta-agent"), int(now) + 600)
        self.assertIsNone(self.c.project_muted_until("other"))
        self.assertIsNone(self.c.project_muted_until(""))
        # After the deadline it plays again; the next write clears the line away
        self.assertIsNone(self.c.project_muted_until("notes", now + 61))
        self.c.project_mute_set("notes", None)
        self.assertNotIn("notes", self.file.read_text(encoding="utf-8"))
        # A broken line drops out, the rest applies
        with open(self.file, "a", encoding="utf-8") as f:
            f.write("tomorrow\tbroken\n\twithout deadline\n123\n")
        self.assertEqual(list(self.c.muted_projects_read()), ["dta agent"])
        self.c.project_mute_set(None, None)
        self.assertFalse(self.file.exists())

    def test_unreadable_file_means_nothing_muted(self):
        self.file.mkdir(parents=True)
        self.assertEqual(self.c.muted_projects_read(), {})
        with self.assertRaises(OSError):
            self.c.muted_projects_read(strict=True)
        with self.assertRaises(OSError):
            self.c.project_mute_set("notes", int(time.time()) + 60)

    def test_simultaneous_writers_lose_no_line(self):
        runs = [subprocess.Popen([sys.executable, str(SCRIPT), "project-mute", f"p{i}", "30m"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=self._env()) for i in range(8)]
        self.assertEqual([p.wait(timeout=30) for p in runs], [0] * 8)
        self.assertEqual(sorted(self.c.muted_projects_read()), [f"p{i}" for i in range(8)])

    def test_stop_stays_silent_in_a_muted_project_and_notes_the_marker(self):
        self.c.project_mute_set("notes", int(time.time()) + 600)
        self.assertEqual(self._stop("notes"), "")
        entry = self._history()[0]
        self.assertEqual((entry["text"], entry["silent"], entry["project"]),
                         ("Hello.", "project", "notes"))
        # With the whole answer, so that it can be heard later
        self.assertEqual(entry["reply"], "<!-- speak: Hello. -->")
        # /speak full in this project would write an answer that nobody hears
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                                    "prompt": "/speak full"})
        self.assertIn("this project is muted until", json.loads(run.stdout)["reason"])
        # Without a marker no fallback sentence plays either, and nothing goes into the history
        self.assertEqual(self._stop("notes", "Only text."), "")
        # A marker suspected of credentials stays out of the history as otherwise
        self.assertEqual(self._stop("notes", "<!-- speak: Password: Summer2026! -->"), "")
        self.assertEqual(len(self._history()), 1)
        # Another project plays and carries its mark; --supersede carries the start of the hook
        front, _, back = self._stop("others").partition(" --supersede ")
        ms, _, back = back.partition(" ")
        self.assertTrue(ms.isdigit())
        self.assertEqual(f"{front} {back}", "others|-v colleague -t 1.0 --louder 8 --source abc "
                         "--announce From Others. -\nHello.")

    def test_questions_never_carry_the_mark(self):
        # Not even if Claude Code passes on a value from settings.json
        self.c.project_mute_set("notes", int(time.time()) + 600)
        transcript = self.tmp / "t.jsonl"
        transcript.write_text(json.dumps(START) + "\n", encoding="utf-8")
        inherited = {"SPEAK_PROJECT": "notes"}
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            for session in ("abc", "xyz"):
                self.c.mode_write(session, "on")
        run = self._hook("question", {"session_id": "abc", "cwd": "/x/notes",
                                      "tool_name": "AskUserQuestion", "tool_input": COLOR},
                         env=inherited)
        self.assertEqual(run.returncode, 0)
        self.assertTrue(self._call().startswith("|"), self._call())
        self.assertIn("Which color?", self._call())
        self.log_file.unlink()
        run = self._hook("abort", {"session_id": "abc", "cwd": "/x/notes",
                                   "error": "server_error", "last_assistant_message": "x"},
                         env=inherited)
        self.assertEqual(run.returncode, 0)
        self.assertTrue(self._call().startswith("|"), self._call())
        self.log_file.unlink()
        # Own session: after the question above the notice in abc would stay silent (announced/)
        run = self._hook("notification", {"session_id": "xyz", "cwd": "/x/notes",
                                          "notification_type": "permission_prompt",
                                          "message": "Claude needs your permission",
                                          "transcript_path": str(transcript)}, env=inherited)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(self._call(), "|-v colleague -t 1.0 --louder 8 --source xyz --announce "
                         "From Notes. --priority --fixed Claude is waiting for your approval. -\n"
                         "Claude is waiting for your approval.")

    def test_remote_mode_sends_the_mark_as_env(self):
        # Path over play and ssh; nothing checks here, the file lies on the computer there
        self.c.project_mute_set("notes", int(time.time()) + 600)
        self._ssh('printf "%s\\n" "$*" >> "$SSH_LOG"; cat >/dev/null; printf PCM')
        sound = self.tmp / "sound.raw"
        env = {"SPEAK_REMOTE": "mac", "SPEAK_PLAYER": f"/bin/sh -c 'cat > {sound}'"}
        self._stop("notes", env=env)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not (sound.exists() and sound.stat().st_size):
            time.sleep(0.05)
        call = self.ssh.read_text(encoding="utf-8")
        self.assertIn("env SPEAK_PROJECT=notes ", call)
        self.assertTrue(call.rstrip().endswith("--deliver -"), call)
        # Without a mark no env: stop and status stay as they were
        command = self.c.remote_command("mac", ["--stop"])
        self.assertNotIn("env", command[-1])

    def test_muted_rc_notes_the_history(self):
        entry_id = self.c.history_note({"session_id": "abc"}, "Hello.", "colleague", "notes")
        with mock.patch.object(self.c, "invoke", return_value=self.c.MUTED_PROJECT_RC), \
                mock.patch.object(self.c, "devices", return_value=[]), \
                mock.patch.object(self.c, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            self.assertEqual(self.c.render("Hello.", "colleague", "abc", entry_id=entry_id), 0)
        self.assertEqual(self._history()[0]["silent"], "project")
        entry_id = self.c.history_note({"session_id": "abc"}, "Two.", "colleague", "notes")
        with mock.patch.object(self.c, "invoke", return_value=self.c.MUTED_PROJECT_RC), \
                mock.patch.object(self.c, "devices", return_value=["here"]), \
                mock.patch.object(self.c, "choose_device", return_value="here"), \
                mock.patch.object(self.c, "state_dir", return_value=self.tmp), \
                mock.patch.object(self.c, "muted_since", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SPEAK_REMOTE", None)
            self.assertEqual(self.c.play({"args": ["-v", "colleague"], "text": "Two.",
                                          "source": "abc", "entry_id": entry_id}), 0)
        self.assertEqual(self._history()[0]["silent"], "project")

    def test_muted_rc_over_deliver_notes_the_history(self):
        # Even if the player fails on the empty input
        self._ssh('cat >/dev/null; echo "Project notes is muted" >&2; exit 76')
        for player in ("cat >/dev/null", "cat >/dev/null; exit 1"):
            entry_id = self.c.history_note({"session_id": "abc"}, "Hello.", "colleague",
                                           "notes")
            env = {"SPEAK_REMOTE": "mac", "SPEAK_PLAYER": f"/bin/sh -c '{player}'",
                   "PATH": f"{self.bin}:/usr/bin:/bin"}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(self.c, "state_dir", return_value=self.tmp):
                self.assertEqual(self.c.play({"args": ["-v", "colleague"], "text": "Hello.",
                                              "source": "abc", "entry_id": entry_id}), 0)
            self.assertEqual(self._history()[0]["silent"], "project", player)

    def test_prompt_switches_the_project_of_the_session(self):
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                                    "prompt": "/speak mute project 30m"})
        reply = json.loads(run.stdout)
        self.assertEqual(reply["decision"], "block")
        self.assertIn("notes muted until", reply["reason"])
        until = self.c.project_muted_until("notes")
        self.assertAlmostEqual(until, time.time() + 1800, delta=60)
        self.assertFalse(self.tmp.joinpath(".cache", "voicemill", "mute").exists())
        # Without a duration one hour, a duration not understood with a notice
        self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                              "prompt": "/speak mute project"})
        self.assertAlmostEqual(self.c.project_muted_until("notes"), time.time() + 3600, delta=60)
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                                    "prompt": "/speak mute project please"})
        self.assertIn("the duration \"please\"", json.loads(run.stdout)["reason"])
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                                    "prompt": "/speak unmute project"})
        self.assertIn("notes unmuted again", json.loads(run.stdout)["reason"])
        self.assertIsNone(self.c.project_muted_until("notes"))

    def test_other_name_also_applies_when_muting(self):
        env = {"SPEAK_NAMES": ".claude=Control"}
        self.assertTrue(self._stop(".claude", env=env).startswith("Control|"))
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/.claude",
                                    "prompt": "/speak mute project 30m"}, env=env)
        self.assertIn("Control muted until", json.loads(run.stdout)["reason"])
        self.assertEqual(self._stop(".claude", env=env), "")

    def test_prompt_in_remote_mode_switches_there(self):
        run = self._hook("prompt", {"session_id": "abc", "cwd": "/x/notes",
                                    "prompt": "/speak mute project 30m"},
                         env={"SPEAK_REMOTE": "mac"})
        self.assertEqual(json.loads(run.stdout)["reason"], "Sentence from there")
        call = self.ssh.read_text(encoding="utf-8")
        self.assertIn("--project-mute notes ", call)
        self.assertFalse(self.file.exists())

    def test_projects_list(self):
        now = time.time()
        for name in ("old", "notes", "dta-agent", "Dta agent"):
            self.c.history_note({"session_id": "abc"}, "x", "colleague", name)
        old = self._history()[-1]
        path = self.tmp / ".cache" / "voicemill" / "history" / f"{old['id']}.json"
        entry = json.loads(path.read_text(encoding="utf-8"))
        entry["time"] = now - self.c.PROJECTS_PERIOD - 10
        path.write_text(json.dumps(entry), encoding="utf-8")
        self.c.project_mute_set("remote", int(now) + 600)
        listing = self.c.projects_list()
        # Names as in the announcement, whether directory name or name of another device
        self.assertEqual([(p["name"], p["muted_until"]) for p in listing["projects"]],
                         [("Dta agent", None), ("Notes", None), ("Remote", int(now) + 600)])
        last = [p["last"] for p in listing["projects"]]
        self.assertIsNone(last[2])
        self.assertTrue(all(abs(t - now) < 60 for t in last[:2]), last)
        self.assertEqual(listing["more"], 0)
        with mock.patch.object(self.c, "PROJECTS_MAX", 1):
            self.assertEqual(self.c.projects_list()["more"], 1)
            # A muted project beyond the limit still stands there and does not count
            self.c.project_mute_set("notes", int(now) + 600)
            listing = self.c.projects_list()
            self.assertIn("Notes", [p["name"] for p in listing["projects"]])
            self.assertEqual(listing["more"], 0)

    def test_all_unmute_clears_away_an_unreadable_file(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text("123\tnotes\n", encoding="utf-8")
        self.file.chmod(0)
        try:
            if os.access(self.file, os.R_OK):
                self.skipTest("root reads every file")
            with self.assertRaises(OSError):
                self.c.project_mute_set("x", int(time.time()) + 60)
            self.c.project_mute_set(None, None)
            self.assertFalse(self.file.exists())
        finally:
            if self.file.exists():
                self.file.chmod(0o600)

    def test_error_from_there_with_reason(self):
        remote = {"SPEAK_REMOTE": "mac"}
        self._ssh("echo '{\"ok\": false, \"error\": \"History not readable: broken\"}'; exit 1")
        run = self._hook("projects", None, "--json", env=remote)
        self.assertEqual(json.loads(run.stdout)["error"], "History not readable: broken")
        self._ssh("echo '17:31:02 Projects not writable: full' >&2; exit 1")
        run = self._hook("project-unmute", None, "notes", env=remote)
        self.assertIn("Conversation mode: Projects not writable: full.", run.stderr)

    def test_subcommands(self):
        run = self._hook("project-mute", None, "Dta agent", "30m")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Dta agent muted until", run.stdout)
        self.assertIsNotNone(self.c.project_muted_until("dta-agent"))
        for arguments in (["notes"], ["notes", "please"], []):
            self.assertEqual(self._hook("project-mute", None, *arguments).returncode, 2,
                             arguments)
        run = self._hook("projects", None, "--json")
        self.assertEqual(json.loads(run.stdout)["projects"][0]["name"], "Dta agent")
        self.assertEqual(self._hook("project-unmute", None, "dta-agent").returncode, 0)
        self.assertIsNone(self.c.project_muted_until("Dta agent"))
        self.assertEqual(self._hook("project-unmute", None, "--all").returncode, 0)
        self.assertEqual(self._hook("project-unmute").returncode, 2)

    def test_subcommands_in_remote_mode(self):
        remote = {"SPEAK_REMOTE": "mac"}
        self._ssh('printf "%s\\n" "$*" >> "$SSH_LOG"; '
                  'echo \'{"ok": true, "projects": [], "more": 0}\'')
        run = self._hook("projects", None, "--json", env=remote)
        self.assertEqual(json.loads(run.stdout), {"ok": True, "projects": [], "more": 0})
        self.assertTrue(self.ssh.read_text(encoding="utf-8").rstrip().endswith("--projects"))
        # Not reached, an older version there and empty output are errors
        for body, message in (("exit 255", "not reached"),
                              ("echo 'error: unrecognized arguments: --projects' >&2; exit 2",
                               "not know muted projects yet"),
                              ("exit 0", "without output")):
            self._ssh(body)
            run = self._hook("project-mute", None, "notes", "30m", env=remote)
            self.assertEqual(run.returncode, 1, body)
            self.assertIn(message, run.stderr, body)
            run = self._hook("projects", None, "--json", env=remote)
            self.assertEqual((run.returncode, json.loads(run.stdout)["ok"]), (1, False), body)

    def test_check_names_muted_projects(self):
        self.c.project_mute_set("notes", int(time.time()) + 600)
        run = self._hook("check", None, "--json")
        texts = [line["text"] for line in json.loads(run.stdout)["lines"]]
        self.assertTrue(any(t.startswith("Project notes until") for t in texts), texts)
        self.file.unlink()
        self.file.mkdir()
        run = self._hook("check", None, "--json")
        texts = [line["text"] for line in json.loads(run.stdout)["lines"]
                 if line["level"] == "error"]
        self.assertTrue(any("muted-projects not readable" in t for t in texts), texts)


class Solo(unittest.TestCase):
    """Solo: file, shared deadline, mark SPEAK_ORIGIN for every announcement, check in speak_out,
    subcommands, prompt hook and history. Helpers as in ProjectMute, without its tests; the fake
    speak.sh records both marks."""

    _ssh = ProjectMute._ssh
    _env = ProjectMute._env
    _hook = ProjectMute._hook
    _call = ProjectMute._call
    _stop = ProjectMute._stop
    _history = ProjectMute._history
    tearDown = ProjectMute.tearDown

    def setUp(self):
        ProjectMute.setUp(self)
        (self.tmp / "speak.sh").write_text(
            f'printf "%s,%s|%s\\n" "${{SPEAK_PROJECT-}}" "${{SPEAK_ORIGIN-}}" "$*" '
            f'> "{self.log_file}"\n'
            f'cat >> "{self.log_file}"\n', encoding="utf-8")
        self.solo = self.tmp / ".cache" / "voicemill" / "solo-projects"
        with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")}):
            for session in ("abc", "xyz"):
                self.c.mode_write(session, "on")
        # Without the project of the session in which the tests run, and without a device choice
        # that an earlier test of the suite leaves in the environment
        patcher = mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(self.tmp / "run")})
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("CLAUDE_PROJECT_DIR", "SPEAK_REMOTE", "SPEAK_ORIGIN",
                     "SPEAK_PROJECT", "SPEAK_MUTE_DURATION", "SPEAK_DEVICES"):
            os.environ.pop(name, None)

    def _prompt(self, dir: str, prompt: str, env: dict | None = None) -> str:
        run = self._hook("prompt", {"session_id": "abc", "cwd": f"/x/{dir}",
                                    "prompt": prompt}, env=env)
        reply = json.loads(run.stdout)
        self.assertEqual(reply["decision"], "block")
        return reply["reason"]

    def test_add_remove_and_shared_deadline(self):
        now = time.time()
        self.assertEqual(self.c.solo_read(), (None, {}))
        until, names = self.c.solo_add("a", int(now) + 1800)
        self.assertEqual((until, names), (int(now) + 1800, ["a"]))
        self.assertEqual(self.solo.stat().st_mode & 0o777, 0o600)
        # Without a duration the running deadline applies, with one a new deadline for all
        self.assertEqual(self.c.solo_add("Dta agent"), (int(now) + 1800, ["a", "Dta agent"]))
        self.assertEqual(self.c.solo_add("c", int(now) + 600)[0], int(now) + 600)
        lines = self.solo.read_text(encoding="utf-8").splitlines()
        self.assertEqual({x.split("\t")[0] for x in lines}, {str(int(now) + 600)})
        self.assertEqual(self.c.solo_read()[1],
                         {"a": "a", "dta agent": "Dta agent", "c": "c"})
        # Remove, with the last one solo ends
        self.assertEqual(self.c.solo_remove("dta-agent")[1], ["a", "c"])
        self.c.solo_remove("a")
        self.assertEqual(self.c.solo_remove("c"), (None, []))
        self.assertFalse(self.solo.exists())
        # Without a duration and without running solo the default deadline
        until = self.c.solo_add("a")[0]
        self.assertAlmostEqual(until, now + self.c.PROJECT_MUTE_DEFAULT, delta=60)
        self.c.solo_end()
        self.assertFalse(self.solo.exists())

    def test_reader_takes_the_latest_deadline_and_expired_does_not_apply(self):
        now = int(time.time())
        self.solo.parent.mkdir(parents=True)
        self.solo.write_text(f"{now + 60}\ta\n{now + 900}\tb\nbroken\n", encoding="utf-8")
        self.assertEqual(self.c.solo_read(), (now + 900, {"a": "a", "b": "b"}))
        self.solo.write_text(f"{now - 5}\ta\n", encoding="utf-8")
        self.assertEqual(self.c.solo_read(), (None, {}))
        self.assertFalse(self.c.solo_silences("b"))
        # An expired solo begins anew when a project is added, without the old line
        self.assertEqual(self.c.solo_add("b")[1], ["b"])

    def test_unreadable_means_no_solo(self):
        self.solo.mkdir(parents=True)
        self.assertEqual(self.c.solo_read(), (None, {}))
        self.assertFalse(self.c.solo_silences("a"))
        with self.assertRaises(OSError):
            self.c.solo_read(strict=True)
        run = self._hook("check", None, "--json")
        texts = [x["text"] for x in json.loads(run.stdout)["lines"] if x["level"] == "error"]
        self.assertTrue(any("solo-projects not readable" in t for t in texts), texts)

    def test_silences_only_with_a_project_outside_the_list(self):
        self.assertFalse(self.c.solo_silences("b"))
        self.c.solo_add("Dta agent", int(time.time()) + 600)
        self.assertFalse(self.c.solo_silences("dta-agent"))
        self.assertTrue(self.c.solo_silences("b"))
        self.assertFalse(self.c.solo_silences(""))

    def test_add_takes_out_of_the_muted_list_and_muted_wins(self):
        deadline = int(time.time()) + 600
        self.c.project_mute_set("a", deadline)
        self.c.solo_add("a", deadline)
        self.assertIsNone(self.c.project_muted_until("a"))
        # If it is muted afterwards, its answer stays silent anyway, with the note of the muted
        # list
        self.c.project_mute_set("a", deadline)
        self.assertEqual(self._stop("a"), "")
        self.assertEqual(self._history()[0]["silent"], "project")

    def test_every_announcement_of_another_project_stays_silent(self):
        self.c.solo_add("a", int(time.time()) + 600)
        self.assertEqual(self._stop("b"), "")
        entry = self._history()[0]
        self.assertEqual((entry["text"], entry["silent"], entry["project"]),
                         ("Hello.", "solo", "b"))
        self.assertEqual(entry["reply"], "<!-- speak: Hello. -->")
        # Question without a marker: the fixed sentence stands in the history, otherwise there
        # would be no trace
        run = self._hook("question", {"session_id": "abc", "cwd": "/x/b",
                                      "tool_name": "AskUserQuestion", "tool_input": COLOR})
        self.assertEqual((run.returncode, self._call()), (0, ""), run.stderr)
        entry = self._history()[0]
        self.assertIn("Which color?", entry["text"])
        self.assertEqual(entry["silent"], "solo")
        run = self._hook("abort", {"session_id": "xyz", "cwd": "/x/b",
                                   "error": "server_error", "last_assistant_message": "x"})
        self.assertEqual((run.returncode, self._call()), (0, ""), run.stderr)
        self.assertEqual(self._history()[0]["silent"], "solo")
        # The project in solo sounds and carries both marks
        call = self._stop("a")
        self.assertTrue(call.startswith("a,a|"), call)
        # Questions carry only the origin
        self.log_file.unlink()
        self._hook("question", {"session_id": "abc", "cwd": "/x/a", "tool_name": "AskUserQuestion",
                                "tool_input": COLOR})
        self.assertTrue(self._call().startswith(",a|"), self._call())

    def test_marker_with_credentials_is_not_in_the_history_as_full_reply_either(self):
        self.c.solo_add("a", int(time.time()) + 600)
        self.assertEqual(self._stop("b", "<!-- speak: Password: Summer2026! -->"), "")
        entry = self._history()[0]
        self.assertEqual((entry["text"], entry["silent"]), (self.c.FALLBACK, "solo"))
        self.assertNotIn("Summer2026", json.dumps(entry))

    def test_interim_sentence_stays_silent_with_an_entry(self):
        self.c.solo_add("a", int(time.time()) + 600)
        with mock.patch.object(self.c, "render") as render:
            self.c.speak_out({"session_id": "abc", "cwd": "/x/b"}, "Let me check.",
                             "Let me check.", interim=123)
        render.assert_not_called()
        entry = self._history()[0]
        self.assertEqual((entry["silent"], entry.get("interim")), ("solo", True))
        self.assertEqual(os.environ.get("SPEAK_ORIGIN"), "b")

    def test_without_a_project_it_sounds(self):
        self.c.solo_add("a", int(time.time()) + 600)
        with mock.patch.object(self.c, "render") as render:
            self.c.speak_out({"session_id": "abc"}, "Hello.", "Hello.")
        render.assert_called_once()
        self.assertNotIn("SPEAK_ORIGIN", os.environ)

    def test_remote_mode_sends_the_origin_and_checks_there(self):
        # Nothing checks here, the file lies on the computer there
        self.c.solo_add("a", int(time.time()) + 600)
        self._ssh('printf "%s\\n" "$*" >> "$SSH_LOG"; cat >/dev/null; printf PCM')
        sound = self.tmp / "sound.raw"
        env = {"SPEAK_REMOTE": "mac", "SPEAK_PLAYER": f"/bin/sh -c 'cat > {sound}'"}
        self._hook("question", {"session_id": "abc", "cwd": "/x/b", "tool_name": "AskUserQuestion",
                                "tool_input": COLOR}, env=env)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not (sound.exists() and sound.stat().st_size):
            time.sleep(0.05)
        call = self.ssh.read_text(encoding="utf-8")
        self.assertIn("env SPEAK_ORIGIN=b ", call)
        self.assertNotIn("SPEAK_PROJECT", call)

    def test_solo_rc_notes_the_history(self):
        entry_id = self.c.history_note({"session_id": "abc"}, "Hello.", "colleague", "b")
        with mock.patch.object(self.c, "invoke", return_value=self.c.SOLO_RC), \
                mock.patch.object(self.c, "devices", return_value=[]), \
                mock.patch.object(self.c, "muted_since", return_value=None):
            self.assertEqual(self.c.render("Hello.", "colleague", "abc", entry_id=entry_id), 0)
        self.assertEqual(self._history()[0]["silent"], "solo")
        entry_id = self.c.history_note({"session_id": "abc"}, "Two.", "colleague", "b")
        with mock.patch.object(self.c, "invoke", return_value=self.c.SOLO_RC), \
                mock.patch.object(self.c, "devices", return_value=["here"]), \
                mock.patch.object(self.c, "choose_device", return_value="here"), \
                mock.patch.object(self.c, "state_dir", return_value=self.tmp), \
                mock.patch.object(self.c, "muted_since", return_value=None):
            self.assertEqual(self.c.play({"args": ["-v", "colleague"], "text": "Two.",
                                          "source": "abc", "entry_id": entry_id}), 0)
        self.assertEqual(self._history()[0]["silent"], "solo")

    def test_solo_rc_over_deliver_notes_the_history(self):
        self._ssh('cat >/dev/null; echo "Project b is not in solo" >&2; exit 77')
        for player in ("cat >/dev/null", "cat >/dev/null; exit 1"):
            entry_id = self.c.history_note({"session_id": "abc"}, "Hello.", "colleague", "b")
            env = {"SPEAK_REMOTE": "mac", "SPEAK_PLAYER": f"/bin/sh -c '{player}'",
                   "PATH": f"{self.bin}:/usr/bin:/bin"}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(self.c, "state_dir", return_value=self.tmp):
                self.assertEqual(self.c.play({"args": ["-v", "colleague"], "text": "Hello.",
                                              "source": "abc", "entry_id": entry_id}), 0)
            self.assertEqual(self._history()[0]["silent"], "solo", player)

    def test_prompt_switches_solo(self):
        sentence = self._prompt("a", "/speak solo 30m")
        self.assertIn("solo for A until", sentence)
        until = self.c.solo_read()[0]
        self.assertAlmostEqual(until, time.time() + 1800, delta=60)
        # Without a duration the deadline stays; a duration not understood counts as none, with a
        # notice
        self.assertIn("solo for A and B", self._prompt("b", "/speak solo"))
        self.assertIn("I did not understand the duration \"please\"",
                      self._prompt("c", "$speak solo please"))
        self.assertEqual(self.c.solo_read()[0], until)
        self.c.solo_remove("c")
        # A silent session says why it stays silent
        for prompt in ("/speak unmute", "/speak unmute project", "/speak full"):
            self.assertIn("Solo applies until", self._prompt("d", prompt), prompt)
        self.assertNotIn("Solo applies", self._prompt("a", "/speak unmute"))
        # solo off ends solo entirely, also from a silent session
        self.assertIn("solo ended", self._prompt("d", "/speak solo off"))
        self.assertFalse(self.solo.exists())
        self.assertFalse(self.tmp.joinpath(".cache", "voicemill", "mute").exists())

    def test_prompt_in_remote_mode_switches_there(self):
        remote = {"SPEAK_REMOTE": "mac"}
        self.assertEqual(self._prompt("notes", "/speak solo", env=remote), "Sentence from there")
        self.assertEqual(self._prompt("notes", "/speak solo 30m", env=remote),
                         "Sentence from there")
        self._prompt("notes", "/speak solo off", env=remote)
        calls = self.ssh.read_text(encoding="utf-8").splitlines()
        self.assertTrue(calls[0].endswith("--project-solo notes"), calls[0])
        self.assertRegex(calls[1], r"--project-solo notes \d+$")
        self.assertTrue(calls[2].endswith("--solo-off"), calls[2])
        self.assertFalse(self.solo.exists())

    def test_subcommands(self):
        run = self._hook("project-solo", None, "Dta agent", "30m")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("solo for Dta agent until", run.stdout)
        until = self.c.solo_read()[0]
        self.assertEqual(self._hook("project-solo", None, "b").returncode, 0)
        self.assertEqual(self.c.solo_read()[0], until)
        for arguments in (["b", "please"], []):
            self.assertEqual(self._hook("project-solo", None, *arguments).returncode, 2,
                             arguments)
        self.assertEqual(self._hook("project-solo-off", None, "b").returncode, 0)
        self.assertEqual(list(self.c.solo_read()[1]), ["dta agent"])
        run = self._hook("projects", None)
        self.assertIn("Solo until", run.stdout)
        run = self._hook("project-solo-off", None, "--all")
        self.assertIn("solo ended", run.stdout)
        self.assertFalse(self.solo.exists())
        for arguments in ([], ["a", "b"]):
            self.assertEqual(self._hook("project-solo-off", None, *arguments).returncode, 2)

    def test_subcommands_in_remote_mode(self):
        remote = {"SPEAK_REMOTE": "mac"}
        self._hook("project-solo", None, "b", env=remote)
        self._hook("project-solo", None, "b", "30m", env=remote)
        self._hook("project-solo-off", None, "b", env=remote)
        self._hook("project-solo-off", None, "--all", env=remote)
        calls = self.ssh.read_text(encoding="utf-8").splitlines()
        self.assertTrue(calls[0].endswith("--project-solo b"), calls[0])
        self.assertRegex(calls[1], r"--project-solo b \d+$")
        self.assertTrue(calls[2].endswith("--project-solo-off b"), calls[2])
        self.assertTrue(calls[3].endswith("--solo-off"), calls[3])
        self._ssh("echo 'error: unrecognized arguments: --project-solo' >&2; exit 2")
        run = self._hook("project-solo", None, "b", env=remote)
        self.assertEqual(run.returncode, 1)
        self.assertIn("does not know solo yet", run.stderr)

    def test_simultaneous_writers_lose_no_line(self):
        runs = [subprocess.Popen([sys.executable, str(SCRIPT), "project-solo", f"p{i}", "30m"],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 env=self._env()) for i in range(6)]
        self.assertEqual([p.wait(timeout=30) for p in runs], [0] * 6)
        self.assertEqual(sorted(self.c.solo_read()[1]), [f"p{i}" for i in range(6)])

    def test_projects_list(self):
        now = int(time.time())
        for name in ("c", "b", "a"):
            self.c.history_note({"session_id": "abc"}, "x", "colleague", name)
        self.c.project_mute_set("c", now + 600)
        self.c.solo_add("a", now + 900)
        self.c.solo_add("new")
        listing = self.c.projects_list()
        self.assertEqual(listing["solo_until"], now + 900)
        self.assertEqual([(p["name"], p["solo"], p["silent"]) for p in listing["projects"]],
                         [("A", True, None), ("B", False, "solo"), ("C", False, "muted"),
                          ("New", True, None)])
        self.c.solo_end()
        listing = self.c.projects_list()
        self.assertIsNone(listing["solo_until"])
        self.assertEqual([p["silent"] for p in listing["projects"]], [None, None, "muted"])

    def test_replay_full_passes_over_silent_solo_entries(self):
        self.c.history_note({"session_id": "abc", "cwd": "/x/a"}, "Short.", "colleague",
                            reply="The whole answer from a.")
        self.c.solo_add("a", int(time.time()) + 600)
        self._stop("b")
        self.log_file.unlink(missing_ok=True)
        run = self._hook("replay", None, "--full")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("The whole answer from a.", self._call())

    def test_check_names_solo(self):
        self.c.solo_add("a", int(time.time()) + 600)
        run = self._hook("check", None, "--json")
        texts = [x["text"] for x in json.loads(run.stdout)["lines"]]
        self.assertTrue(any(t.startswith("Solo until") and "a;" in t for t in texts), texts)


if __name__ == "__main__":
    unittest.main()
