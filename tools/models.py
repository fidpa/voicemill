"""
models.py - check and load the speech models, with progress for the Mac app

Loads the same files as the speech service on its first start (mlx-audio, load_model) into the
same Hugging Face cache (~/.cache/huggingface, HF_HOME sets another one). The service loads them
by itself anyway; this command does it beforehand, with progress and clear errors, so that the
first answer does not stay silent for minutes. On Windows the service loads nothing by itself:
the model files of qwen_gguf.py (fixed list in a fixed revision) come only through this command,
which setup.sh calls.

Usage:
    .venv/bin/python tools/models.py check [--json]
    .venv/bin/python tools/models.py load [--json]

    check  Are all models complete in the cache? Does not ask the network.
    load   Loads what is missing. With --json one JSON line per event:
               {"event": "start", "model": REPO, "total": BYTES}
               {"event": "progress", "model": REPO, "loaded": BYTES, "total": BYTES}
               {"event": "done"} or {"event": "error", "message": TEXT}

Exit codes: 0 complete or loaded, 1 error (no network, too little space, download failed, reader of
the output gone), 2 wrong call, 3 check: something is missing, 130 aborted (Ctrl-C, "Cancel" in the
Mac app).

Hugging Face does not resume an aborted file (huggingface_hub#4196): whoever aborts load loads
the started file again next time. The next call of load clears its leftovers (*.incomplete).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import sys
import threading
from pathlib import Path

import file_lock
import qwen

# Respiro-en for the breath detection; breath.py also loads it itself when the service starts
BREATH_MODEL = ("DongYANG/Respiro-en", ["respiro-en.pt"], None)
RESERVE = 500 * 1024 * 1024  # bytes that should stay free after the download
TICK = 0.5  # seconds between two progress messages
HUB = ("huggingface.co", 443)


def models() -> list[tuple[str, list[str], str | None]]:
    """(repo, file patterns, revision or None) for every model the service needs."""
    if qwen.WINDOWS:
        import qwen_gguf
        return [(qwen_gguf.MODEL, list(qwen_gguf.MODEL_FILES), qwen_gguf.MODEL_REVISION),
                BREATH_MODEL]
    from mlx_audio.utils import DEFAULT_ALLOW_PATTERNS  # the same patterns as load_model
    return [(qwen.MODEL, list(DEFAULT_ALLOW_PATTERNS), None), BREATH_MODEL]


def cache_dir(repo: str) -> Path:
    from huggingface_hub import constants
    from huggingface_hub.file_download import repo_folder_name
    return Path(constants.HF_HUB_CACHE) / repo_folder_name(repo_id=repo, repo_type="model")


def loaded(dir: Path) -> int:
    """Bytes that already lie in the cache for this model, started files included.

    blobs/ is counted. On Windows without developer mode huggingface_hub creates no symlinks
    but copies to snapshots/; there snapshots/ counts then (without counting twice, because
    blobs/ only holds started files in that case)."""
    size = 0
    dirs = [dir / "blobs"]
    if sys.platform == "win32":
        dirs.append(dir / "snapshots")
    for base in dirs:
        for file in base.rglob("*"):
            try:
                if file.is_file() and not file.is_symlink():
                    size += file.stat().st_size
            except OSError:
                pass  # just finished and renamed
    return size


def clear_leftovers(dir: Path) -> int:
    """Delete started files of an earlier, aborted download; their number.

    Only those whose lock is free: huggingface_hub loads to blobs/ETAG.RANDOM.incomplete and
    meanwhile holds .locks/DIR/ETAG.lock (flock, huggingface_hub 2.3.0). If the service is
    loading by itself right now, say after the prestart, its file stays."""
    locks = dir.parent / ".locks" / dir.name
    removed = 0
    for file in (dir / "blobs").glob("*.incomplete"):
        try:
            fd = os.open(locks / f"{file.name.split('.')[0]}.lock", os.O_RDWR)
        except FileNotFoundError:
            fd = None
        try:
            if fd is not None and not file_lock.try_lock(fd):
                continue  # is being loaded right now
            file.unlink(missing_ok=True)
            removed += 1
        except PermissionError:
            pass  # on Windows: still opened by a download
        finally:
            if fd is not None:
                os.close(fd)
    return removed


def complete(repo: str, patterns: list[str], revision: str | None = None) -> bool:
    """Whether the cache has all files that belong to the patterns, without asking the network.

    Without the file list in the cache (trees/; it is missing after hf_hub_download, which is
    how breath.py loads Respiro-en, and after older versions of huggingface_hub)
    snapshot_download returns the directory as it is, even half loaded. Then only fixed file
    names can be checked; with patterns such as *.json the model counts as incomplete, and load
    fetches the list with the rest."""
    from huggingface_hub import errors, get_cached_repo_tree, snapshot_download
    try:
        get_cached_repo_tree(repo, revision=revision)
        listed = True
    except errors.CachedRepoTreeNotFoundError:
        listed = False
    if not listed and any(set("*?[") & set(p) for p in patterns):
        return False
    try:
        dir = Path(snapshot_download(repo, revision=revision, allow_patterns=patterns,
                                     local_files_only=True))
    except (errors.LocalEntryNotFoundError, errors.IncompleteSnapshotError):
        return False
    return listed or all((dir / p).is_file() for p in patterns)


def total(repo: str, patterns: list[str], revision: str | None = None) -> tuple[int, int]:
    """Size of all files that belong to the patterns, according to the metadata of the hub, and
    how much of it already lies finished in the cache."""
    from huggingface_hub import HfApi
    from huggingface_hub.utils import filter_repo_objects
    info = HfApi().model_info(repo, revision=revision, files_metadata=True)
    files = {s.rfilename: s.size or 0 for s in info.siblings or []}
    names = list(filter_repo_objects(files, allow_patterns=patterns))
    snapshot = cache_dir(repo) / "snapshots" / (info.sha or "")
    done = sum(files[n] for n in names if info.sha and (snapshot / n).is_file())
    return sum(files[n] for n in names), done


def hub_reachable(deadline: float = 5.0) -> bool:
    try:
        with socket.create_connection(HUB, timeout=deadline):
            return True
    except OSError:
        return False


def free(dir: Path) -> int:
    """Free space on the drive of the cache; the directory itself need not exist yet."""
    path = dir
    while not path.exists():
        path = path.parent
    return shutil.disk_usage(path).free


class Output:
    """Events as JSON lines (--json) or as text for the terminal."""

    def __init__(self, as_json: bool):
        self.as_json = as_json

    def report(self, event: str, **fields) -> None:
        if self.as_json:
            print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)
            return
        if event == "start":
            print(f"Loading {fields['model']} ({fields['total'] / 1e9:.1f} GB)", flush=True)
        elif event == "progress":
            print(f"\r  {fields['loaded'] / 1e9:.2f} of {fields['total'] / 1e9:.2f} GB",
                  end="", flush=True)
        elif event == "done":
            print("\nAll models are in the cache.", flush=True)
        elif event == "error":
            print(f"\nERROR: {fields['message']}", file=sys.stderr, flush=True)


def counter_class(counts: dict[str, int], mute):
    """tqdm class for snapshot_download that counts instead of displaying.

    The size of the files in the cache is no use as progress: with hf_xet a file appears on the
    disk only at the end (measured on 2026-11-29, 35 MB at once). snapshot_download reports the
    bytes over two bars, "Reconstructing" for what is written to the disk and "Downloading
    bytes" for what came from the network. A subclass of the real tqdm, not of the one of
    huggingface_hub: to such a class huggingface_hub passes the arguments on unchanged, without
    disable and name. The bars write to mute (/dev/null, opened and closed by the caller)."""
    from tqdm import tqdm

    lock = threading.Lock()  # snapshot_download loads with several threads

    class Counter(tqdm):
        def __init__(self, *args, **kwargs):
            description = str(kwargs.get("desc") or "")
            kind = ("written" if description.startswith("Reconstruct") else
                    "transferred" if description.startswith("Downloading") else "")
            # Before super().__init__, which can already call update
            self.voicemill_kind = kind if kwargs.get("unit") == "B" else ""
            kwargs["file"] = mute
            super().__init__(*args, **kwargs)

        def update(self, n=1):
            if self.voicemill_kind:
                with lock:
                    counts[self.voicemill_kind] = counts.get(self.voicemill_kind, 0) + int(n or 0)
            return super().update(n)

    return Counter


def load_one(repo: str, patterns: list[str], output: Output,
             revision: str | None = None) -> str | None:
    """Load one model, report progress; None or the error message."""
    dir = cache_dir(repo)
    try:
        target, done = total(repo, patterns, revision)
    except Exception as e:  # httpx, errors of the hub: each should arrive as one sentence
        if not hub_reachable():
            return "No connection to Hugging Face. Check the network and try again."
        return f"Metadata of {repo} not readable: {e}"
    needed = target - done + RESERVE
    if free(dir) < needed:
        return (f"Too little space: {free(dir) / 1e9:.1f} GB free, "
                f"{needed / 1e9:.1f} GB are needed for {repo}.")
    output.report("start", model=repo, total=target)
    errors: list[BaseException] = []
    counts: dict[str, int] = {}

    def fetch() -> None:
        try:
            from huggingface_hub import snapshot_download
            with open(os.devnull, "w") as mute:  # there instead of into the terminal
                snapshot_download(repo, revision=revision, allow_patterns=patterns,
                                  tqdm_class=counter_class(counts, mute))
        except BaseException as e:  # caught in the thread, reported in the main thread
            errors.append(e)

    worker = threading.Thread(target=fetch, daemon=True)
    worker.start()
    while worker.is_alive():
        # Written matches the file sizes; transferred starts earlier but is smaller because of
        # compression and deduplication. The larger of the two, plus what already lay there
        # finished (snapshot_download counts nothing for it), at most the target
        progress = done + max(counts.get("written", 0), counts.get("transferred", 0))
        output.report("progress", model=repo, loaded=min(progress, target), total=target)
        worker.join(TICK)
    if errors:
        if not hub_reachable():
            return ("Connection to Hugging Face lost. Trying again keeps the finished "
                    "files, the started one loads again.")
        return f"Download of {repo} failed: {errors[0]}"
    output.report("progress", model=repo, loaded=target, total=target)
    return None


def load(as_json: bool) -> int:
    output = Output(as_json)
    for repo, patterns, revision in models():
        dir = cache_dir(repo)
        dir.mkdir(parents=True, exist_ok=True)
        # Two runs at the same time (app and terminal) would share the started files
        with open(dir / ".voicemill-load.lock", "w") as file:
            if not file_lock.try_lock(file):
                output.report("error", message=f"{repo} is already being loaded.")
                return 1
            if complete(repo, patterns, revision):
                continue
            clear_leftovers(dir)
            message = load_one(repo, patterns, output, revision)
        if message:
            output.report("error", message=message)
            return 1
    output.report("done")
    return 0


def check(as_json: bool) -> int:
    from huggingface_hub import constants
    result = [{"model": repo, "complete": complete(repo, patterns, revision),
               "loaded": loaded(cache_dir(repo))} for repo, patterns, revision in models()]
    every = all(m["complete"] for m in result)
    if as_json:
        print(json.dumps({"complete": every, "cache": constants.HF_HUB_CACHE,
                          "models": result}, ensure_ascii=False))
    else:
        for m in result:
            state = "complete" if m["complete"] else "missing or incomplete"
            print(f"{m['model']}: {state} ({m['loaded'] / 1e9:.2f} GB in the cache)")
    return 0 if every else 3


def main() -> int:
    parser = argparse.ArgumentParser(description="Check and load the speech models")
    parser.add_argument("command", choices=["check", "load"])
    parser.add_argument("--json", action="store_true", help="JSON instead of text, for the Mac app")
    args = parser.parse_args()
    return check(args.json) if args.command == "check" else load(args.json)


if __name__ == "__main__":
    try:
        sys.exit(main())
    # os._exit instead of sys.exit: at the end Python would wait for the threads of
    # huggingface_hub, and the download would go on until the 3 GB are there (measured on Stimmwerk
    # on 2026-12-31). Nothing is lost: Output.report writes every line at once, the system releases
    # the lock
    except KeyboardInterrupt:
        os._exit(130)
    except BrokenPipeError:  # the app has ended
        os._exit(1)
