"""
chain.py - Evaluate the waiting times of the chain from the hook to the first sound

Reads the "Chain:" lines of the hook script from playback.log and the "Received:" and "Job:"
lines of the service from speech_service.log, joins them by the ID (chain) and prints n, median
and p90 in milliseconds per link and event. On top, the share of the links in the slowest 10 %
and the cases that do not enter the figures (without partner, without end, negative gaps).
Standard library only; the paths as in the hook script and in the service.

Usage:
    .venv/bin/python tools/chain.py [--since 2026-12-08] [--json]
                                    [--hook-log PATH] [--service-log PATH]

Exit codes: 0 evaluated, 1 log not readable, 2 wrong call.
"""

# Runs with the system Python of macOS (3.9) too, for instance without .venv
from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

EVENTS = ("stop", "question", "approval", "notification", "abort")
SMALL = 20  # below this only n, median, maximum and the values
TAIL = 0.10  # share of the slowest chains for the attribution of the links
# Links in the order of the chain, with their computation in compute()
LINKS = (
    ("hook_stdin", "Hook to stdin read"),
    ("transcript", "Waiting for the transcript"),
    ("hook_handover", "Hook to handover"),
    ("play_start", "Start of play"),
    ("device_choice", "Device choice"),
    ("playback_lock", "Waiting for playback.lock"),
    ("client", "speak.sh to receipt in the service"),
    ("queue", "Queue in the service"),
    ("microphone", "Microphone query"),
    ("takeover", "Takeover"),
    ("voice_plan", "Voice and plan"),
    ("player_lock", "Lock of the player"),
    ("first_chunk", "First chunk computed"),
    ("start_threshold", "Start threshold of the player"),
    ("stream_dac", "Stream to DAC"),
    ("silence", "Silence at the start of the sound"),
    ("total", "Total: hook to first sound"),
    ("total_enqueued", "Total: hook to enqueued"),
    ("own", "Own latency (total without waiting)"),
)
WAITING = ("queue", "playback_lock", "player_lock", "microphone")


def hook_log() -> Path:
    """playback.log as state_dir in the hook script."""
    base = os.environ.get("XDG_RUNTIME_DIR") or str(Path.home() / ".cache")
    return Path(base) / "voicemill" / "playback.log"


def service_log() -> Path:
    """speech_service.log as DEFAULT_LOG in the service."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "voicemill" / "speech_service.log"
    return (Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
            / "voicemill" / "speech_service.log")


def lines(path: Path, kind: str) -> list[dict]:
    """The JSON objects after "kind: "; lines without a line end (tqdm) and broken ones it
    skips."""
    mark = f"{kind}: {{"
    decoder = json.JSONDecoder()
    found = []
    with open(path, encoding="utf-8", errors="replace") as file:
        for line in file:
            position = line.find(mark)
            if position < 0:
                continue
            try:
                value, _ = decoder.raw_decode(line, position + len(kind) + 2)
            except ValueError:
                continue
            if isinstance(value, dict):
                found.append(value)
    return found


def _number(values: dict, name: str):
    value = values.get(name)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _gap(late, early):
    return None if late is None or early is None else late - early


def compute(hook: dict, play: dict | None, received: dict | None, end: dict | None) -> dict:
    """The links of one chain in ms; if a measuring point is missing, the link is missing."""
    z = _number
    g: dict = {}
    g["hook_stdin"] = z(hook, "stdin_ms")
    g["transcript"] = _gap(z(hook, "transcript_ms"), z(hook, "stdin_ms"))
    # From the last mark before: stop, notification and abort have no transcript
    previous = z(hook, "transcript_ms")
    if previous is None:
        previous = z(hook, "stdin_ms")
    g["hook_handover"] = _gap(z(hook, "handover_ms"), previous)
    if play is not None:
        if None not in (z(play, "mono_ms"), z(play, "begin_ms"), z(hook, "mono_ms"),
                        z(hook, "before_popen_ms")):
            g["play_start"] = (play["mono_ms"] + play["begin_ms"]
                               - hook["mono_ms"] - hook["before_popen_ms"])
        g["device_choice"] = _gap(z(play, "devices_ms"), z(play, "begin_ms"))
        if play.get("path") == "deliver":
            g["playback_lock"] = _gap(z(play, "lock_ms"), z(play, "devices_ms"))
    if received is not None:
        g["client"] = z(received, "client_ms")
    if end is not None:
        e = {n: z(end, f"{n}_ms") for n in ("fetched", "microphone", "takeover", "plan",
                                             "lock", "computed", "enqueued", "start",
                                             "sound")}
        g["queue"] = e["fetched"]
        g["microphone"] = _gap(e["microphone"], e["fetched"])
        g["takeover"] = _gap(e["takeover"], e["microphone"])
        g["voice_plan"] = _gap(e["plan"], e["takeover"])
        g["player_lock"] = _gap(e["lock"], e["plan"])
        g["first_chunk"] = _gap(e["computed"], e["lock"] if e["lock"] is not None
                                else e["plan"])
        g["start_threshold"] = _gap(e["start"], e["enqueued"])
        silence = z(end, "silence_ms")
        g["silence"] = silence
        audible = (end.get("reason") != "aborted" and z(end, "factor") != 0
                   and e["sound"] is not None)
        if audible and silence is not None and e["start"] is not None:
            g["stream_dac"] = e["sound"] - silence - e["start"]
        base = _gap(z(end, "received_ms"), z(hook, "t0_ms"))
        if base is not None:
            if audible:
                g["total"] = base + e["sound"]
            if e["enqueued"] is not None:
                g["total_enqueued"] = base + e["enqueued"]
        if g.get("total") is not None:
            g["own"] = g["total"] - sum(g.get(n) or 0 for n in WAITING)
    return {n: w for n, w in g.items() if w is not None}


def figures(values: list) -> dict:
    values = sorted(values)
    n = len(values)
    result = {"n": n, "median": round(statistics.median(values)), "max": round(values[-1])}
    if n >= SMALL:
        result["p90"] = round(values[math.ceil(0.9 * n) - 1])
    else:
        result["values"] = [round(w) for w in values]
    return result


def evaluate(hooks: list[dict], received: list[dict], ends: list[dict],
             since_ms: int = 0) -> dict:
    counters: dict = {}

    def count(name: str, value: str = "") -> None:
        key = f"{name}:{value}" if value else name
        counters[key] = counters.get(key, 0) + 1

    by_part: dict = {"hook": {}, "play": {}, "done": {}}
    for line in hooks:
        if (_number(line, "t0_ms") or 0) < since_ms or line.get("part") not in by_part:
            continue
        table = by_part[line["part"]]
        if line.get("chain") in table:
            count("id_duplicate", line["part"])
        table[line.get("chain")] = line
    received_by_chain, jobs = {}, {}
    for line in received:
        if (_number(line, "received_ms") or 0) < since_ms:
            continue
        jobs[(line.get("received_ms"), line.get("nr"))] = {"receipt": line}
        if line.get("chain"):
            received_by_chain[line["chain"]] = line
    for line in ends:
        key = (line.get("received_ms"), line.get("nr"))
        if key not in jobs or "reason" not in line:
            continue
        count("end", line["reason"])
        # For the first sound the first part counts, not the continuation
        if not line.get("continuation"):
            jobs[key]["end"] = line
    for job in jobs.values():
        if "end" not in job:
            count("service_without_end")

    # Who held the speaker when a job came in: for the queue per cause
    busy = []
    for job in jobs.values():
        end = job.get("end") or {}
        if None not in (_number(end, "fetched_ms"), _number(end, "end_ms")):
            received_ms = job["receipt"]["received_ms"]
            busy.append((received_ms + end["fetched_ms"], received_ms + end["end_ms"],
                         job["receipt"]))

    def cause(receipt: dict) -> str:
        moment = receipt.get("received_ms") or 0
        for start, until, other in busy:
            if start <= moment < until and other is not receipt:
                if other.get("delivered"):
                    return "behind_delivered"
                if other.get("source_k") == receipt.get("source_k"):
                    return "behind_own_session"
                return "behind_other_session"
        return "free"

    series: dict = {}  # (link, group) -> values
    totals = []
    for chain, hook in by_part["hook"].items():
        event = hook.get("event", "?")
        play = by_part["play"].get(chain)
        path = play.get("path") if play else "direct"
        count("path", f"{event}/{path}")
        receipt = received_by_chain.get(chain)
        end = None
        if receipt is not None:
            end = jobs.get((receipt.get("received_ms"), receipt.get("nr")), {}).get("end")
        elif path in ("direct", "here", "deliver"):
            count("hook_without_service")
        if end is not None:
            if end.get("sound_source") == "callback":
                count("sound_from_callback")
            if _number(end, "factor") == 0:
                count("volume_zero")
        links = compute(hook, play, receipt, end)
        for name, value in links.items():
            if value < 0:
                count("negative", name)
                continue
            for group in (event, "all"):
                series.setdefault((name, group), []).append(value)
        if receipt is not None and "queue" in links:
            series.setdefault(("queue", cause(receipt)), []).append(links["queue"])
            if receipt.get("cold"):
                series.setdefault(("queue", "cold"), []).append(links["queue"])
        if play is not None and "device_choice" in links:
            series.setdefault(("device_choice", f"device {play.get('device')}"), []).append(
                links["device_choice"])
        if end is not None and "first_chunk" in links:
            chars = _number(end, "first_chars") or 0
            bucket = ("stock" if end.get("first_stock") else
                      "under 100" if chars < 100 else "100 to 250" if chars <= 250
                      else "over 250")
            series.setdefault(("first_chunk", f"chars {bucket}"), []).append(
                links["first_chunk"])
        if end is not None and "start_threshold" in links:
            series.setdefault(("start_threshold", f"reason {end.get('start_reason')}"),
                              []).append(links["start_threshold"])
        if "transcript" in links:
            series.setdefault(("transcript", f"outcome {hook.get('transcript')}"), []).append(
                links["transcript"])
        if links.get("total") is not None:
            totals.append(links)
    without_hook = len(set(received_by_chain) - set(by_part["hook"]))
    if without_hook:
        counters["service_without_hook"] = without_hook

    tail: dict = {}
    if totals:
        totals.sort(key=lambda g: g["total"])
        slow = totals[-max(1, round(len(totals) * TAIL)):]
        for name, _ in LINKS:
            if name.startswith("total") or name == "own":
                continue
            shares = [g[name] / g["total"] for g in slow if g["total"] > 0 and name in g]
            if shares:
                tail[name] = round(100 * sum(shares) / len(slow), 1)
    return {"links": {f"{n}|{g}": figures(w) for (n, g), w in sorted(series.items())},
            "tail_percent": tail, "tail_n": max(1, round(len(totals) * TAIL))
            if totals else 0, "counters": dict(sorted(counters.items()))}


def _cell(values: dict | None) -> str:
    if not values:
        return "-"
    if "p90" in values:
        return f"{values['median']}/{values['p90']} ({values['n']})"
    return f"{values['median']}, max {values['max']} ({values['n']})"


def show(result: dict) -> None:
    links = result["links"]
    groups = ("all", *EVENTS)
    print("Median/p90 in ms (n); under 20 cases median and maximum\n")
    print(f"{'Link':<38}" + "".join(f"{g:>20}" for g in groups))
    for name, title in LINKS:
        print(f"{title:<38}" + "".join(f"{_cell(links.get(f'{name}|{g}')):>20}"
                                       for g in groups))
    extra = sorted(k for k in links if k.split("|")[1] not in groups)
    if extra:
        print("\nSplit")
        title = dict(LINKS)
        for key in extra:
            name, group = key.split("|")
            print(f"  {title.get(name, name)}, {group}: {_cell(links[key])}")
    if result["tail_percent"]:
        print(f"\nShare of the slowest {result['tail_n']} chains (total to sound)")
        title = dict(LINKS)
        for name, share in sorted(result["tail_percent"].items(), key=lambda x: -x[1]):
            print(f"  {title[name]}: {share} %")
    print("\nCounted, not in the figures")
    for name, count in result["counters"].items():
        print(f"  {name}: {count}")
    small = {k: v["values"] for k, v in links.items() if "values" in v}
    if small:
        print("\nValues of the small groups")
        for key, values in sorted(small.items()):
            print(f"  {key}: {values}")


def _since(text: str) -> int:
    for pattern in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return int(time.mktime(datetime.strptime(text, pattern).timetuple()) * 1000)
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(f"not a date: {text}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Waiting times of the chain from hook to sound")
    parser.add_argument("--since", type=_since, default=0, metavar="DATE",
                        help="only chains from this day on (YYYY-MM-DD or MM/DD/YYYY)")
    parser.add_argument("--json", action="store_true", help="result as JSON")
    parser.add_argument("--hook-log", type=Path, default=None, help="playback.log")
    parser.add_argument("--service-log", type=Path, default=None, help="speech_service.log")
    args = parser.parse_args(argv)
    hook_path = args.hook_log or hook_log()
    service_path = args.service_log or service_log()
    try:
        hooks = lines(hook_path, "Chain")
        received = lines(service_path, "Received")
        ends = lines(service_path, "Job")
    except OSError as e:
        print(f"Log not readable: {e}", file=sys.stderr)
        return 1
    result = evaluate(hooks, received, ends, args.since)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        show(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
