"""AI CLI process inventory, grouping, and idle detection."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

import psutil

from ..util import PROC_ERRORS

# Exact executable names are the safest signal for short or generic commands
# such as ``pi``, ``cn`` and ``vibe``.  Values are the stable family names
# exposed by ``cool procs --json``.  We check both the process name and argv[0]
# because Node-based CLIs commonly report their process name as ``node`` while
# preserving the launcher name in argv[0].
AI_EXECUTABLE_KINDS: dict[str, str] = {
    "droid": "droid",
    "codex": "codex",
    "claude": "claude",
    "openclaude": "openclaude",
    "opencode": "opencode",
    "nanobot": "nanobot",
    "hermes": "hermes",
    "gemini": "gemini",
    "aider": "aider",
    "cursor-agent": "cursor-agent",
    "copilot": "copilot",
    "windsurf": "windsurf",
    "qwen": "qwen",
    "kimi": "kimi",
    "goose": "goose",
    "aichat": "aichat",
    "cn": "continue",
    "amp": "amp",
    "crush": "crush",
    "grok": "grok",
    "mimo": "mimo",
    "ante": "ante",
    "pi": "pi",
    "omp": "omp",
    "agy": "antigravity",
    "kilo": "kilo",
    "kiro-cli": "kiro",
    "auggie": "auggie",
    "autohand": "autohand",
    "cline": "cline",
    "codebuff": "codebuff",
    "command-code": "command-code",
    "vibe": "mistral-vibe",
    "mistral-vibe": "mistral-vibe",
    "rovo": "rovo",
    "devin": "devin",
    "openclaw": "openclaw",
}
MUX_EXECUTABLE_KINDS: dict[str, str] = {
    "cmux": "cmux",
    "tmux": "tmux",
    "zellij": "zellij",
}
EXECUTABLE_KINDS = {**AI_EXECUTABLE_KINDS, **MUX_EXECUTABLE_KINDS}
AI_KINDS = set(AI_EXECUTABLE_KINDS.values())
MUX_KINDS = set(MUX_EXECUTABLE_KINDS.values())

# Package paths and distinctive wrapper markers catch Node/Python launchers and
# descendants whose executable name is generic. Keep these markers narrow:
# classification feeds autonomous reap rules, so speculative product-name
# substrings are less safe than an exact executable identity.
KIND_PATTERNS: list[tuple[str, tuple[str, ...]]] = [
    # --- Factory-first AI CLIs ---------------------------------------
    ("droid", ("droid",)),
    ("codex", ("codex",)),
    ("claude", ("claude",)),
    ("opencode", ("opencode",)),
    ("nanobot", ("nanobot",)),
    ("hermes", ("hermes",)),
    # --- Other popular AI CLIs / coding agents -----------------------
    ("gemini", ("@google/gemini", "gemini-cli", "/gemini", " gemini ")),
    ("aider", ("aider-chat", "/aider", " aider ")),
    ("cursor-agent", ("cursor-agent",)),
    ("copilot", (
        "github-copilot",
        "github.copilot",  # VS Code / Cursor extension id (e.g. github.copilot-1.0.0)
        "@github/copilot",
        "gh-copilot",
        "copilot-cli",
        "copilot-language-server",
        ".copilot/",
        "/copilot",
        " copilot ",
    )),
    ("windsurf", ("windsurf",)),
    ("qwen", ("@qwen-code/", "qwen-code", "qwen-coder", " qwen ")),
    ("kimi", ("@moonshot/", "kimi-cli", "kimi-code", "kimi-coder")),
    ("goose", ("block-goose", "goose-cli", "/goose", " goose ")),
    ("aichat", ("aichat",)),
    ("continue", ("@continuedev/", "continuedev", ".continue/")),
    ("amp", ("@sourcegraph/amp", "sourcegraph-amp")),
    ("crush", ("@charm/crush", "charmbracelet/crush")),
    ("pi", (
        "node_modules/@mariozechner/pi-coding-agent",
        "node_modules/@earendil-works/pi-coding-agent",
    )),
    ("omp", ("node_modules/oh-my-pi",)),
    ("auggie", ("node_modules/@augmentcode/auggie",)),
    ("mistral-vibe", ("site-packages/mistral_vibe", "site-packages/mistral-vibe")),
    # --- Multiplexers ------------------------------------------------
    ("cmux", ("cmux",)),
    ("tmux", ("tmux",)),
    ("zellij", ("zellij",)),
]


@dataclass
class ProcInfo:
    pid: int
    ppid: int
    kind: str
    name: str
    cmdline: str
    rss: int
    cpu_percent: float
    create_time: float
    age: float
    tty: str | None
    user: str

    # Set later by enrich_idle()
    idle_seconds: float | None = field(default=None)


def _executable_basename(value: str) -> str:
    """Return a normalized executable basename from a process-name/argv token."""
    return os.path.basename(value.strip().strip("\"'")).lower()


def _classify(name: str, cmdline: str) -> str | None:
    # Exact executable identity comes first. Do not scan arbitrary argv tokens:
    # a prompt or project path containing a short name like "pi" must not turn
    # an unrelated shell into an AI session.
    first_argv = cmdline.lstrip().split(maxsplit=1)[0] if cmdline.strip() else ""
    for candidate in (_executable_basename(name), _executable_basename(first_argv)):
        if candidate in EXECUTABLE_KINDS:
            return EXECUTABLE_KINDS[candidate]

    # Fall back to distinctive package/wrapper markers for generic node/python
    # processes and branded descendant helpers.
    hay = f" {name} {cmdline} ".lower()
    for kind, needles in KIND_PATTERNS:
        for needle in needles:
            if needle in hay:
                return kind
    return None


def collect(sample_interval: float = 0.25) -> list[ProcInfo]:
    """Return a list of processes classified into our known kinds.

    We sample CPU percent across a short interval to avoid the first-call
    psutil returning 0.0 for everything.
    """
    candidates: list[tuple[psutil.Process, str]] = []
    # NOTE: we intentionally *do not* pre-fetch "cmdline" via process_iter
    # attrs, because on macOS some sysctl calls raise SystemError which
    # would propagate out of the whole iterator. Instead we read cmdline
    # inside each per-process try block, which is guarded by PROC_ERRORS.
    for p in psutil.process_iter(["pid", "name"]):
        try:
            name = p.info["name"] or ""
            try:
                cmd = " ".join(p.cmdline() or [])
            except PROC_ERRORS:
                cmd = ""
            kind = _classify(name, cmd)
            if kind is None:
                continue
            candidates.append((p, kind))
            p.cpu_percent(None)  # prime CPU accounting
        except PROC_ERRORS:
            continue

    time.sleep(sample_interval)

    results: list[ProcInfo] = []
    now = time.time()
    ncpu = psutil.cpu_count(logical=True) or 1
    for p, kind in candidates:
        try:
            with p.oneshot():
                cpu = p.cpu_percent(None) / ncpu  # normalize to single-core %
                mem = p.memory_info().rss
                ct = p.create_time()
                ppid = p.ppid()
                username = p.username()
                name = p.name()
                try:
                    cmd = " ".join(p.cmdline())
                except PROC_ERRORS:
                    cmd = name
                try:
                    tty = p.terminal()
                except (*PROC_ERRORS, AttributeError):
                    tty = None
            results.append(
                ProcInfo(
                    pid=p.pid,
                    ppid=ppid,
                    kind=kind,
                    name=name,
                    cmdline=cmd,
                    rss=mem,
                    cpu_percent=cpu,
                    create_time=ct,
                    age=max(0.0, now - ct),
                    tty=tty,
                    user=username,
                )
            )
        except PROC_ERRORS:
            continue
    return results


def enrich_idle(procs: list[ProcInfo]) -> None:
    """Populate `idle_seconds` using the most recent mtime/atime of the
    controlling tty when available. This is a best-effort heuristic because
    macOS does not expose per-process "last activity" directly.

    A low CPU percent over our sample AND an old tty atime implies idle.
    """
    now = time.time()
    # All procs sharing a shell pipeline share a tty (one iTerm tab can
    # easily host 5+ AI CLIs). Cache the stat() so we don't redo it per
    # process — failure is cached as None so retries don't pile up either.
    _tty_cache: dict[str, tuple[float, float] | None] = {}
    for p in procs:
        candidates: list[float] = []
        if p.tty:
            tty_path = p.tty if p.tty.startswith("/") else f"/dev/{p.tty}"
            if tty_path in _tty_cache:
                cached = _tty_cache[tty_path]
            else:
                try:
                    st = os.stat(tty_path)
                    cached = (st.st_atime, st.st_mtime)
                except OSError:
                    cached = None
                _tty_cache[tty_path] = cached
            if cached is not None:
                candidates.append(now - cached[0])
                candidates.append(now - cached[1])
        # Fallback: if CPU is quiet, use a fraction of the process age so
        # newly spawned processes do not look idle for hours just because we
        # have no tty reading.
        if not candidates:
            if p.cpu_percent < 1.0:
                candidates.append(min(p.age, 600.0))  # cap at 10min
            else:
                candidates.append(0.0)
        p.idle_seconds = min(candidates) if candidates else None


def group_by_kind(procs: list[ProcInfo]) -> dict[str, list[ProcInfo]]:
    out: dict[str, list[ProcInfo]] = {}
    for p in procs:
        out.setdefault(p.kind, []).append(p)
    for v in out.values():
        v.sort(key=lambda x: (-x.rss, x.pid))
    return dict(sorted(out.items(), key=lambda kv: (-sum(p.rss for p in kv[1]), kv[0])))
