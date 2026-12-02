#!/usr/bin/env python3
"""
Haunted FS — Spectral Brain, Haunted Soundboard & Live Stitch Monitor Server.

Stitches deterministic C FUSE UnionFS syscalls directly to a local LLM
(LM Studio: Gemma 4B / Qwen) to provide real functional superpowers wrapped in
a subtle creepy layer + POSIX-pun soundboard:
  - /as-json/<file>     : Convert any real file on disk into valid JSON (pipe into jq!)
  - /explain/<file>     : Live forensic audit & explanation of any real file
  - /dream/<spec>.py    : Executable code synthesized on open() from the filename
  - /find/<concept>/    : Semantic search across real lower/upper files
  - /review/<file>      : Automatic AI diff-review comparing lower vs CoW upper
  - /graveyard/<file>   : Tombstone autopsies for .wh.* whiteout-deleted files
  - /triage/            : Write-to-Summon automated incident root-cause & patch
  - /ghosts/, /cursed/  : Classic haunted dreaming & cursed resurrections
"""

import asyncio
import difflib
import hashlib
import json
import os
import platform
import posixpath
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from aiohttp import ClientSession, ClientTimeout, WSMsgType, web

from sounds_gen import generate_all

ROOT_DIR = Path(__file__).resolve().parent.parent
SOUNDS_DIR = ROOT_DIR / "sounds"
DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"
INCIDENTS_DIR = ROOT_DIR / "demo_env" / "incidents"

LOWER_DIR = Path(os.environ.get("HAUNTED_LOWER_DIR", str(ROOT_DIR / "demo_env" / "lower"))).resolve()
UPPER_DIR = Path(os.environ.get("HAUNTED_UPPER_DIR", str(ROOT_DIR / "demo_env" / "upper"))).resolve()

LM_STUDIO_URL = os.environ.get("LM_STUDIO_URL", "http://localhost:1234/v1").rstrip("/")
LM_STUDIO_MODEL = os.environ.get("LM_STUDIO_MODEL", "")
LLM_TIMEOUT_SEC = float(os.environ.get("HAUNTED_LLM_TIMEOUT", "12.0"))
BRAIN_HOST = os.environ.get("HAUNTED_BRAIN_HOST", "127.0.0.1")
BRAIN_PORT = int(os.environ.get("HAUNTED_BRAIN_PORT", "1337"))

IGNORED_BASENAMES = {
    ".DS_Store",
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".git",
    ".svn",
    ".hg",
    ".gitkeep",
    "autorun.inf",
    "desktop.ini",
    "Thumbs.db",
    "HEAD",
    "config",
    "packed-refs",
    "mach_kernel",
    "Backups.backupdb",
}

EVENT_SOUND_MAP = {
    "COW": "cow_bull",
    "CAT": "cat_hiss",
    "READ_SPECTRAL": "cat_hiss",
    "READDIR_DREAM": "theremin_dream",
    "SEMANTIC_FIND": "theremin_dream",
    "SEMANTIC_TRANSFORM": "cat_hiss",
    "DREAM_CODE": "summon_gong",
    "COW_REVIEW": "cow_bull",
    "GRAVEYARD": "ghost_wail",
    "CD_GHOST": "door_creak",
    "UNLINK": "ghost_wail",
    "RESURRECT": "cursed_laugh",
    "CHMOD_777": "chmod_alarm",
    "SUMMON": "summon_gong",
    "CACHE_HIT": "posix_click",
}

# Top-level semantic + haunted virtual realms
SPECTRAL_REALMS = [
    "as-json",
    "explain",
    "dream",
    "find",
    "review",
    "graveyard",
    "triage",
    "ghosts",
    "cursed",
]


def is_noise_path(path: str) -> bool:
    parts = [p for p in path.split("/") if p]
    if not parts:
        return False
    for p in parts:
        if p in IGNORED_BASENAMES or p.startswith("._") or p.startswith(".wh."):
            return True
    return False


def normalize_path(path: str) -> str:
    if not path:
        return "/"
    norm = posixpath.normpath("/" + path.lstrip("/"))
    if not norm.startswith("/"):
        norm = "/" + norm
    return norm


def safe_resolve_under(base_dir: Path, rel_name: str) -> Path | None:
    """Resolve `rel_name` inside `base_dir`, blocking `..` and symlink escapes."""
    if not rel_name:
        return None
    cleaned = rel_name.lstrip("/")
    if not cleaned or "\x00" in cleaned:
        return None
    parts = Path(cleaned).parts
    if any(p in ("..", ".") for p in parts):
        return None
    try:
        base_root = base_dir.resolve()
        candidate = (base_root / cleaned).resolve(strict=False)
        if candidate == base_root or not candidate.is_relative_to(base_root):
            return None
        return candidate
    except Exception:
        return None


def sanitize_filename(name: str) -> str:
    stripped = name.strip().strip("`\"'*•- ")
    tokens = stripped.split()
    name = tokens[0] if tokens else ""
    name = name.strip("/")
    name = re.sub(r"[^a-zA-Z0-9._-]", "-", name)
    name = re.sub(r"-{2,}", "-", name).strip("-")
    if not name or name in (".", "..") or name.startswith("."):
        return ""
    return name[:64]


def strip_code_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```[a-zA-Z0-9_-]*\n(.*?)\n```$", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()
    return text


class SpectralBrain:
    def __init__(self) -> None:
        self.ws_clients: set[web.WebSocketResponse] = set()
        self.muted: bool = False
        self.detected_model: str = LM_STUDIO_MODEL or "unprobed"
        self.lm_online: bool = False
        self._last_lm_probe: float = 0.0
        self.last_fuse_contact_ts: float = 0.0

        self.dir_cache: dict[str, list[dict[str, str]]] = {
            "/": [{"name": r, "type": "D"} for r in SPECTRAL_REALMS],
            "/ghosts": [
                {"name": "why-did-prod-break.log", "type": "F"},
                {"name": "deleted-commit-confession.md", "type": "F"},
                {"name": "postmortems", "type": "D"},
            ],
            "/cursed": [
                {"name": "do-not-delete.txt", "type": "F"},
                {"name": "mutable-prophecy.log", "type": "F"},
            ],
            "/triage": [
                {"name": "README-drop-logs-here.txt", "type": "F"},
            ],
            "/dream": [
                {"name": "check-open-ports.py", "type": "F"},
                {"name": "parse-crash-log.py", "type": "F"},
                {"name": "healthcheck.sh", "type": "F"},
            ],
        }

        self.file_cache: dict[str, bytes] = {
            "/triage/README-drop-logs-here.txt": (
                b"=== HAUNTED FS :: WRITE-TO-SUMMON TRIAGE ===\n"
                b"Drop any real crash log or stack trace into /triage/:\n"
                b"  cp prod-crash.log /haunted/mnt/triage/\n\n"
                b"Automatically summons:\n"
                b"  - root-cause.md\n"
                b"  - suggested-fix.patch\n"
                b"  - blameless-postmortem.md\n"
            )
        }
        self.cursed_reads: dict[str, int] = {}
        self.triage_sources: dict[str, str] = {}
        self.triage_meta: dict[str, dict[str, str]] = {}
        self._triage_locks: dict[str, asyncio.Lock] = {}
        self.find_verdicts: dict[str, bytes] = {}
        self.shell_cwd: str = "/"

        self.stats = {
            "syscalls": 0,
            "cow_count": 0,
            "ghosts_dreamed": 0,
            "files_materialized": 0,
            "resurrections": 0,
            "summons": 0,
        }
        self.recent_syscalls: list[dict[str, Any]] = []
        self.recent_llm: list[dict[str, Any]] = []

    # --- Physical Layer Helpers (reading real lower/upper disk files) ---

    def _is_whiteouted(self, rel_name: str) -> bool:
        wh = UPPER_DIR / f".wh.{rel_name}"
        return wh.exists()

    def list_physical_files(self) -> list[str]:
        """List active real files across upper and lower (respecting .wh.* whiteouts)."""
        found: set[str] = set()
        for base in (UPPER_DIR, LOWER_DIR):
            if not base.exists():
                continue
            for p in base.iterdir():
                if p.is_file() and not is_noise_path(p.name):
                    if base == LOWER_DIR and self._is_whiteouted(p.name):
                        continue
                    found.add(p.name)
        return sorted(found)

    def read_physical_file(self, rel_name: str) -> tuple[str, str] | None:
        """Return (layer_name, text) for a real file in upper or lower, enforcing containment."""
        rel_name = rel_name.lstrip("/")
        if not rel_name or is_noise_path(rel_name):
            return None
        up = safe_resolve_under(UPPER_DIR, rel_name)
        if up is not None and up.is_file():
            return ("UPPER", up.read_text(errors="replace"))
        if not self._is_whiteouted(rel_name):
            lo = safe_resolve_under(LOWER_DIR, rel_name)
            if lo is not None and lo.is_file():
                return ("LOWER", lo.read_text(errors="replace"))
        return None

    def list_cow_modified_files(self) -> list[str]:
        """Files that exist in BOTH lower and upper (Copy-on-Write promoted)."""
        out = []
        if UPPER_DIR.exists() and LOWER_DIR.exists():
            for p in UPPER_DIR.iterdir():
                if p.is_file() and not is_noise_path(p.name) and (LOWER_DIR / p.name).is_file():
                    out.append(p.name)
        return sorted(out)

    def list_graveyard_files(self) -> list[str]:
        """Tombstones (.wh.<name>) in upper whose original still rests in lower."""
        out = []
        if UPPER_DIR.exists():
            for p in UPPER_DIR.iterdir():
                if p.name.startswith(".wh."):
                    orig = p.name[4:]
                    if orig and not orig.startswith("."):
                        out.append(f"{orig}.epitaph.md")
        return sorted(out)

    def is_cursed(self, path: str) -> bool:
        return path == "/cursed" or path.startswith("/cursed/")

    # --- Telemetry & Audio ---

    async def broadcast(self, payload: dict[str, Any]) -> None:
        dead = []
        msg = json.dumps(payload)
        for ws in list(self.ws_clients):
            try:
                await ws.send_str(msg)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.ws_clients.discard(ws)

    async def emit_syscall(
        self,
        op: str,
        path: str,
        layer: str = "SPECTRAL",
        detail: str = "",
        sound_event: str | None = None,
        latency_ms: float = 0.0,
    ) -> None:
        self.stats["syscalls"] += 1
        if op == "COW":
            self.stats["cow_count"] += 1
        elif op == "RESURRECT":
            self.stats["resurrections"] += 1
        elif op == "SUMMON":
            self.stats["summons"] += 1

        entry = {
            "kind": "syscall",
            "ts": datetime.now().strftime("%H:%M:%S.%f")[:-3],
            "op": op,
            "path": path,
            "layer": layer,
            "detail": detail,
            "latency_ms": round(latency_ms, 1),
            "sound": EVENT_SOUND_MAP.get(sound_event or op),
            "stats": dict(self.stats),
        }
        self.recent_syscalls.append(entry)
        self.recent_syscalls = self.recent_syscalls[-80:]
        await self.broadcast(entry)

        snd = EVENT_SOUND_MAP.get(sound_event or op, "")
        if snd:
            await self.play_sound(snd)

    async def emit_llm(
        self,
        action: str,
        path: str,
        prompt: str,
        output: str,
        latency_ms: float,
        used_fallback: bool = False,
    ) -> None:
        entry = {
            "kind": "llm",
            "ts": datetime.now().strftime("%H:%M:%S.%f")[:-3],
            "action": action,
            "path": path,
            "model": "offline-spirit-fallback" if used_fallback else self.detected_model,
            "prompt": prompt[:320],
            "output": output[:950],
            "latency_ms": round(latency_ms, 1),
            "fallback": used_fallback,
            "stats": dict(self.stats),
        }
        self.recent_llm.append(entry)
        self.recent_llm = self.recent_llm[-40:]
        await self.broadcast(entry)

    async def emit_tree(self) -> None:
        await self.broadcast({"kind": "tree", "tree": self.get_tree_snapshot()})

    async def play_sound(self, sound_id: str) -> None:
        if not sound_id:
            return
        wav_path = SOUNDS_DIR / f"{sound_id}.wav"
        await self.broadcast({"kind": "sound", "sound": sound_id, "muted": self.muted})
        if self.muted or not wav_path.exists():
            return
        try:
            if platform.system() == "Darwin":
                subprocess.Popen(["afplay", str(wav_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif platform.system() == "Linux":
                subprocess.Popen(["aplay", "-q", str(wav_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    # --- LM Studio Client ---

    async def probe_lm_studio(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and not self.lm_online and (now - self._last_lm_probe) < 30.0:
            return
        self._last_lm_probe = now
        try:
            timeout = ClientTimeout(total=1.5)
            async with ClientSession(timeout=timeout) as session:
                async with session.get(f"{LM_STUDIO_URL}/models") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        models = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
                        if models:
                            if LM_STUDIO_MODEL and LM_STUDIO_MODEL in models:
                                self.detected_model = LM_STUDIO_MODEL
                            else:
                                # Prefer smaller fast models (4b/3b/2b/1b) before larger ones
                                fast = [m for m in models if any(t in m.lower() for t in ("4b", "3b", "2b", "1b", "mini", "small"))]
                                preferred = fast or [m for m in models if "gemma" in m.lower() or "qwen" in m.lower()]
                                self.detected_model = preferred[0] if preferred else models[0]
                            self.lm_online = True
                            return
        except Exception:
            pass
        self.lm_online = False

    async def ask_llm(self, system_prompt: str, user_prompt: str, max_tokens: int = 420, temp: float = 0.4) -> tuple[str, bool, float]:
        t0 = time.perf_counter()
        if not self.lm_online:
            await self.probe_lm_studio(force=False)

        if self.lm_online:
            try:
                timeout = ClientTimeout(total=LLM_TIMEOUT_SEC)
                payload = {
                    "model": self.detected_model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": temp,
                    "max_tokens": max_tokens,
                }
                async with ClientSession(timeout=timeout) as session:
                    async with session.post(f"{LM_STUDIO_URL}/chat/completions", json=payload) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            content = data["choices"][0]["message"]["content"].strip()
                            dt = (time.perf_counter() - t0) * 1000
                            return content, False, dt
            except Exception:
                self.lm_online = False
                self._last_lm_probe = time.monotonic()

        dt = (time.perf_counter() - t0) * 1000
        return "", True, dt

    # --- 4 Functional Semantic Realms (Wrapped in a Creepy Layer) ---

    async def handle_as_json(self, filename: str) -> bytes:
        res = self.read_physical_file(filename)
        if not res:
            return json.dumps({"error": f"No physical file '{filename}' found in lower/upper"}, indent=2).encode() + b"\n"
        layer, text = res

        sys_prompt = (
            "You are Haunted FS's semantic parser. Convert the input file into clean, STRICT, VALID JSON "
            "(compatible with `jq`). Include a top-level `_haunted_meta` object with `source_file`, `severity`, "
            "and a brief eerie one-line `omen`, plus structured data fields extracted accurately from the file. "
            "Output ONLY valid raw JSON with NO markdown fences."
        )
        user_prompt = f"File: {filename} (layer={layer})\n\n{text[:3000]}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=500, temp=0.2)
        cleaned = strip_code_fences(raw)

        parsed = None
        if not used_fb and cleaned:
            try:
                parsed = json.loads(cleaned)
            except Exception:
                parsed = None

        if parsed is None:
            used_fb = True
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            parsed = {
                "_haunted_meta": {
                    "source_file": filename,
                    "layer": layer,
                    "omen": "The logs whisper of exhausted pools and forgotten timeouts.",
                },
                "line_count": len(lines),
                "entries": [{"line": i + 1, "raw": ln} for i, ln in enumerate(lines[:25])],
            }

        out = (json.dumps(parsed, indent=2) + "\n").encode("utf-8")
        self.stats["files_materialized"] += 1
        await self.emit_syscall("READ", f"/as-json/{filename}", "SPECTRAL", f"JSON shift ({len(out)}B)", "SEMANTIC_TRANSFORM", dt)
        await self.emit_llm("AS-JSON TRANSFORM", f"/as-json/{filename}", user_prompt, out.decode(), dt, used_fb)
        return out

    async def handle_explain(self, filename: str) -> bytes:
        res = self.read_physical_file(filename)
        if not res:
            return f"# Spectral Forensics: {filename}\nFile not found in lower/upper.\n".encode()
        layer, text = res

        sys_prompt = (
            "You are Haunted FS, a systems forensics daemon. Produce a genuinely useful, concise technical "
            "audit of the provided file (what it does, concrete bugs/risks/misconfigurations, and exact fixes). "
            "Wrap the headings in a subtle eerie forensic tone (e.g. 'Forensic Dossier', 'Detected Anomalies', 'Exorcism Steps'). "
            "Keep it crisp and actionable."
        )
        user_prompt = f"Audit file: {filename} (layer={layer})\n\n{text[:3000]}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=450, temp=0.35)

        if used_fb or not raw:
            used_fb = True
            raw = (
                f"# Spectral Forensic Dossier :: {filename}\n"
                f"_Source layer: {layer} | Size: {len(text)} bytes_\n\n"
                f"## Detected Anomalies\n"
                f"- Scanned {len(text.splitlines())} lines of `{filename}`.\n"
                f"- Look for unbounded waits (`timeout: 0`), missing eviction policies, or null-dereference retries.\n\n"
                f"## Exorcism Steps\n"
                f"- Set explicit timeouts and circuit breakers.\n"
                f"- Start LM Studio on `{LM_STUDIO_URL}` for deep Gemma 4B / Qwen line-by-line analysis.\n"
            )

        out = (raw.rstrip() + "\n").encode("utf-8")
        self.stats["files_materialized"] += 1
        await self.emit_syscall("READ", f"/explain/{filename}", "SPECTRAL", f"forensic audit ({len(out)}B)", "SEMANTIC_TRANSFORM", dt)
        await self.emit_llm("EXPLAIN AUDIT", f"/explain/{filename}", user_prompt, raw, dt, used_fb)
        return out

    async def handle_dream_code(self, filename: str) -> bytes:
        full_path = f"/dream/{filename}"
        if full_path in self.file_cache:
            await self.emit_syscall("READ", full_path, "CACHE", f"cached dream ({len(self.file_cache[full_path])}B)", "CACHE_HIT")
            return self.file_cache[full_path]

        ext = os.path.splitext(filename)[1].lower()
        lang = "Python 3 (stdlib only)" if ext == ".py" else ("POSIX bash" if ext == ".sh" else "plain text")

        sys_prompt = (
            f"You are Haunted FS's code-summoning engine. The filename IS the specification. "
            f"Generate clean, directly executable {lang} code that fulfills the filename's purpose. "
            f"Include a brief eerie 1-line comment header at the top (e.g. '# Summoned from the ether by Haunted FS'). "
            f"Output ONLY raw runnable source code with NO markdown code fences or prose."
        )
        user_prompt = f"Synthesize runnable file: {filename}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=450, temp=0.3)
        cleaned = strip_code_fences(raw)

        if used_fb or not cleaned:
            used_fb = True
            if ext == ".sh":
                cleaned = (
                    "#!/usr/bin/env bash\n"
                    f"# Summoned from the ether by Haunted FS :: {filename}\n"
                    "echo '[haunted-fs] Ritual healthcheck passed at' \"$(date)\"\n"
                )
            else:
                cleaned = (
                    "#!/usr/bin/env python3\n"
                    f"# Summoned from the ether by Haunted FS :: {filename}\n"
                    "import os, sys, datetime\n\n"
                    "def main():\n"
                    f"    print(f'[haunted-fs] Executing dreamed script {filename} @ {{datetime.datetime.now().isoformat()}}')\n"
                    "    print('Args:', sys.argv[1:])\n\n"
                    "if __name__ == '__main__':\n"
                    "    main()\n"
                )

        out = (cleaned.rstrip() + "\n").encode("utf-8")
        self.file_cache[full_path] = out
        self.stats["files_materialized"] += 1
        # Track in /dream listing
        dream_list = self.dir_cache.setdefault("/dream", [])
        if not any(e["name"] == filename for e in dream_list):
            dream_list.append({"name": filename, "type": "F"})

        await self.emit_syscall("READ", full_path, "SPECTRAL", f"dreamed runnable {lang} ({len(out)}B)", "DREAM_CODE", dt)
        await self.emit_llm("DREAM CODE", full_path, user_prompt, cleaned, dt, used_fb)
        await self.emit_tree()
        return out

    async def handle_semantic_find(self, query: str) -> list[dict[str, str]]:
        """Scan real physical files semantically for `query` and return matches + _verdict.md."""
        files = self.list_physical_files()
        if not files:
            return [{"name": "_verdict.md", "type": "F"}]

        corpus_parts = []
        for fname in files[:12]:
            res = self.read_physical_file(fname)
            if res:
                corpus_parts.append(f"=== FILE: {fname} ===\n{res[1][:700]}")
        corpus = "\n\n".join(corpus_parts)

        sys_prompt = (
            "You are Haunted FS's semantic search engine. Given a search concept and a set of real files, "
            "identify which files semantically relate to the concept (even if exact keywords differ). "
            "Reply with JSON ONLY: {\"matches\": [\"file1\"], \"verdict\": \"concise 2-4 line forensic explanation with a subtle eerie tone\"}."
        )
        user_prompt = f"Search concept: {query.replace('-', ' ')}\n\n{corpus}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=260, temp=0.2)

        matches: list[str] = []
        verdict = ""
        if not used_fb and raw:
            try:
                data = json.loads(strip_code_fences(raw))
                matches = [m for m in data.get("matches", []) if m in files]
                verdict = data.get("verdict", "")
            except Exception:
                used_fb = True

        if used_fb or not verdict:
            used_fb = True
            tokens = [t.lower() for t in re.split(r"[^a-zA-Z0-9]+", query) if len(t) > 2]
            for fname in files:
                res = self.read_physical_file(fname)
                hay = (fname + "\n" + (res[1] if res else "")).lower()
                if not tokens or any(tok in hay for tok in tokens):
                    matches.append(fname)
            verdict = (
                f"# Semantic Seance Verdict :: `{query}`\n"
                f"Matched {len(matches)}/{len(files)} physical files: {', '.join(matches) or 'none'}.\n"
                f"(Connect LM Studio for deep semantic concept matching.)\n"
            )
        else:
            verdict = f"# Semantic Seance Verdict :: `{query}`\nMatches: {', '.join(matches) or 'none'}\n\n{verdict}\n"

        self.find_verdicts[query] = verdict.encode("utf-8")
        entries = [{"name": m, "type": "F"} for m in matches] + [{"name": "_verdict.md", "type": "F"}]
        self.dir_cache[f"/find/{query}"] = entries
        await self.emit_syscall("READDIR", f"/find/{query}", "SPECTRAL", f"semantic match: {len(matches)} files", "SEMANTIC_FIND", dt)
        await self.emit_llm("SEMANTIC FIND", f"/find/{query}", f"concept={query}", verdict, dt, used_fb)
        await self.emit_tree()
        return entries

    async def handle_cow_review(self, filename: str) -> bytes:
        lo = safe_resolve_under(LOWER_DIR, filename)
        up = safe_resolve_under(UPPER_DIR, filename)
        if not (lo and up and lo.is_file() and up.is_file()):
            return f"# CoW Review :: {filename}\nNo Copy-on-Write diff found (edit `{filename}` first to trigger CoW!).\n".encode()

        diff_lines = list(
            difflib.unified_diff(
                lo.read_text(errors="replace").splitlines(keepends=True),
                up.read_text(errors="replace").splitlines(keepends=True),
                fromfile=f"lower/{filename}",
                tofile=f"upper/{filename}",
            )
        )
        diff_text = "".join(diff_lines) or "(No byte differences yet)"

        sys_prompt = (
            "You are Haunted FS's Copy-on-Write code reviewer. Review the unified diff between the immutable "
            "lower layer and the CoW upper layer. Give concrete, helpful engineering feedback (risks, regressions, "
            "suggestions) wrapped in a subtle eerie 'CoW Autopsy' framing."
        )
        user_prompt = f"Diff for {filename}:\n\n{diff_text[:3000]}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=400, temp=0.3)

        if used_fb or not raw:
            used_fb = True
            raw = (
                f"# CoW Autopsy & Diff Review :: {filename}\n\n"
                f"```diff\n{diff_text[:1200]}\n```\n\n"
                f"## Verdict\n"
                f"- Copy-on-Write preserved the immutable `lower/{filename}` intact while isolating edits in `upper/{filename}`.\n"
                f"- Start LM Studio for live Gemma 4B / Qwen code review comments.\n"
            )

        out = (raw.rstrip() + "\n").encode("utf-8")
        await self.emit_syscall("READ", f"/review/{filename}", "SPECTRAL", "CoW diff review", "COW_REVIEW", dt)
        await self.emit_llm("COW DIFF REVIEW", f"/review/{filename}", diff_text[:300], raw, dt, used_fb)
        return out

    async def handle_graveyard_epitaph(self, epitaph_name: str) -> bytes:
        orig = epitaph_name[:-len(".epitaph.md")] if epitaph_name.endswith(".epitaph.md") else epitaph_name
        lo = safe_resolve_under(LOWER_DIR, orig)
        body = lo.read_text(errors="replace") if (lo and lo.is_file()) else "(Body vanished before burial)"

        sys_prompt = (
            "You are Haunted FS's Graveyard Keeper. A file was deleted via a UnionFS `.wh.` whiteout tombstone. "
            "Write a short, genuinely informative impact summary of what was in this deleted file (so an engineer "
            "knows if deleting it was safe), wrapped as a concise eerie Tombstone Epitaph."
        )
        user_prompt = f"Deleted file: {orig}\nOriginal lower-layer contents:\n{body[:2500]}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=300, temp=0.4)

        if used_fb or not raw:
            used_fb = True
            raw = (
                f"# 🪦 Tombstone Epitaph :: `{orig}`\n"
                f"_Masked by whiteout `upper/.wh.{orig}` — original bytes still rest safely in `lower/{orig}`._\n\n"
                f"## What Was Lost\n"
                f"- Size: {len(body)} bytes ({len(body.splitlines())} lines)\n"
                f"- First line: `{body.splitlines()[0][:100] if body.splitlines() else '(empty)'}`\n\n"
                f"## Resurrection\n"
                f"Remove `upper/.wh.{orig}` to restore `{orig}` to the living filesystem.\n"
            )

        out = (raw.rstrip() + "\n").encode("utf-8")
        await self.emit_syscall("READ", f"/graveyard/{epitaph_name}", "SPECTRAL", f"autopsy of {orig}", "GRAVEYARD", dt)
        await self.emit_llm("GRAVEYARD EPITAPH", f"/graveyard/{epitaph_name}", f"deleted={orig}", raw, dt, used_fb)
        return out

    # --- Core Readdir / Materialize / Summon / Getattr ---

    def _fallback_readdir(self, path: str) -> list[dict[str, str]]:
        slug = path.strip("/").replace("/", "-") or "root"
        return [
            {"name": f"{slug}-incident-report.md", "type": "F"},
            {"name": f"whispered-{slug}.log", "type": "F"},
            {"name": "cursed-stacktrace.txt", "type": "F"},
            {"name": "deeper-abyss", "type": "D"},
        ]

    def _fallback_read(self, path: str, siblings: str, extra_context: str = "", meta: dict[str, str] | None = None) -> str:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        name = os.path.basename(path)
        meta = meta or {}
        src_path = meta.get("source_path", "(uploaded triage log)")
        digest = meta.get("sha256", "n/a")
        joined = extra_context.lower()

        if name == "root-cause.md" and extra_context:
            lines = [ln.strip() for ln in extra_context.splitlines() if ln.strip()]
            hypotheses = []
            if "pool" in joined or "timeout" in joined:
                hypotheses.append("- **Hypothesis (Connection Pool Exhaustion):** Unbounded acquire wait (`db_acquire_timeout_ms: 0`) allowed requests to exhaust all 100 connections and stall upstream workers.")
            if "oom" in joined or "137" in joined or "memory" in joined or "rss" in joined or "noeviction" in joined:
                hypotheses.append("- **Hypothesis (Unbounded Cache Memory / OOMKill):** Keys written with `TTL=-1` under `maxmemory-policy=noeviction` exhausted container memory, triggering `OOMKilled` (exit 137).")
            if "nullpointer" in joined or "npe" in joined or "refundcontext" in joined or "retry" in joined:
                hypotheses.append("- **Hypothesis (Null Dereference on Retry):** Clearing `refundContext` during rollback left retry #5 dereferencing a null reference at `PaymentProcessor.java:214`.")
            if not hypotheses:
                hypotheses.append(f"- **Hypothesis (Primary Error Signal):** Failure originated near `{lines[0][:120] if lines else 'unstructured log'}`.")
            return (
                f"# Spectral Root Cause Dossier\n"
                f"**Provenance:** Source `{src_path}` (sha256 `{digest}`, {len(extra_context)}B) | Mode: Deterministic Offline Fallback | {ts}\n\n"
                f"## Fact (Observed Log Evidence)\n"
                + "\n".join(f"- `{ln[:140]}`" for ln in lines[:4])
                + "\n\n## Hypothesis (Generated Analysis)\n"
                + "\n".join(hypotheses)
                + "\n\n## Recommended Review Workflow\n"
                f"1. Verify the observed log lines against `{src_path}`.\n"
                f"2. Inspect `suggested-fix.patch` (**recommendation only — review before applying**).\n"
            )
        if name == "suggested-fix.patch":
            header = (
                f"# ⚠️ RECOMMENDATION ONLY — REVIEW BEFORE APPLYING\n"
                f"# Provenance: source={src_path} sha256={digest} generated_at={ts}\n"
            )
            if "noeviction" in joined or "ttl=-1" in joined or "oomkilled" in joined:
                return (
                    header
                    + "--- a/config/redis.conf\n+++ b/config/redis.conf\n@@ -12,2 +12,3 @@\n"
                    "-maxmemory-policy noeviction\n"
                    "+maxmemory-policy allkeys-lru\n"
                    "+# Enforce default TTL on session:promo-* keys (e.g., 3600s)\n"
                )
            if "nullpointer" in joined or "refundcontext" in joined:
                return (
                    header
                    + "--- a/src/PaymentProcessor.java\n+++ b/src/PaymentProcessor.java\n@@ -211,4 +211,7 @@ public class PaymentProcessor {\n"
                    "     public void retryRefund(RetryEvent ev) {\n"
                    "+        if (this.refundContext == null) {\n"
                    "+            this.refundContext = loadRefundContext(ev.chargeId());\n"
                    "+        }\n"
                    "         gateway.refund(this.refundContext);\n"
                    "     }\n"
                )
            return (
                header
                + "--- a/service-config.yaml\n+++ b/service-config.yaml\n@@ -4,2 +4,2 @@\n"
                "-db_acquire_timeout_ms: 0\n"
                "+db_acquire_timeout_ms: 3000\n"
            )
        if "why-did-prod-break" in path:
            return (
                f"[{ts}] [FATAL] [ghost-daemon] Production broke at 03:14:15 UTC.\n"
                f"[{ts}] [ERROR] ConnectionPoolExhausted: 10,000 zombie goroutines refused to die.\n"
                f"[{ts}] [WARN]  `db_acquire_timeout_ms: 0` turned a hiccup into a full cascade.\n"
            )
        return f"# {path}\nMaterialized by Haunted FS @ {ts}\nSiblings: {siblings or '(none)'}\n"

    async def dream_readdir(self, path: str, siblings: str = "") -> list[dict[str, str]]:
        path = normalize_path(path)
        if is_noise_path(path):
            return []

        # Dynamic semantic realms over REAL physical files
        if path in ("/as-json", "/explain"):
            entries = [{"name": f, "type": "F"} for f in self.list_physical_files()]
            self.dir_cache[path] = entries
            await self.emit_syscall("READDIR", path, "SPECTRAL", f"{len(entries)} live views", "CACHE_HIT")
            return entries

        if path == "/review":
            entries = [{"name": f, "type": "F"} for f in self.list_cow_modified_files()]
            self.dir_cache[path] = entries
            await self.emit_syscall("READDIR", path, "UPPER", f"{len(entries)} CoW diffs", "CACHE_HIT")
            return entries

        if path == "/graveyard":
            entries = [{"name": f, "type": "F"} for f in self.list_graveyard_files()]
            self.dir_cache[path] = entries
            await self.emit_syscall("READDIR", path, "UPPER", f"{len(entries)} tombstones", "GRAVEYARD" if entries else "CACHE_HIT")
            return entries

        if path == "/find":
            entries = [
                {"name": "timeout-bugs", "type": "D"},
                {"name": "memory-leaks", "type": "D"},
                {"name": "null-pointer", "type": "D"},
            ]
            self.dir_cache[path] = entries
            return entries

        if path.startswith("/find/"):
            query = path[len("/find/"):].strip("/")
            return await self.handle_semantic_find(query)

        if path in self.dir_cache:
            await self.emit_syscall("READDIR", path, "CACHE", f"{len(self.dir_cache[path])} entries", "CACHE_HIT")
            return self.dir_cache[path]

        sys_prompt = (
            "You are Haunted FS, a spooky yet practical Linux FUSE filesystem. "
            "Given a directory path and existing sibling files, invent 5 plausible filenames "
            "(4 files, 1 subdir) fitting this directory. Reply ONLY with lines `F:name.ext` or `D:dirname`."
        )
        user_prompt = f"Directory path: {path}\nPhysical siblings: {siblings or 'none'}"
        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=140, temp=0.8)

        entries: list[dict[str, str]] = []
        if not used_fb and raw:
            seen = set()
            for line in raw.splitlines():
                line = line.strip()
                if not line:
                    continue
                kind = "D" if line.upper().startswith("D:") else "F"
                cand = line[2:] if len(line) > 2 and line[1] == ":" else line
                clean = sanitize_filename(cand)
                if clean and clean not in seen:
                    seen.add(clean)
                    entries.append({"name": clean, "type": kind})
                if len(entries) >= 6:
                    break

        if not entries:
            entries = self._fallback_readdir(path)
            used_fb = True

        self.dir_cache[path] = entries
        self.stats["ghosts_dreamed"] += len(entries)
        await self.emit_syscall("READDIR", path, "SPECTRAL", f"dreamed {len(entries)} ghosts", "READDIR_DREAM", dt)
        await self.emit_llm("READDIR DREAM", path, user_prompt, "\n".join(f"{e['type']}:{e['name']}" for e in entries), dt, used_fb)
        await self.emit_tree()
        return entries

    async def materialize_file(self, path: str, siblings: str = "") -> bytes:
        path = normalize_path(path)
        if is_noise_path(path):
            return b""

        # Route the 4 Functional Semantic Realms first!
        if path.startswith("/as-json/"):
            return await self.handle_as_json(path[len("/as-json/"):])
        if path.startswith("/explain/"):
            return await self.handle_explain(path[len("/explain/"):])
        if path.startswith("/dream/"):
            return await self.handle_dream_code(path[len("/dream/"):])
        if path.startswith("/review/"):
            return await self.handle_cow_review(path[len("/review/"):])
        if path.startswith("/graveyard/"):
            return await self.handle_graveyard_epitaph(path[len("/graveyard/"):])
        if path.startswith("/find/"):
            rest = path[len("/find/"):]
            parts = rest.split("/", 1)
            if len(parts) == 2:
                query, fname = parts
                if fname == "_verdict.md":
                    if query not in self.find_verdicts:
                        await self.handle_semantic_find(query)
                    return self.find_verdicts.get(query, b"# No verdict yet\n")
                res = self.read_physical_file(fname)
                if res:
                    await self.emit_syscall("READ", path, res[0], "semantic find passthrough", "CACHE_HIT")
                    return res[1].encode("utf-8")

        cursed = self.is_cursed(path)
        if path in self.file_cache and not cursed:
            await self.emit_syscall("READ", path, "CACHE", f"{len(self.file_cache[path])}B cached", "CACHE_HIT")
            return self.file_cache[path]

        if path in self.file_cache and cursed:
            count = self.cursed_reads.get(path, 1) + 1
            self.cursed_reads[path] = count
            haunt = f"\n[CURSED MUTATION #{count} @ {datetime.now().strftime('%H:%M:%S')}] The bytes shifted when you blinked.\n".encode()
            self.file_cache[path] = self.file_cache[path] + haunt
            await self.emit_syscall("READ", path, "CURSED", f"mutated read #{count}", "RESURRECT")
            return self.file_cache[path]

        parent = normalize_path(os.path.dirname(path))
        triage_ctx = self.triage_sources.get(parent, "")
        triage_meta = self.triage_meta.get(parent, {})
        base = os.path.basename(path)

        if base == "root-cause.md" and triage_ctx:
            sys_prompt = (
                "You are Haunted FS, an on-call incident forensics daemon. "
                "Analyze the incident log and output two strictly separated markdown sections: "
                "`## Fact (Observed Log Evidence)` (citing exact observed lines) and "
                "`## Hypothesis (Generated Analysis)` (probable root cause & verification steps). "
                "Be concise and never claim certainty beyond the log evidence. No markdown code fences."
            )
        elif base == "suggested-fix.patch" and triage_ctx:
            sys_prompt = (
                "You are Haunted FS, an on-call patch recommender. "
                "Propose a minimal unified diff (`--- a/...` / `+++ b/...`) addressing the incident log. "
                "Output ONLY the raw unified diff with NO markdown code fences."
            )
        else:
            sys_prompt = (
                "You are Haunted FS, a POSIX FUSE filesystem backed by a local LLM. "
                "Generate useful, realistic, subtly eerie raw file contents based on the file path and context (10-18 lines). "
                "Output ONLY raw file text with NO markdown fences."
            )

        user_prompt = f"File path: {path}\nSiblings: {siblings or 'none'}"
        if triage_ctx:
            user_prompt += f"\n\nReal uploaded evidence ({triage_meta.get('source_path', parent)}):\n{triage_ctx[:2200]}"

        raw, used_fb, dt = await self.ask_llm(sys_prompt, user_prompt, max_tokens=420, temp=0.4 if triage_ctx else 0.65)
        if used_fb or not raw:
            raw = self._fallback_read(path, siblings, triage_ctx, triage_meta)
            used_fb = True
        else:
            raw = strip_code_fences(raw)
            if base == "root-cause.md" and triage_ctx:
                prov = (
                    f"# Spectral Root Cause Dossier\n"
                    f"**Provenance:** Source `{triage_meta.get('source_path', parent)}` "
                    f"(sha256 `{triage_meta.get('sha256', 'n/a')}`, {len(triage_ctx)}B) | Mode: Live Local LLM\n\n"
                )
                if "Provenance:" not in raw:
                    raw = prov + raw
            elif base == "suggested-fix.patch" and triage_ctx:
                guard = (
                    f"# ⚠️ RECOMMENDATION ONLY — REVIEW BEFORE APPLYING\n"
                    f"# Provenance: source={triage_meta.get('source_path', parent)} sha256={triage_meta.get('sha256', 'n/a')} mode=live-local-llm\n"
                )
                if "REVIEW BEFORE APPLYING" not in raw:
                    raw = guard + raw

        content = (raw.rstrip() + "\n").encode("utf-8")
        self.file_cache[path] = content
        self.cursed_reads[path] = 1
        self.stats["files_materialized"] += 1

        parent_list = self.dir_cache.setdefault(parent, [])
        if not any(e["name"] == base for e in parent_list):
            parent_list.append({"name": base, "type": "F"})

        await self.emit_syscall("READ", path, "SPECTRAL", f"materialized {len(content)}B", "READ_SPECTRAL", dt)
        await self.emit_llm("CAT MATERIALIZE", path, user_prompt, raw, dt, used_fb)
        await self.emit_tree()
        return content

    async def summon_triage(self, path: str, body: str, source_path: str | None = None) -> list[str]:
        path = normalize_path(path)
        parent = normalize_path(os.path.dirname(path))
        trimmed = body[:4000]
        self.triage_sources[parent] = trimmed
        self.triage_meta[parent] = {
            "source_path": source_path or path,
            "sha256": hashlib.sha256(trimmed.encode("utf-8", errors="replace")).hexdigest()[:12],
            "byte_len": str(len(trimmed)),
        }

        derived = ["root-cause.md", "suggested-fix.patch", "blameless-postmortem.md"]
        entries = self.dir_cache.setdefault(parent, [])
        for name in derived:
            if not any(e["name"] == name for e in entries):
                entries.append({"name": name, "type": "F"})
            self.file_cache.pop(f"{parent.rstrip('/')}/{name}", None)

        await self.emit_syscall("SUMMON", path, "SPECTRAL", f"summoned {', '.join(derived)}", "SUMMON")
        await self.emit_tree()
        return derived

    def getattr_info(self, path: str) -> tuple[str, int] | None:
        path = normalize_path(path)
        if is_noise_path(path):
            return None
        parts = [p for p in path.split("/") if p]
        if not parts:
            return ("D", 4096)

        realm = parts[0]
        if len(parts) == 1 and realm in SPECTRAL_REALMS:
            return ("D", 4096)

        if realm in ("as-json", "explain") and len(parts) == 2:
            if self.read_physical_file(parts[1]) is not None:
                return ("F", 2048)
            return None

        if realm == "dream" and len(parts) == 2:
            cached = self.file_cache.get(path)
            return ("F", len(cached) if cached else 1024)

        if realm == "find":
            if len(parts) == 2:
                return ("D", 4096)
            if len(parts) == 3:
                return ("F", 2048)

        if realm == "review" and len(parts) == 2:
            if parts[1] in self.list_cow_modified_files():
                return ("F", 2048)
            return None

        if realm == "graveyard" and len(parts) == 2:
            if parts[1] in self.list_graveyard_files():
                return ("F", 2048)
            return None

        if path in self.dir_cache:
            return ("D", 4096)
        if path in self.file_cache:
            return ("F", len(self.file_cache[path]))

        parent = normalize_path(os.path.dirname(path))
        base = os.path.basename(path)
        if parent in self.dir_cache:
            for e in self.dir_cache[parent]:
                if e["name"] == base:
                    return (e["type"], 4096 if e["type"] == "D" else 512)

        if realm in SPECTRAL_REALMS:
            return ("F", 512) if "." in base else ("D", 4096)

        return None

    def get_tree_snapshot(self) -> dict[str, Any]:
        dirs = dict(self.dir_cache)
        phys = self.list_physical_files()
        dirs["/ (physical)"] = [{"name": f, "type": "F"} for f in phys]
        dirs["/as-json"] = [{"name": f, "type": "F"} for f in phys]
        dirs["/explain"] = [{"name": f, "type": "F"} for f in phys]
        dirs["/review"] = [{"name": f, "type": "F"} for f in self.list_cow_modified_files()]
        dirs["/graveyard"] = [{"name": f, "type": "F"} for f in self.list_graveyard_files()]
        return {
            "dirs": dirs,
            "materialized": sorted(self.file_cache.keys()),
            "upper": self.list_cow_modified_files(),
        }


brain = SpectralBrain()


# --- C FUSE Bridge HTTP Handlers ---

async def handle_fuse_getattr(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    path = normalize_path(request.query.get("path", "/"))
    info = brain.getattr_info(path)
    if info is None:
        return web.Response(status=404, text="ENOENT")
    kind, size = info
    if kind == "D" and path not in brain.dir_cache and path != "/":
        await brain.emit_syscall("LOOKUP", path, "SPECTRAL", "entering realm", "CD_GHOST")
    return web.Response(text=f"{kind}:{size}")


async def handle_fuse_readdir(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    path = normalize_path(request.query.get("path", "/"))
    siblings = request.query.get("siblings", "")
    entries = await brain.dream_readdir(path, siblings)
    return web.Response(text="\n".join(f"{e['type']}:{e['name']}" for e in entries))


async def handle_fuse_read(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    path = normalize_path(request.query.get("path", "/"))
    siblings = request.query.get("siblings", "")
    if path.startswith("/triage/"):
        parent = normalize_path(os.path.dirname(path))
        lock = brain._triage_locks.setdefault(parent, asyncio.Lock())
        async with lock:
            content = await brain.materialize_file(path, siblings)
    else:
        content = await brain.materialize_file(path, siblings)
    return web.Response(body=content, content_type="application/octet-stream")


async def handle_fuse_event(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    op = request.query.get("op", "SYSCALL").upper()
    path = normalize_path(request.query.get("path", "/"))
    layer = request.query.get("layer", "POSIX").upper()
    detail = request.query.get("detail", "")
    sound = request.query.get("sound", "") or None
    await brain.emit_syscall(op, path, layer, detail, sound)
    if op in ("COW", "UNLINK", "CREATE"):
        await brain.emit_tree()
    return web.Response(text="OK")


async def handle_fuse_summon(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    path = normalize_path(request.query.get("path", "/triage/uploaded.log"))
    body = await request.text()
    parent = normalize_path(os.path.dirname(path))
    lock = brain._triage_locks.setdefault(parent, asyncio.Lock())
    async with lock:
        derived = await brain.summon_triage(path, body)
    return web.Response(text="\n".join(derived))


async def handle_fuse_unlink(request: web.Request) -> web.Response:
    brain.last_fuse_contact_ts = time.time()
    path = normalize_path(request.query.get("path", "/"))
    if brain.is_cursed(path):
        prev = brain.file_cache.get(path, b"You thought you could delete me.\n")
        brain.file_cache[path] = prev + f"\n[RESURRECTED @ {datetime.now().strftime('%H:%M:%S')}] Nice try. rm cannot kill what is already dead.\n".encode()
        await brain.emit_syscall("RESURRECT", path, "CURSED", "refused unlink — resurrected!", "RESURRECT")
        return web.Response(text="RESURRECT")
    brain.file_cache.pop(path, None)
    await brain.emit_syscall("UNLINK", path, "UPPER", "tombstone .wh. created -> /graveyard/", "UNLINK")
    await brain.emit_tree()
    return web.Response(text="OK")


# --- Dashboard & Interactive Shell API ---

async def handle_index(request: web.Request) -> web.Response:
    return web.FileResponse(DASHBOARD_DIR / "index.html")


async def handle_status(request: web.Request) -> web.Response:
    await brain.probe_lm_studio(force=True)
    fuse_connected = (time.time() - brain.last_fuse_contact_ts) < 60.0 if brain.last_fuse_contact_ts > 0 else False
    return web.json_response(
        {
            "ok": True,
            "lm_online": brain.lm_online,
            "model": brain.detected_model,
            "lm_url": LM_STUDIO_URL,
            "fuse_connected": fuse_connected,
            "muted": brain.muted,
            "stats": brain.stats,
            "tree": brain.get_tree_snapshot(),
            "recent_syscalls": brain.recent_syscalls[-30:],
            "recent_llm": brain.recent_llm[-15:],
        }
    )


async def handle_trigger_sound(request: web.Request) -> web.Response:
    sound_id = request.match_info["sound_id"]
    await brain.play_sound(sound_id)
    return web.json_response({"ok": True, "sound": sound_id})


async def handle_toggle_mute(request: web.Request) -> web.Response:
    brain.muted = not brain.muted
    await brain.broadcast({"kind": "mute", "muted": brain.muted})
    return web.json_response({"muted": brain.muted})


async def handle_ws(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    brain.ws_clients.add(ws)
    await brain.probe_lm_studio()
    await ws.send_str(
        json.dumps(
            {
                "kind": "init",
                "lm_online": brain.lm_online,
                "model": brain.detected_model,
                "fuse_connected": (time.time() - brain.last_fuse_contact_ts) < 60.0 if brain.last_fuse_contact_ts > 0 else False,
                "muted": brain.muted,
                "stats": brain.stats,
                "tree": brain.get_tree_snapshot(),
                "recent_syscalls": brain.recent_syscalls[-25:],
                "recent_llm": brain.recent_llm[-12:],
            }
        )
    )
    try:
        async for msg in ws:
            if msg.type == WSMsgType.ERROR:
                break
    finally:
        brain.ws_clients.discard(ws)
    return ws


async def handle_shell(request: web.Request) -> web.Response:
    """Built-in Haunted Shell backed directly by real demo_env/lower + upper + Spectral Brain."""
    data = await request.json()
    cmdline = (data.get("cmd") or "").strip()
    if not cmdline:
        return web.json_response({"cwd": brain.shell_cwd, "output": ""})

    parts = cmdline.split()
    cmd, args = parts[0], parts[1:]

    def resolve(p: str) -> str:
        if p.startswith("/"):
            return normalize_path(p)
        if p == "..":
            return normalize_path(os.path.dirname(brain.shell_cwd))
        return normalize_path(f"{brain.shell_cwd.rstrip('/')}/{p}")

    if cmd == "help":
        out = (
            "Haunted FS Commands (Functional Semantic Layer + Creepy Shell):\n"
            "  ls [path]                     List real + spectral files (/as-json, /explain, /dream, /find/<q>, /review, /graveyard)\n"
            "  cat /as-json/<file>           Transform real file into valid JSON\n"
            "  cat /explain/<file>           Forensic technical audit of a real file\n"
            "  cat /dream/<spec>.py          Synthesize runnable code from filename\n"
            "  ls /find/<concept>            Semantic search across real files\n"
            "  echo <text> >> /<file>        Trigger Copy-on-Write (Angry Bull!) & populate /review/\n"
            "  cat /review/<file>            AI diff-review of lower vs CoW upper\n"
            "  rm /<file>                    Create .wh. tombstone -> inspect in /graveyard/\n"
            "  chmod 777 <file>              Trigger insecure permissions klaxon\n"
            "  summon <error-text>           Write-to-Summon triage in /triage/"
        )
        return web.json_response({"cwd": brain.shell_cwd, "output": out})

    if cmd == "cd":
        target = resolve(args[0]) if args else "/"
        brain.shell_cwd = target
        await brain.emit_syscall("LOOKUP", target, "SPECTRAL", "cd into realm", "CD_GHOST")
        return web.json_response({"cwd": brain.shell_cwd, "output": ""})

    if cmd == "ls":
        target = resolve(args[0]) if args else brain.shell_cwd
        names = []
        if target == "/":
            names.extend(brain.list_physical_files())
        entries = await brain.dream_readdir(target)
        for e in entries:
            label = e["name"] + ("/" if e["type"] == "D" else "")
            if label not in names:
                names.append(label)
        return web.json_response({"cwd": brain.shell_cwd, "output": "  ".join(names)})

    if cmd == "cat":
        if not args:
            return web.json_response({"cwd": brain.shell_cwd, "output": "usage: cat <file>"})
        target = resolve(args[0])
        if target.count("/") == 1:
            phys = brain.read_physical_file(target.lstrip("/"))
            if phys:
                await brain.emit_syscall("READ", target, phys[0], f"{len(phys[1])}B real", "CACHE_HIT")
                return web.json_response({"cwd": brain.shell_cwd, "output": phys[1]})
        if target.startswith("/triage/"):
            parent = normalize_path(os.path.dirname(target))
            lock = brain._triage_locks.setdefault(parent, asyncio.Lock())
            async with lock:
                content = await brain.materialize_file(target)
        else:
            content = await brain.materialize_file(target)
        return web.json_response({"cwd": brain.shell_cwd, "output": content.decode("utf-8", "replace")})

    if cmd == "echo" and (">>" in parts or ">" in parts):
        op = ">>" if ">>" in parts else ">"
        idx = parts.index(op)
        text = " ".join(parts[1:idx]).strip("\"'") + "\n"
        target = resolve(parts[idx + 1]) if idx + 1 < len(parts) else "/haunted.txt"
        UPPER_DIR.mkdir(parents=True, exist_ok=True)
        rel = target.lstrip("/")
        up_file = safe_resolve_under(UPPER_DIR, rel)
        if up_file is None:
            return web.json_response({"cwd": brain.shell_cwd, "output": f"haunted-sh: blocked unsafe path '{target}'"}, status=400)
        up_file.parent.mkdir(parents=True, exist_ok=True)

        if target.startswith("/triage/"):
            parent = normalize_path(os.path.dirname(target))
            lock = brain._triage_locks.setdefault(parent, asyncio.Lock())
            async with lock:
                if not up_file.exists():
                    phys = brain.read_physical_file(rel)
                    base_text = phys[1] if (phys and op == ">>") else ""
                    new_text = base_text + text
                    up_file.write_text(new_text)
                    await brain.emit_syscall("COW", target, "UPPER", "Copy-on-Write -> MOOO! Check /review/", "COW")
                else:
                    prev = up_file.read_text(errors="replace") if op == ">>" else ""
                    new_text = prev + text
                    up_file.write_text(new_text)
                    await brain.emit_syscall("WRITE", target, "UPPER", f"wrote {len(text)}B", "CACHE_HIT")
                derived = await brain.summon_triage(target, new_text)
            await brain.emit_tree()
            return web.json_response({"cwd": brain.shell_cwd, "output": f"[CoW + SUMMON] Created in {parent}: {', '.join(derived)}"})

        if not up_file.exists():
            phys = brain.read_physical_file(rel)
            base_text = phys[1] if (phys and op == ">>") else ""
            up_file.write_text(base_text + text)
            await brain.emit_syscall("COW", target, "UPPER", "Copy-on-Write -> MOOO! Check /review/", "COW")
        else:
            prev = up_file.read_text(errors="replace") if op == ">>" else ""
            up_file.write_text(prev + text)
            await brain.emit_syscall("WRITE", target, "UPPER", f"wrote {len(text)}B", "CACHE_HIT")

        await brain.emit_tree()
        return web.json_response({"cwd": brain.shell_cwd, "output": f"[COW] Promoted {target} to upper/. Try: cat /review/{os.path.basename(target)}"})

    if cmd == "summon":
        log_text = " ".join(args) or "FATAL OutOfMemoryError: Java heap space at PaymentWorker.java:214"
        lock = brain._triage_locks.setdefault("/triage", asyncio.Lock())
        async with lock:
            derived = await brain.summon_triage("/triage/prod-crash.log", log_text)
        return web.json_response({"cwd": brain.shell_cwd, "output": f"Summoned into /triage/: {', '.join(derived)}\nTry: cat /triage/root-cause.md"})

    if cmd == "chmod":
        mode = args[0] if args else "644"
        target = resolve(args[1]) if len(args) > 1 else brain.shell_cwd
        if "777" in mode:
            await brain.emit_syscall("CHMOD_777", target, "UPPER", f"chmod {mode} — SECURITY HORROR!", "CHMOD_777")
            return web.json_response({"cwd": brain.shell_cwd, "output": f"ALERT: chmod {mode} {target} — world-writable horror detected!"})
        await brain.emit_syscall("CHMOD", target, "UPPER", f"chmod {mode}", "CACHE_HIT")
        return web.json_response({"cwd": brain.shell_cwd, "output": f"chmod {mode} {target}"})

    if cmd == "rm":
        if not args:
            return web.json_response({"cwd": brain.shell_cwd, "output": "usage: rm <file>"})
        target = resolve(args[0])
        if brain.is_cursed(target):
            prev = brain.file_cache.get(target, b"You cannot banish me.\n")
            brain.file_cache[target] = prev + f"\n[RESURRECTED @ {datetime.now().strftime('%H:%M:%S')}] rm failed spiritually.\n".encode()
            await brain.emit_syscall("RESURRECT", target, "CURSED", "resurrected from unlink!", "RESURRECT")
            return web.json_response({"cwd": brain.shell_cwd, "output": f"rm: {target} LAUGHED AND RESURRECTED ITSELF!"})

        rel = target.lstrip("/")
        UPPER_DIR.mkdir(parents=True, exist_ok=True)
        up_file = safe_resolve_under(UPPER_DIR, rel)
        lo_file = safe_resolve_under(LOWER_DIR, rel)
        wh_file = safe_resolve_under(UPPER_DIR, f".wh.{rel}")
        if up_file is None:
            return web.json_response({"cwd": brain.shell_cwd, "output": f"haunted-sh: blocked unsafe path '{target}'"}, status=400)
        if target.startswith("/triage/"):
            parent = normalize_path(os.path.dirname(target))
            lock = brain._triage_locks.setdefault(parent, asyncio.Lock())
            async with lock:
                if up_file.is_file():
                    up_file.unlink()
                if lo_file is not None and lo_file.is_file() and wh_file is not None:
                    wh_file.touch()
                brain.file_cache.pop(target, None)
                meta = brain.triage_meta.get(parent, {})
                if meta.get("source_path") == target:
                    brain.triage_sources.pop(parent, None)
                    brain.triage_meta.pop(parent, None)
                    for name in ("root-cause.md", "suggested-fix.patch", "blameless-postmortem.md"):
                        brain.file_cache.pop(f"{parent.rstrip('/')}/{name}", None)
        else:
            if up_file.is_file():
                up_file.unlink()
            if lo_file is not None and lo_file.is_file() and wh_file is not None:
                wh_file.touch()
        await brain.emit_syscall("UNLINK", target, "UPPER", f"created .wh.{rel} -> /graveyard/", "UNLINK")
        await brain.emit_tree()
        return web.json_response({"cwd": brain.shell_cwd, "output": f"Buried {target} (.wh.{rel}). Inspect: cat /graveyard/{rel}.epitaph.md"})

    return web.json_response({"cwd": brain.shell_cwd, "output": f"haunted-sh: unknown command '{cmd}' (try 'help')"})


async def handle_list_incidents(request: web.Request) -> web.Response:
    items = []
    if INCIDENTS_DIR.exists():
        for p in sorted(INCIDENTS_DIR.glob("*.log")):
            items.append({"id": p.name, "size": p.stat().st_size})
    return web.json_response({"incidents": items})


async def handle_run_incident(request: web.Request) -> web.Response:
    fixture_id = request.match_info["fixture_id"]
    fpath = safe_resolve_under(INCIDENTS_DIR, fixture_id)
    if fpath is None or not fpath.is_file():
        return web.json_response({"error": f"Unknown incident fixture '{fixture_id}'"}, status=404)

    # Scope triage state per incident AND serialize concurrent runs for the same incident
    scope_dir = f"/triage/incidents/{fpath.stem}"
    lock = brain._triage_locks.setdefault(scope_dir, asyncio.Lock())

    async with lock:
        t0 = time.perf_counter()
        evidence = fpath.read_text(encoding="utf-8", errors="replace")
        src_label = f"demo_env/incidents/{fpath.name}"
        await brain.summon_triage(f"{scope_dir}/{fpath.name}", evidence, source_path=src_label)
        meta = dict(brain.triage_meta.get(scope_dir, {}))
        analysis = (await brain.materialize_file(f"{scope_dir}/root-cause.md")).decode("utf-8", "replace")
        patch = (await brain.materialize_file(f"{scope_dir}/suggested-fix.patch")).decode("utf-8", "replace")
        mode = "Live Local LLM" if "Mode: Live Local LLM" in analysis else "Deterministic Offline Fallback"
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    return web.json_response(
        {
            "fixture": fpath.name,
            "source_path": src_label,
            "sha256": meta.get("sha256", "n/a"),
            "mode": mode,
            "latency_ms": dt_ms,
            "evidence": evidence,
            "analysis": analysis,
            "patch": patch,
        }
    )


def create_app() -> web.Application:
    generate_all(str(SOUNDS_DIR))
    app = web.Application()
    app.router.add_get("/", handle_index)
    app.router.add_get("/ws", handle_ws)
    app.router.add_get("/api/status", handle_status)
    app.router.add_get("/api/incidents", handle_list_incidents)
    app.router.add_post("/api/incidents/{fixture_id}", handle_run_incident)
    app.router.add_post("/api/shell", handle_shell)
    app.router.add_post("/api/mute", handle_toggle_mute)
    app.router.add_post("/api/sound/{sound_id}", handle_trigger_sound)
    app.router.add_static("/sounds", SOUNDS_DIR)

    app.router.add_get("/fuse/getattr", handle_fuse_getattr)
    app.router.add_get("/fuse/readdir", handle_fuse_readdir)
    app.router.add_get("/fuse/read", handle_fuse_read)
    app.router.add_post("/fuse/event", handle_fuse_event)
    app.router.add_post("/fuse/summon", handle_fuse_summon)
    app.router.add_post("/fuse/unlink", handle_fuse_unlink)
    return app


if __name__ == "__main__":
    print(f"👻 Haunted FS Spectral Brain starting on http://{BRAIN_HOST}:{BRAIN_PORT}")
    print(f"🧠 LM Studio: {LM_STUDIO_URL}")
    print(f"📁 Physical layers: lower={LOWER_DIR} | upper={UPPER_DIR}")
    web.run_app(create_app(), host=BRAIN_HOST, port=BRAIN_PORT)
