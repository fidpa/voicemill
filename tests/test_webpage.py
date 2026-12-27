"""
test_webpage.py - the local web page: protection against foreign pages, jobs, reused chunks,
tempo, storage, start, LaunchAgent and webpage.sh. Without a model and without ffmpeg

The computing is done by the real qwen.main() in a process of its own, only model, reference and
breath detection are replaced (QWEN_FAKE). That way it shows if its messages change.

Usage:
    .venv/bin/python -m unittest tests.test_webpage -v
"""

import argparse
import contextlib
import http.client
import importlib.util
import io
import json
import logging
import math
import os
import plistlib
import re
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

DEPENDENCIES = all(importlib.util.find_spec(m) for m in ("numpy", "soundfile"))
WINDOWS = sys.platform == "win32"

# Writes every computed chunk to computed.txt. BRAKE in the text waits until the file go
# exists; STUCK fails as long as the file healed is missing. The loudness depends on the text,
# so that a chunk in the wrong place shows
QWEN_FAKE = '''
import sys, time, types
from pathlib import Path
sys.path.insert(0, {tools!r})
import numpy as np
import qwen
PLACE = Path({place!r})

def generate(model, text, ref_audio, ref_text, abort=None, temperature=None):
    if text.endswith(qwen.RUN_ON):
        return None
    if "BRAKE" in text:
        while not (PLACE / "go").exists():
            time.sleep(0.02)
    if "STUCK" in text and not (PLACE / "healed").exists():
        return None
    with open(PLACE / "computed.txt", "a", encoding="utf-8") as f:
        f.write(text + "\\n")
    return np.full(2400, (sum(text.encode()) % 60 + 5) / 100, dtype=np.float32)

qwen.load_tts_model = lambda: None
qwen.load_reference = lambda model, voice: (None, "")
qwen.synthesize_chunk = generate
sys.modules["breath"] = types.SimpleNamespace(attenuate=lambda audio, rate: (audio, 0))
sys.exit(qwen.main())
'''

# Records the arguments, waits on request and writes them into the target as "MP3"
FFMPEG_FAKE = '''
import sys, time
from pathlib import Path
PLACE = Path({place!r})
with open(PLACE / "ffmpeg.txt", "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[1:]) + "\\n")
while (PLACE / "ffmpeg-brake").exists():
    time.sleep(0.02)
if (PLACE / "ffmpeg-broken").exists():
    print("Encoder not found", file=sys.stderr)
    sys.exit(1)
Path(sys.argv[-1]).write_text("MP3 " + " ".join(sys.argv[1:-1]), encoding="utf-8")
'''


def wait_until(condition, deadline=20.0):
    end = time.monotonic() + deadline
    while not (value := condition()):
        if time.monotonic() > end:
            raise AssertionError("Deadline passed")
        time.sleep(0.02)
    return value


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing (qwen.py needs them)")
@unittest.skipIf(WINDOWS, "the web page runs on macOS and Linux")
class WithServer(unittest.TestCase):
    """A real server on a free port, with its own storage and invented voices."""

    def setUp(self):
        import qwen
        import webpage
        self.w = webpage
        self.tmp = Path(tempfile.mkdtemp(prefix="webpage"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.own = self.tmp / "voices"
        self.own.mkdir()
        for name in ("sample-a", "sample-b"):
            shutil.copy(REPO / "voices" / "narrator.wav", self.own / f"{name}.wav")
            (self.own / f"{name}.txt").write_text(f"Reference {name}.", encoding="utf-8")
        (self.own / "sample-without-text.wav").write_bytes(b"RIFF")
        for patch in (unittest.mock.patch.object(qwen, "OWN_VOICES", self.own),
                      unittest.mock.patch.dict(os.environ, VOICEMILL_VOICES=str(self.own))):
            patch.start()
            self.addCleanup(patch.stop)

        fake = self.tmp / "qwen_fake.py"
        fake.write_text(QWEN_FAKE.format(tools=str(REPO / "tools"),
                                         place=str(self.tmp)), encoding="utf-8")
        script = self.tmp / "ffmpeg_fake.py"
        script.write_text(FFMPEG_FAKE.format(place=str(self.tmp)), encoding="utf-8")
        ffmpeg = self.tmp / "ffmpeg"
        ffmpeg.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        ffmpeg.chmod(0o755)
        mask = os.umask(0o077)  # as in webpage.main()
        self.addCleanup(os.umask, mask)
        self.log_file = io.StringIO()
        handler = logging.StreamHandler(self.log_file)
        webpage.log.addHandler(handler)
        self.addCleanup(webpage.log.removeHandler, handler)
        level, propagate = webpage.log.level, webpage.log.propagate
        webpage.log.setLevel(logging.INFO)
        webpage.log.propagate = False
        self.addCleanup(webpage.log.setLevel, level)
        self.addCleanup(setattr, webpage.log, "propagate", propagate)

        self.commands = {"qwen_command": [sys.executable, str(fake)],
                         "model_command": [sys.executable, "-c", ""], "ffmpeg": str(ffmpeg)}
        self.v = self.storage()
        self.v.prepare()
        self.server = webpage.Server(0, self.v, webpage.PAGE.read_bytes())
        self.port = self.server.server_port
        worker = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.v.shut_down)

    def storage(self):
        """Narrations over the same folder, as a (newly) started server creates them."""
        return self.w.Narrations(self.tmp / "storage", **self.commands)

    # Requests

    def raw(self, method, route, headers, body=b""):
        """Request with exactly these header lines: (status, header lines, body)."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        c.putrequest(method, route, skip_host=True, skip_accept_encoding=True)
        for name, value in headers:
            c.putheader(name, value)
        c.endheaders(body)
        a = c.getresponse()
        return a.status, a.headers, a.read()

    def headers(self, **replaced):
        """Header lines of the own page; a value of None leaves the line out."""
        everything = {"Host": f"127.0.0.1:{self.port}", "Sec-Fetch-Site": "same-origin",
                      "Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        everything |= {k.replace("_", "-"): w for k, w in replaced.items()}
        return [(k, w) for k, w in everything.items() if w is not None]

    def get(self, route):
        status, _, body = self.raw("GET", route, self.headers(Origin=None, Content_Type=None))
        return status, body

    def state(self):
        return json.loads(self.get("/state")[1])

    def send(self, route, **fields):
        body = json.dumps(fields).encode()
        status, _, reply = self.raw(
            "POST", route, [*self.headers(), ("Content-Length", str(len(body)))], body)
        return status, json.loads(reply)

    # Jobs

    def start(self, text, voice="sample-a", **fields):
        status, reply = self.send("/narrations", text=text, voice=voice,
                                  **{"tempo": 1.0, **fields})
        self.assertEqual(status, 201, reply)
        return reply["id"]

    def end(self, job_id):
        wait_until(lambda: self.v.run is None)
        return self.v.read(job_id)

    def done(self, text, voice="sample-a", **fields):
        job_id = self.start(text, voice, **fields)
        job = self.end(job_id)
        self.assertEqual(job["state"], "done", job)
        return job_id

    def computed(self):
        """The chunks computed since the last call."""
        file = self.tmp / "computed.txt"
        lines = file.read_text(encoding="utf-8").splitlines() if file.exists() else []
        file.unlink(missing_ok=True)
        return lines


class Protection(WithServer):
    def test_page_only_under_its_own_address(self):
        own = f"127.0.0.1:{self.port}"
        self.assertEqual(self.raw("GET", "/", [("Host", own)])[0], 200)
        for headers in ([], [("Host", "foreign.example")],
                        [("Host", f"foreign.example:{self.port}")],
                        [("Host", "127.0.0.1")], [("Host", own), ("Host", own)],
                        [("Host", own), ("Host", "foreign.example")]):
            for method, route in (("GET", "/"), ("GET", "/state"), ("POST", "/narrations"),
                                  ("HEAD", "/"), ("OPTIONS", "/narrations")):
                with self.subTest(headers=headers, method=method):
                    status = self.raw(
                        method, route, [*headers, ("Sec-Fetch-Site", "same-origin")])[0]
                    self.assertEqual(status, 403)

    def test_localhost_redirects(self):
        status, header, _ = self.raw("GET", "/", [("Host", f"localhost:{self.port}")])
        self.assertEqual((status, header["Location"]), (302, f"http://127.0.0.1:{self.port}/"))

    def test_reading_only_from_the_own_page(self):
        job_id = self.done("A sentence.")
        for route in ("/state", f"/narrations/{job_id}/text",
                      f"/narrations/{job_id}/audio.mp3?tempo=1.0",
                      f"/narrations/{job_id}/end", "/?x=1", "/nosuch"):
            for origin in (None, "none", "same-site", "cross-site"):
                with self.subTest(route=route, origin=origin):
                    status, _, body = self.raw("GET", route, self.headers(Sec_Fetch_Site=origin))
                    self.assertEqual(status, 403)
                    self.assertNotIn(b"sample-a", body)

    def test_changing_needs_origin_and_json(self):
        body = json.dumps({"text": "Foreign.", "voice": "sample-a", "tempo": 1.0}).encode()
        for replaced, expected in (({"Origin": None}, 403), ({"Origin": "null"}, 403),
                                   ({"Origin": "http://foreign.example"}, 403),
                                   ({"Origin": f"http://localhost:{self.port}"}, 403),
                                   ({"Sec_Fetch_Site": None}, 403),
                                   ({"Sec_Fetch_Site": "same-site"}, 403),
                                   ({"Content_Type": None}, 415),
                                   ({"Content_Type": "text/plain"}, 415),
                                   ({"Content_Type": "application/x-www-form-urlencoded"}, 415)):
            with self.subTest(replaced=replaced):
                headers = [*self.headers(**replaced), ("Content-Length", str(len(body)))]
                self.assertEqual(self.raw("POST", "/narrations", headers, body)[0], expected)
        self.assertEqual(self.v.ids(), [])

    def test_other_methods(self):
        for method in ("PUT", "DELETE", "HEAD", "OPTIONS"):
            with self.subTest(method=method):
                self.assertEqual(self.raw(method, "/state", self.headers())[0], 405)

    def test_length_of_the_request(self):
        too_large = str(self.w.MAX_REQUEST + 1)
        for headers, expected in (([], 400), ([("Content-Length", "-1")], 400),
                                  ([("Content-Length", "2"), ("Content-Length", "3")], 400),
                                  ([("Transfer-Encoding", "chunked")], 400),
                                  ([("Content-Length", too_large)], 413)):
            with self.subTest(headers=headers):
                self.assertEqual(
                    self.raw("POST", "/narrations", [*self.headers(), *headers])[0], expected)

    def test_broken_json(self):
        for body in (b"{", b"[]", b"\xff\xfe", b"[" * 100_000, b"null"):
            with self.subTest(body=body[:10]):
                headers = [*self.headers(), ("Content-Length", str(len(body)))]
                self.assertEqual(self.raw("POST", "/narrations", headers, body)[0], 400)

    def test_old_browser_gets_a_sentence_of_its_own(self):
        _, _, body = self.raw("GET", "/state", self.headers(Sec_Fetch_Site=None))
        self.assertIn("too old", json.loads(body)["error"])

    def test_id_does_not_leave_the_storage(self):
        for job_id in ("..", "../..", "%2e%2e", "0" * 31, "0" * 33, "A" * 32):
            for route in (f"/narrations/{job_id}/text", f"/narrations/{job_id}/audio.mp3"):
                with self.subTest(route=route):
                    self.assertEqual(self.get(route)[0], 404)
            self.assertEqual(self.send(f"/narrations/{job_id}/delete")[0], 404)
        self.assertEqual(self.get(f"/narrations/{'0' * 32}/text")[0], 404)

    def test_header_lines_and_nonce(self):
        host = [("Host", f"127.0.0.1:{self.port}")]
        nonces = set()
        for _ in range(2):
            _, header, body = self.raw("GET", "/", host)
            csp = header["Content-Security-Policy"]
            nonce = re.search(r"script-src 'nonce-([\w-]+)'", csp).group(1)
            nonces.add(nonce)
            self.assertEqual(body.decode().count(f'nonce="{nonce}"'), 2)
            self.assertNotIn(b"{{NONCE}}\"", body)
            for part in ("default-src 'none'", "media-src blob:", "frame-ancestors 'none'",
                         "base-uri 'none'", "form-action 'none'"):
                self.assertIn(part, csp)
            self.assertNotIn("unsafe", csp)
        self.assertEqual(len(nonces), 2)
        for _, header, _ in (self.raw("GET", "/", host), self.raw("GET", "/state", self.headers()),
                             self.raw("GET", "/state", host)):
            self.assertEqual(header["Cross-Origin-Resource-Policy"], "same-origin")
            self.assertEqual(header["X-Content-Type-Options"], "nosniff")
            self.assertEqual(header["Cache-Control"], "no-store")
            self.assertIsNone(header["Access-Control-Allow-Origin"])

    def test_page_loads_nothing_from_outside(self):
        page = (REPO / "tools" / "webpage.html").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"https?://(?!www\.w3\.org/2000/svg)", page), [])
        for forbidden in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                          " style=", " onclick="):
            self.assertNotIn(forbidden, page)

    def test_broken_request_line(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
            s.sendall(b"GET / two three HTTP/1.1\r\n\r\n")
            reply = b"".join(iter(lambda: s.recv(4096), b""))
        self.assertIn(b" 400 ", reply.splitlines()[0])
        self.assertNotIn(b"two", reply)


class Job(WithServer):
    def test_up_to_the_mp3(self):
        job_id = self.done("First paragraph.\n\nSecond paragraph.", tempo=1.25)
        self.assertEqual(self.computed(), ["First paragraph.", "Second paragraph."])
        (entry,) = self.state()["narrations"]
        # two chunks of 0.1 s and twice the pause after a paragraph
        self.assertAlmostEqual(entry["duration"], 2 * (0.1 + 0.8))
        self.assertEqual([entry[f] for f in ("id", "voice", "tempo", "preview")],
                         [job_id, "sample-a", 1.25, "First paragraph. Second paragraph."])
        status, mp3 = self.get(f"/narrations/{job_id}/audio.mp3?tempo=1.25")
        self.assertEqual(status, 200)
        self.assertIn(b"atempo=1.25", mp3)
        text = json.loads(self.get(f"/narrations/{job_id}/text")[1])["text"]
        self.assertEqual(text, "First paragraph.\n\nSecond paragraph.")

    def test_voices(self):
        voices = {s["name"]: s for s in self.state()["voices"]}
        self.assertEqual(voices["sample-a"], {"name": "sample-a", "own": True, "ready": True})
        self.assertFalse(voices["sample-without-text"]["ready"])
        self.assertFalse(voices["narrator"]["own"])

    def test_invalid_input(self):
        good = {"text": "A sentence.", "voice": "sample-a", "tempo": 1.0}
        for invalid in ({"text": ""}, {"text": " \n "}, {"text": None}, {"text": "\U0000d800"},
                        {"text": "a" * (self.w.MAX_CHARS + 1)}, {"voice": "nosuch"},
                        {"voice": "../sample-a"}, {"voice": None}, {"voice": "sample-without-text"},
                        {"tempo": 0.45}, {"tempo": 2.1}, {"tempo": "nan"}, {"tempo": None},
                        {"tempo": True}):
            with self.subTest(invalid=str(invalid)[:40]):
                status, reply = self.send("/narrations", **good | invalid)
                self.assertEqual(status, 400)
                self.assertTrue(reply["error"])
        self.assertEqual((self.v.ids(), self.v.run), ([], None))

    def test_longest_text_fits_into_the_request(self):
        """Even if every character arrives as two \\u sequences."""
        text = "\U0001f600" * self.w.MAX_CHARS
        self.assertLess(len(json.dumps({"text": text})), self.w.MAX_REQUEST)

    def test_second_job_is_rejected(self):
        first = self.start("BRAKE one.")
        status, reply = self.send("/narrations", text="Two.", voice="sample-a", tempo=1.0)
        self.assertEqual(status, 409)
        self.assertIn("already running", reply["error"])
        running = self.state()["running"]
        self.assertEqual((running["id"], running["done"], running["total"]), (first, 0, 1))
        (self.tmp / "go").touch()
        self.assertEqual(self.end(first)["state"], "done")
        self.done("Two.")

    def test_progress_counts_finished_chunks(self):
        job_id = self.start("One.\n\nBRAKE two.")
        wait_until(lambda: self.state()["running"]["done"] == 1)
        (self.tmp / "go").touch()
        self.end(job_id)

    def test_wait_for_end(self):
        """The reply comes with the end of the narration, after WAIT seconds at the latest."""
        job_id = self.start("BRAKE one.")
        with unittest.mock.patch.object(self.w, "WAIT", 0.1):
            self.assertEqual(self.get(f"/narrations/{job_id}/end")[0], 200)
        self.assertTrue(self.v.running(job_id))
        worker = threading.Timer(0.3, (self.tmp / "go").touch)
        worker.start()
        self.assertEqual(self.get(f"/narrations/{job_id}/end")[0], 200)
        self.assertEqual(self.v.read(job_id)["state"], "done")
        self.assertEqual(self.get(f"/narrations/{job_id}/end")[0], 200)

    def test_abort(self):
        job_id = self.start("One.\n\nBRAKE two.")
        process = self.v.run.process
        self.assertEqual(self.send(f"/narrations/{job_id}/abort")[0], 200)
        self.assertIsNotNone(process.returncode)
        self.assertEqual((self.v.ids(), self.v.run), ([], None))
        self.assertEqual(self.send(f"/narrations/{job_id}/abort")[0], 409)
        self.done("After that it goes on.")

    def test_error_with_passage_then_retry(self):
        job_id = self.start("One.\n\nSTUCK here.\n\nThree.")
        job = self.end(job_id)
        self.assertEqual(job["state"], "error")
        self.assertIn("no usable audio", job["reason"])
        self.assertEqual(job["passage"], "STUCK here.")
        self.assertEqual(self.get(f"/narrations/{job_id}/audio.mp3")[0], 409)
        self.assertEqual(self.computed(), ["One."])
        (self.tmp / "healed").touch()
        self.assertEqual(self.send(f"/narrations/{job_id}/retry")[0], 200)
        job = self.end(job_id)
        self.assertEqual((job["state"], job["reused"]), ("done", 1))
        self.assertNotIn("reason", job)
        self.assertEqual(self.computed(), ["STUCK here.", "Three."])
        self.assertEqual(self.send(f"/narrations/{job_id}/retry")[0], 409)

    def test_error_reason(self):
        chunks = ["One.", "Two."]
        for output, rc, reason, passage in (
                ("Chunk 1/2 (3 s)\nMemoryError: full\n", 1, "MemoryError: full", "Two."),
                ("ImportError: mlx missing\n", 1, "ImportError: mlx missing", ""),
                ("Chunk 1/2 (3 s)\n", -9, "signal 9", "Two."), ("", 1, "code 1", "")):
            with self.subTest(output=output):
                found = self.w.error_reason(output, rc, chunks)
                self.assertIn(reason, found[0])
                self.assertEqual(found[1], passage)
        # The second chunk is reused, so the third one failed
        self.assertEqual(self.w.error_reason("Chunk 1/3 (3 s)\n", -9, [*chunks, "Three."],
                                             frozenset({1, 2}))[1], "Three.")

    def test_title_ends_at_a_word_boundary(self):
        self.assertEqual(self.w.title("One\n\n two."), "One two.")
        self.assertEqual(self.w.title("Word, " * 40), "Word, " * 19 + "Word …")
        self.assertEqual(self.w.title("x" * 200), "x" * 120 + " …")

    def test_resume_after_a_restart(self):
        job_id = self.start("One.\n\nBRAKE two.")
        wait_until(lambda: self.state()["running"]["done"] == 1)
        self.v.shut_down()
        self.assertEqual(self.end(job_id)["state"], "aborted")
        (self.v.dir / job_id / "audio.part.wav").touch()
        self.v = self.server.narrations = self.storage()
        self.v.prepare()
        self.assertEqual(self.state()["narrations"][0]["state"], "aborted")
        self.assertFalse((self.v.dir / job_id / "audio.part.wav").exists())
        (self.tmp / "go").touch()
        self.computed()
        self.assertEqual(self.send(f"/narrations/{job_id}/retry")[0], 200)
        self.assertEqual(self.end(job_id)["state"], "done")
        self.assertEqual(self.computed(), ["BRAKE two."])

    def test_model_missing(self):
        self.v.model_command = [sys.executable, "-c", "raise SystemExit(3)"]
        status, reply = self.send("/narrations", text="One.", voice="sample-a", tempo=1.0)
        self.assertEqual(status, 409)
        self.assertIn("setup.sh", reply["error"])
        self.assertEqual((self.v.ids(), self.v.run), ([], None))

    def test_model_cannot_be_checked(self):
        for command, message in (([sys.executable, "-c", "raise SystemExit('Cache broken')"],
                                  "Cache broken"),
                                 ([str(self.tmp / "nosuch")], "FileNotFoundError")):
            self.v.model_command = command
            status, reply = self.send("/narrations", text="One.", voice="sample-a", tempo=1)
            self.assertEqual((status, self.v.run), (500, None))
            self.assertIn(message, reply["error"])

    def test_end_without_usable_audio(self):
        """Exit 0 without a readable audio file is an error, exit 130 (Ctrl+C) an abort."""
        for code, state in ((0, "error"), (130, "aborted")):
            with self.subTest(code=code):
                self.v.qwen_command = [sys.executable, "-c", f"raise SystemExit({code})"]
                job = self.end(self.start("One."))
                self.assertEqual(job["state"], state)

    def test_storage_not_writable(self):
        with unittest.mock.patch.object(self.v, "write",
                                        side_effect=OSError(self.w.errno.ENOSPC, "full")):
            status, reply = self.send("/narrations", text="One.", voice="sample-a", tempo=1)
        self.assertEqual((status, self.v.ids(), self.v.run), (500, [], None))
        self.assertIn("disk is full", reply["error"])


class Chunks(WithServer):
    """The second attempt: what stays the same is reused."""

    def setUp(self):
        super().setUp()
        self.template = self.done("One.\n\nTwo.\n\nThree.")
        self.computed()

    def again(self, text, voice="sample-a", **fields):
        job_id = self.done(text, voice, template=self.template, **fields)
        return self.computed(), self.v.read(job_id)

    def test_changed_word(self):
        computed, job = self.again("One.\n\nToo.\n\nThree.")
        self.assertEqual((computed, job["reused"]), (["Too."], 2))

    def test_inserted_paragraph_shifts_the_numbers(self):
        computed, job = self.again("Zero.\n\nOne.\n\nTwo.\n\nThree.")
        self.assertEqual((computed, job["reused"]), (["Zero."], 3))
        self.assertAlmostEqual(job["duration"], 4 * 0.9)
        # Every chunk is in its place: the same text computed anew sounds the same
        new = self.done("Zero.\n\nOne.\n\nTwo.\n\nThree.", reuse=False)
        sounds = {(self.v.dir / k / "audio.wav").read_bytes() for k in self.v.ids()
                  if self.v.read(k)["digest"] == job["digest"]}
        self.assertEqual((len(self.computed()), self.v.read(new)["take"]), (4, 2))
        self.assertEqual(len(sounds), 1)

    def test_repeated_chunk(self):
        self.assertEqual(self.again("One.\n\nOne.\n\nOne.")[0], [])

    def test_other_voice(self):
        computed, job = self.again("One.\n\nToo.\n\nThree.", "sample-b")
        self.assertEqual((len(computed), job["reused"]), (3, 0))

    def test_new_recording_under_the_same_name(self):
        (self.own / "sample-a.txt").write_text("Other reference.", encoding="utf-8")
        self.assertEqual(len(self.again("One.\n\nToo.\n\nThree.")[0]), 3)

    def test_unchanged_text_is_a_new_take(self):
        computed, job = self.again("One.\n\nTwo.\n\nThree.")
        self.assertEqual((len(computed), job["take"]), (3, 2))

    def test_switched_off(self):
        self.assertEqual(len(self.again("One.\n\nToo.\n\nThree.", reuse=False)[0]), 3)

    def test_template_deleted_or_nonsense(self):
        self.send(f"/narrations/{self.template}/delete")
        self.assertEqual(len(self.again("One.\n\nToo.")[0]), 2)
        self.template = "../../etc"
        self.assertEqual(len(self.again("One.\n\nThree.")[0]), 2)


class Tempo(WithServer):
    def calls(self):
        file = self.tmp / "ffmpeg.txt"
        return file.read_text(encoding="utf-8").splitlines() if file.exists() else []

    def test_like_narrate_sh(self):
        for tempo, filter_ in ((1.0, ""), (1.25, "-af atempo=1.25 "), (0.5, "-af atempo=0.50 ")):
            command = " ".join(
                self.w.ffmpeg_arguments("ffmpeg", Path("a.wav"), tempo, Path("b.mp3")))
            self.assertEqual(command, f"ffmpeg -v error -nostdin -y -i a.wav {filter_}"
                                      "-codec:a libmp3lame -q:a 2 b.mp3")
        self.assertIn("-codec:a libmp3lame -q:a 2", (REPO / "narrate.sh").read_text("utf-8"))

    def test_reading_and_limits(self):
        for value, expected in (("1.25", 1.25), (1.2500001, 1.25), ("0.5", 0.5), (2, 2.0),
                                (1.02, 1.0)):
            self.assertEqual(self.w.read_tempo(value), expected)
        for value in ("", "nan", "inf", "1e0", "0.49", "2.01", "1.0;ls", float("nan"), [],
                      None, True):
            with self.subTest(value=value), self.assertRaises(self.w.PageError):
                self.w.read_tempo(value)

    def test_new_tempo_does_not_compute_anew(self):
        job_id = self.done("A sentence.")
        self.computed()
        for tempo in ("0.50", "1.00", "2.00"):
            self.assertEqual(self.get(f"/narrations/{job_id}/audio.mp3?tempo={tempo}")[0], 200)
        self.assertEqual(self.get(f"/narrations/{job_id}/audio.mp3?tempo=3")[0], 400)
        self.assertEqual((len(self.calls()), self.computed()), (3, []))
        self.assertEqual(list((self.v.dir / job_id).glob("*.mp3")), [])

    def test_tempo_is_remembered(self):
        job_id = self.done("A sentence.")
        self.assertEqual(self.send(f"/narrations/{job_id}/tempo", tempo=1.4)[0], 200)
        self.assertEqual(self.send(f"/narrations/{job_id}/tempo", tempo=9)[0], 400)
        self.assertEqual(self.v.read(job_id)["tempo"], 1.4)

    def test_outdated_request_starts_no_ffmpeg(self):
        """The slider has moved on: whoever no longer waits costs no conversion, and the last
        request gets its own tempo."""
        job_id = self.done("A sentence.")
        brake = self.tmp / "ffmpeg-brake"
        brake.touch()
        replies = {}

        def ask(tempo):
            replies[tempo] = self.get(f"/narrations/{job_id}/audio.mp3?tempo={tempo}")

        first = threading.Thread(target=ask, args=("1.10",))
        first.start()
        wait_until(lambda: len(self.calls()) == 1)
        gone = http.client.HTTPConnection("127.0.0.1", self.port)
        gone.request("GET", f"/narrations/{job_id}/audio.mp3?tempo=1.20",
                     headers={"Sec-Fetch-Site": "same-origin"})
        time.sleep(0.2)
        gone.close()
        last = threading.Thread(target=ask, args=("1.30",))
        last.start()
        time.sleep(0.2)
        brake.unlink()
        first.join()
        last.join()
        self.assertIn(b"atempo=1.10", replies["1.10"][1])
        self.assertIn(b"atempo=1.30", replies["1.30"][1])
        self.assertNotIn("atempo=1.20", " ".join(self.calls()))

    def test_error_of_ffmpeg(self):
        job_id = self.done("A sentence.")
        (self.tmp / "ffmpeg-broken").touch()
        status, body = self.get(f"/narrations/{job_id}/audio.mp3")
        self.assertEqual(status, 500)
        self.assertIn("Encoder not found", body.decode())
        self.v.ffmpeg = str(self.tmp / "nosuch")
        self.assertIn("ffmpeg missing", self.get(f"/narrations/{job_id}/audio.mp3")[1].decode())

    def test_delete_during_the_conversion(self):
        job_id = self.done("A sentence.")
        (self.tmp / "ffmpeg-brake").touch()
        reply = []
        worker = threading.Thread(
            target=lambda: reply.append(self.get(f"/narrations/{job_id}/audio.mp3")))
        worker.start()
        wait_until(self.calls)
        self.assertEqual(self.send(f"/narrations/{job_id}/delete")[0], 200)
        worker.join()
        self.assertEqual(reply[0][0], 500)
        self.assertFalse((self.v.dir / job_id).exists())


class Storage(WithServer):
    def test_permissions(self):
        job_id = self.done("A sentence.")
        for path in [self.v.dir, *self.v.dir.rglob("*")]:
            expected = 0o700 if path.is_dir() else 0o600
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), expected, path.name)
        self.assertEqual({p.name for p in (self.v.dir / job_id).iterdir()},
                         {"job.json", "output.txt", "chunks", "text.txt", "audio.wav"})

    def test_delete(self):
        a, b = self.done("One."), self.done("Two.")
        self.assertEqual(self.send(f"/narrations/{a}/delete")[0], 200)
        self.assertEqual(self.v.ids(), [b])
        self.assertEqual(self.send(f"/narrations/{a}/delete")[0], 404)

    def test_delete_all_leaves_the_running_one(self):
        self.done("One.")
        running = self.start("BRAKE two.")
        self.assertEqual(self.send("/narrations/delete")[0], 200)
        self.assertEqual(self.v.ids(), [running])

    def test_after_thirty_days(self):
        old, new = self.done("Old."), self.done("New.")
        self.v.write(old, self.v.read(old) | {"created": time.time() - 31 * 86400})
        broken = self.v.dir / ("0" * 32)
        broken.mkdir()
        os.utime(broken, (0, 0))
        foreign = self.v.dir / "notes"
        foreign.mkdir()
        os.utime(foreign, (0, 0))
        self.v.delete_old()
        self.assertEqual(self.v.ids(), [new])
        self.assertTrue(foreign.exists())

    def test_broken_entry_does_not_disturb_the_others(self):
        intact, broken = self.done("Intact."), self.done("Broken.")
        good = self.v.read(broken)
        file = self.v.dir / broken / "job.json"
        for content in ("", "[]", "null", "{}", json.dumps(good | {"created": "yesterday"}),
                        json.dumps(good | {"created": None}),
                        json.dumps(good | {"created": math.nan}),
                        json.dumps(good | {"state": "unknown"}),
                        json.dumps(good | {"state": []}),
                        json.dumps(good | {"tempo": True}), json.dumps(good | {"preview": 3}),
                        json.dumps({k: w for k, w in good.items() if k != "duration"})):
            with self.subTest(content=content[:60]):
                file.write_text(content, encoding="utf-8")
                self.assertEqual([v["id"] for v in self.state()["narrations"]], [intact])
                self.storage().prepare()

    def test_one_server_per_storage(self):
        self.assertTrue(self.v.claim())
        self.assertFalse(self.storage().claim())
        self.v.lock_file.close()
        second = self.storage()
        self.assertTrue(second.claim())
        second.lock_file.close()

    def test_lock_holds_until_the_computing_ends_too(self):
        """If only the server dies, qwen.py still writes into the storage."""
        self.assertTrue(self.v.claim())
        job_id = self.start("BRAKE one.")
        self.v.lock_file.close()
        second = self.storage()
        self.assertFalse(second.claim())
        (self.tmp / "go").touch()
        self.end(job_id)
        self.assertTrue(second.claim())
        second.lock_file.close()

    def test_delete_does_not_fail_silently(self):
        job_id = self.done("One.")
        with unittest.mock.patch.object(self.w.shutil, "rmtree"):
            status, reply = self.send(f"/narrations/{job_id}/delete")
        self.assertEqual(status, 500)
        self.assertIn("not be deleted completely", reply["error"])

    def test_running_job_does_not_expire(self):
        job_id = self.start("BRAKE one.")
        self.v.delete_old(time.time() + 31 * 86400)
        self.assertEqual(self.v.ids(), [job_id])

    def test_log_without_text_and_voice(self):
        self.done("Secret sentence.")
        self.end(self.start("STUCK secret."))
        error = RuntimeError("Secret sample-a")
        with unittest.mock.patch.object(self.v, "listing", side_effect=error):
            self.assertEqual(self.get("/state")[0], 500)
        log_file = self.log_file.getvalue()
        self.assertIn("begins", log_file)
        self.assertIn("RuntimeError", log_file)
        for forbidden in ("ecret", "sample-a", "STUCK"):
            self.assertNotIn(forbidden, log_file)


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing (qwen.py needs them)")
class LaunchAgent(unittest.TestCase):
    def test_plist(self):
        import webpage
        values = {"VOICEMILL_VOICES": "/somewhere/voices", "HF_HOME": "", "SECRET": "x"}
        with unittest.mock.patch.dict(os.environ, values):
            for name in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "HF_HUB_CACHE"):
                os.environ.pop(name, None)
            content = webpage.plist_content(8123, "/opt/homebrew/bin/ffmpeg")
        self.assertEqual(plistlib.loads(plistlib.dumps(content)), content)
        self.assertEqual(content["ProgramArguments"][-3:], ["--no-browser", "--port", "8123"])
        self.assertEqual((content["KeepAlive"], content["ProcessType"], content["Umask"]),
                         ({"SuccessfulExit": False}, "Interactive", 0o077))
        self.assertEqual(content["EnvironmentVariables"], {
            "PATH": "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "VOICEMILL_VOICES": "/somewhere/voices"})

    def test_macos_only(self):
        import webpage
        with unittest.mock.patch.object(sys, "platform", "linux"), \
                unittest.mock.patch.object(webpage, "launchctl") as launchctl, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual((webpage.setup(8096), webpage.remove()), (1, 1))
        launchctl.assert_not_called()

    def test_port_number(self):
        import webpage
        self.assertEqual(webpage.port_number("8097"), 8097)
        for value in ("80", "08097", "70000", "eight", "-8097", ""):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                webpage.port_number(value)


class Launchd:
    """Fake of launchctl: records the calls and whether the service is loaded."""

    def __init__(self, loaded=False, bootstrap=0):
        self.loaded, self.bootstrap, self.calls = loaded, bootstrap, []

    def __call__(self, command, *_):
        self.calls.append(command)
        rc = 0
        if command == "print":
            rc = 0 if self.loaded else 113
        elif command == "bootout":
            self.loaded = False
        elif command == "bootstrap":
            rc = self.bootstrap
            self.loaded = rc == 0
        return subprocess.CompletedProcess([], rc, "", "5: Input/output error" if rc else "")


@unittest.skipUnless(DEPENDENCIES, "numpy and soundfile are missing (qwen.py needs them)")
@unittest.skipIf(WINDOWS, "the web page runs on macOS and Linux")
class Setup(unittest.TestCase):
    """--setup and --remove with an imitated launchctl and a HOME of its own."""

    def setUp(self):
        import webpage
        self.w = webpage
        tmp = tempfile.TemporaryDirectory(prefix="webpage")
        self.addCleanup(tmp.cleanup)
        self.messages = io.StringIO()
        for patch in (unittest.mock.patch.dict(os.environ, HOME=tmp.name),
                      unittest.mock.patch.object(sys, "platform", "darwin"),
                      unittest.mock.patch.object(webpage.shutil, "which",
                                                 return_value="/x/ffmpeg"),
                      unittest.mock.patch.object(webpage, "running_build",
                                                 return_value=webpage.BUILD),
                      contextlib.redirect_stderr(self.messages)):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def with_launchd(self, launchd, action, *arguments, free=True):
        with unittest.mock.patch.object(self.w, "launchctl", launchd), \
                unittest.mock.patch.object(self.w, "port_free", return_value=free):
            return action(*arguments)

    def test_setup_and_remove(self):
        launchd = Launchd()
        self.assertEqual(self.with_launchd(launchd, self.w.setup, 8123), 0)
        self.assertEqual(launchd.calls[-2:], ["enable", "bootstrap"])
        content = plistlib.loads(self.w.plist_path().read_bytes())
        self.assertEqual(content["ProgramArguments"][-1], "8123")
        self.assertEqual(self.with_launchd(launchd, self.w.remove), 0)
        self.assertEqual((launchd.loaded, self.w.plist_path().exists()), (False, False))

    def test_remove_without_setup(self):
        launchd = Launchd()
        self.assertEqual(self.with_launchd(launchd, self.w.remove), 0)
        self.assertEqual(launchd.calls, ["print"])
        self.assertIn("not set up", self.messages.getvalue())

    def test_taken_port_leaves_the_old_service_running(self):
        self.with_launchd(Launchd(), self.w.setup, 8123)
        previous = self.w.plist_path().read_bytes()
        launchd = Launchd(loaded=True)
        self.assertEqual(self.with_launchd(launchd, self.w.setup, 8124, free=False), 1)
        self.assertTrue(launchd.loaded)
        self.assertEqual(self.w.plist_path().read_bytes(), previous)
        self.assertIn("8124 is taken", self.messages.getvalue())

    def test_bootstrap_fails(self):
        self.assertEqual(self.with_launchd(Launchd(bootstrap=5), self.w.setup, 8123), 1)
        self.assertIn("Input/output error", self.messages.getvalue())


class Start(WithServer):
    """serve(), as far as it ends before serving."""

    def serve(self, port, **replaced):
        messages = io.StringIO()
        with contextlib.ExitStack() as stack:
            for name, value in {"storage": lambda: self.v.dir, "trim_log": lambda: None,
                                **replaced}.items():
                stack.enter_context(unittest.mock.patch.object(self.w, name, value))
            opening = stack.enter_context(unittest.mock.patch.object(self.w.webbrowser, "open"))
            stack.enter_context(contextlib.redirect_stderr(messages))
            rc = self.w.serve(port, True)
        return rc, messages.getvalue(), opening.called

    def test_already_running(self):
        rc, message, opened = self.serve(self.port)
        self.assertEqual((rc, opened), (0, True))
        self.assertIn("already running", message)

    def test_running_in_an_older_build(self):
        previous = self.w.BUILD
        with unittest.mock.patch.object(self.w, "running_build", return_value="old"):
            rc, message, opened = self.serve(self.port)
        self.assertEqual((rc, opened), (1, False))
        self.assertIn("--setup", message)
        self.assertEqual(self.w.running_build(self.port), previous)

    def test_port_belongs_to_another_program(self):
        with socket.create_server(("127.0.0.1", 0)) as foreign:
            port = foreign.getsockname()[1]
            self.assertFalse(self.w.port_free(port))
            with unittest.mock.patch.object(self.w.http.client.HTTPConnection, "getresponse",
                                            side_effect=TimeoutError):
                rc, message, opened = self.serve(port)
        self.assertEqual((rc, opened), (1, False))
        self.assertIn(f"Port {port} is taken", message)

    def test_page_missing(self):
        rc, message, _ = self.serve(self.port, PAGE=self.tmp / "nosuch.html")
        self.assertEqual(rc, 1)
        self.assertIn("not readable", message)

    def test_log_is_trimmed(self):
        """Only the own log and only if it is too large."""
        file = self.tmp / "webpage.log"
        own = unittest.mock.patch.object(self.w, "log_path", return_value=file)
        for content, path, expected in ((b"x" * 11, own, 0), (b"x" * 9, own, 9),
                                        (b"x" * 11, contextlib.nullcontext(), 11)):
            file.write_bytes(content)
            stderr = os.dup(2)
            with open(file, "ab") as f, path, \
                    unittest.mock.patch.object(self.w, "LOG_LIMIT", 10):
                os.dup2(f.fileno(), 2)
                try:
                    self.w.trim_log()
                finally:
                    os.dup2(stderr, 2)
                    os.close(stderr)
            self.assertEqual(file.stat().st_size, expected)

    def test_storage_belongs_to_another_server(self):
        self.assertTrue(self.v.claim())
        self.addCleanup(self.v.lock_file.close)
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        rc, message, opened = self.serve(port)
        self.assertEqual((rc, opened), (1, False))
        self.assertIn("already belong to a running web page", message)


@unittest.skipIf(WINDOWS, "webpage.sh runs on macOS and Linux")
class Call(unittest.TestCase):
    def call(self, *arguments):
        return subprocess.run(["/bin/bash", str(REPO / "webpage.sh"), *arguments],
                              capture_output=True, text=True, timeout=30)

    def test_wrong_call(self):
        for arguments in (["--nosuch"], ["text.txt"], ["--port"], ["--port", "80"],
                          ["--port", "70000"], ["--port", "eight"], ["--setup", "--remove"],
                          ["--remove", "--port", "8097"]):
            with self.subTest(arguments=arguments):
                result = self.call(*arguments)
                self.assertEqual((result.returncode, result.stdout), (2, ""))
                self.assertIn("ERROR", result.stderr)

    def test_help(self):
        result = self.call("-h")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--setup", result.stdout)


if __name__ == "__main__":
    unittest.main()
