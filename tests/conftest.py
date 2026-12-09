"""Shared fixtures. Every test here runs offline: no paid service, no music library, no posting.
A test that needs ffmpeg or the Iro 4.0 clips skips itself when they are not there."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GROWTH_OS_VARS = ("GROWTH_OS_URL", "GROWTH_OS_TOKEN", "GROWTH_OS_META", "GROWTH_OS_AGENT", "GROWTH_OS_WORKSPACE",
                  "GROWTH_OS_WORKER_ENABLED", "GROWTH_OS_WORKER_UNAPPROVED_CHARS", "GROWTH_OS_WORKER_MAX_CHARS",
                  "GROWTH_OS_VERCEL_BYPASS", "GROWTH_OS_WORKER_AUTO_UPDATE", "GROWTH_OS_WORKER_UPDATE_MINUTES",
                  "GROWTH_OS_WORKER_UPDATE_REMOTE", "GROWTH_OS_WORKER_UPDATE_REF", "GROWTH_OS_WORKER_SEND_INFO")
# Settings of the machine that would send a test's files somewhere else, or open the editor up.
LOCAL_VARS = ("VIDGEN_OUTPUT_DIR", "VIDGEN_ALLOWED_HOSTS", "VIDGEN_FRAME_ANCESTORS", "VIDGEN_EDITOR_BIND")
PAID_KEYS = ("ELEVENLABS_API_KEY", "ANTHROPIC_API_KEY", "FAL_KEY", "SUME_API_KEY", "VOLUMEREEL_API_KEY",
             "POSTBRIDGE_API_KEY")


@pytest.fixture(autouse=True)
def offline_env(monkeypatch):
    """No Growth OS settings and no service keys leak in from the machine running the tests."""
    import os
    before = dict(os.environ)
    for var in GROWTH_OS_VARS + PAID_KEYS + LOCAL_VARS:
        monkeypatch.delenv(var, raising=False)
    yield
    for var in set(os.environ) - set(before):          # anything a test's code exported (load_config does)
        os.environ.pop(var, None)


@pytest.fixture
def outdir(tmp_path, monkeypatch):
    """A throwaway output folder in place of runs/."""
    import common
    out = tmp_path / "runs"
    out.mkdir()
    monkeypatch.setattr(common, "RUNS_DIR", out)
    # config.local.yaml (the machine's own keys and folders) is never read by a test
    real = common.load_config
    monkeypatch.setattr(common, "load_config", lambda *a, **k: real(*a, **{**k, "local_path": None}))
    return out


@pytest.fixture(scope="session")
def tiny_mp4(tmp_path_factory) -> bytes:
    """Half a second of a real 9:16 H.264 file when ffmpeg is here, else bytes that are not a video
    (the length and the aspect ratio are then null, as they should be)."""
    if shutil.which("ffmpeg") is None:
        return b"not a video" * 20
    out = tmp_path_factory.mktemp("media") / "tiny.mp4"
    done = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=108x192:r=10:d=0.5",
                           "-pix_fmt", "yuv420p", "-c:v", "libx264", str(out)], capture_output=True)
    return out.read_bytes() if done.returncode == 0 and out.is_file() else b"not a video" * 20


HAVE_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


class FakeGrowthOS:
    """A local stand-in for Growth OS: remembers every request and answers from a queue of
    (status, body) pairs; when the queue is empty it answers 200 {"status": "created"}."""

    def __init__(self):
        self.requests: list[dict] = []
        self.answers: list[tuple[int, object]] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw) if raw else None
                except ValueError:
                    body = raw.decode("utf-8", "replace")
                outer.requests.append({"path": self.path, "auth": self.headers.get("Authorization"),
                                       "type": self.headers.get("Content-Type"), "body": body})
                status, answer = outer.answers.pop(0) if outer.answers else (200, {"status": "created"})
                if callable(answer):
                    answer = answer(body)
                data = b"" if answer is None else json.dumps(answer).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def paths(self) -> list[str]:
        return [r["path"] for r in self.requests]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def growth_os_server(monkeypatch):
    from growth_os import client
    monkeypatch.setattr(client, "RETRY_WAIT", 0.0)
    server = FakeGrowthOS()
    yield server
    server.close()


def load_tool(name: str):
    """A file of tools/ as a module (tools/ is not a package)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


HAVE_GIT = shutil.which("git") is not None


def git(repo, *args: str) -> str:
    """One git command in a test's own repository. The machine's git settings (a signing key, a
    name) are kept out, so a commit works the same everywhere."""
    import os
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_TERMINAL_PROMPT": "0",
           "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout.strip()


def commit_files(repo, files: dict, message: str = "change") -> str:
    """Write the files (path -> text) into a test repository, commit them, return the commit."""
    for rel, text in files.items():
        path = Path(repo) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class Checkouts:
    """Three throwaway repositories for a test of the update: `seed` (where new commits are made),
    `origin` (the bare remote they are pushed to) and `work` (the rendering computer's checkout,
    a clone of origin). `folder` is where VidGen sits inside them: "" for VidGen's own repository,
    "vidgen" for the Growth OS layout."""

    STUB = "import sys\nsys.exit(0)\n"                    # stands in for the worker's --check in these repositories

    def __init__(self, base: Path, folder: str = ""):
        self.folder = folder
        self.seed, self.origin, self.work = base / "seed", base / "origin.git", base / "work"
        self.seed.mkdir(parents=True)
        git(self.seed, "init", "-q", "-b", "main")
        files = {self.inside("requirements.txt"): "PyYAML>=6.0\n", self.inside("ugc.py"): "VERSION = 1\n",
                 self.inside("tools/growth_os_worker.py"): self.STUB}
        if folder:
            files.update({"package.json": "{}\n", "requirements.txt": "not-vidgens\n"})
        commit_files(self.seed, files, "first")
        git(base, "clone", "-q", "--bare", str(self.seed), str(self.origin))
        git(self.seed, "remote", "add", "origin", str(self.origin))
        git(base, "clone", "-q", str(self.origin), str(self.work))

    def inside(self, rel: str) -> str:
        return f"{self.folder}/{rel}" if self.folder else rel

    @property
    def vidgen(self) -> Path:
        """VidGen's folder in the rendering computer's checkout."""
        return self.work / self.folder if self.folder else self.work

    def publish(self, files: dict, message: str = "newer") -> str:
        """A new commit on the remote's main. Paths are relative to the repository's top."""
        sha = commit_files(self.seed, files, message)
        git(self.seed, "push", "-q", "origin", "main")
        return sha

    def head(self) -> str:
        return git(self.work, "rev-parse", "HEAD")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")
