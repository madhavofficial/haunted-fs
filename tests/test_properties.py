"""
Property-Based Tests (Hypothesis) for Haunted FS POSIX x Spectral Invariants.

Verifies that probabilistic LLM synthesis never violates deterministic POSIX
path normalization, OS noise filtering, filename safety, path containment
(including `..`, URL-encoded traversal, and symlink escapes), JSON validity,
cursed-file read monotonicity, or UnionFS whiteout masking.

Uses `hypothesis` when installed (pinned in requirements.txt, CI, and Docker),
with a deterministic randomized property-testing fallback for minimal local envs.
"""

import asyncio
import json
import os
import random
import string
import sys
import tempfile
from pathlib import Path

from aiohttp.test_utils import make_mocked_request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "brain"))

import server  # noqa: E402

try:
    from hypothesis import given, settings, strategies as st
    HAS_HYPOTHESIS = True
except ImportError:
    HAS_HYPOTHESIS = False


def _check_normalize_path(raw_path: str) -> None:
    norm = server.normalize_path(raw_path)
    assert norm.startswith("/")
    assert server.normalize_path(norm) == norm
    assert "//" not in norm
    assert ".." not in norm.split("/")


def _check_noise_path(prefixes: list[str], noise: str) -> None:
    path = "/" + "/".join(prefixes + [noise])
    assert server.is_noise_path(path) is True
    assert server.brain.getattr_info(path) is None


def _check_sanitize_filename(candidate: str) -> None:
    clean = server.sanitize_filename(candidate)
    if clean:
        assert "/" not in clean
        assert clean not in (".", "..")
        assert not clean.startswith(".")
        assert len(clean) <= 64


def _check_as_json_valid(content: str) -> None:
    b = server.SpectralBrain()
    b.muted = True
    b.lm_online = False
    b._last_lm_probe = 1e12

    fname = "pbt-arbitrary.log"
    tmp_file = server.UPPER_DIR / fname
    server.UPPER_DIR.mkdir(parents=True, exist_ok=True)
    try:
        tmp_file.write_text(content, encoding="utf-8", errors="replace")
        raw = asyncio.run(b.handle_as_json(fname))
        parsed = json.loads(raw.decode("utf-8"))
        assert isinstance(parsed, dict)
        assert "_haunted_meta" in parsed
    finally:
        tmp_file.unlink(missing_ok=True)


def _check_cursed_monotonic(reads: int) -> None:
    b = server.SpectralBrain()
    b.muted = True
    b.lm_online = False
    b._last_lm_probe = 1e12

    path = "/cursed/pbt-prophecy.log"
    prev_len = 0
    out = b""
    for _ in range(reads):
        out = asyncio.run(b.materialize_file(path))
        assert len(out) > prev_len
        prev_len = len(out)
    assert b"CURSED MUTATION" in out


def _check_whiteout_masking(fname: str) -> None:
    b = server.SpectralBrain()
    server.LOWER_DIR.mkdir(parents=True, exist_ok=True)
    server.UPPER_DIR.mkdir(parents=True, exist_ok=True)

    lo = server.LOWER_DIR / fname
    wh = server.UPPER_DIR / f".wh.{fname}"
    existed_lower = lo.exists()
    try:
        if not existed_lower:
            lo.write_text("pbt-lower-body\n")
        assert fname in b.list_physical_files()

        wh.touch()
        assert fname not in b.list_physical_files()
        assert f"{fname}.epitaph.md" in b.list_graveyard_files()
    finally:
        wh.unlink(missing_ok=True)
        if not existed_lower:
            lo.unlink(missing_ok=True)


def _check_traversal_and_symlink_blocked(depth: int) -> None:
    sentinel_secret = "OUTSIDE_SENTINEL_SECRET_9999"
    with tempfile.TemporaryDirectory() as outer_tmp:
        outer = Path(outer_tmp)
        sentinel = outer / "secret.txt"
        sentinel.write_text(sentinel_secret)

        sandbox_lower = outer / "lower"
        sandbox_upper = outer / "upper"
        sandbox_lower.mkdir()
        sandbox_upper.mkdir()

        # Symlink inside upper pointing outside to sentinel
        symlink_escape = sandbox_upper / "escape-link.txt"
        os.symlink(sentinel, symlink_escape)

        # 1. Direct `..` traversal must be rejected by safe_resolve_under
        rel_traversal = ("../" * depth) + "secret.txt"
        assert server.safe_resolve_under(sandbox_lower, rel_traversal) is None
        assert server.safe_resolve_under(sandbox_upper, rel_traversal) is None

        # 2. Symlink escape pointing outside root must be rejected
        assert server.safe_resolve_under(sandbox_upper, "escape-link.txt") is None

        # 3. Physical reads & HTTP boundary must never leak sentinel
        orig_lower, orig_upper = server.LOWER_DIR, server.UPPER_DIR
        try:
            server.LOWER_DIR = sandbox_lower
            server.UPPER_DIR = sandbox_upper
            b = server.SpectralBrain()
            b.muted = True
            b.lm_online = False
            b._last_lm_probe = 1e12

            assert b.read_physical_file(rel_traversal) is None
            assert b.read_physical_file("escape-link.txt") is None

            # URL-encoded traversal at the HTTP handler boundary
            orig_brain = server.brain
            server.brain = b
            try:
                enc_path = "/as-json/" + ("%2e%2e%2f" * depth) + "secret.txt"
                req = make_mocked_request("GET", f"/fuse/read?path={enc_path}")
                resp = asyncio.run(server.handle_fuse_read(req))
                assert sentinel_secret not in (resp.text or "")

                req2 = make_mocked_request("GET", "/fuse/read?path=/as-json/escape-link.txt")
                resp2 = asyncio.run(server.handle_fuse_read(req2))
                assert sentinel_secret not in (resp2.text or "")
            finally:
                server.brain = orig_brain
        finally:
            server.LOWER_DIR = orig_lower
            server.UPPER_DIR = orig_upper


if HAS_HYPOTHESIS:

    @given(st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=80))
    @settings(max_examples=100)
    def test_normalize_path_idempotent(raw_path: str):
        _check_normalize_path(raw_path)

    @given(
        st.lists(st.sampled_from(["ghosts", "triage", "cursed", "nested", "a"]), max_size=4),
        st.sampled_from([".DS_Store", "._appledouble", ".wh.secret.txt", ".Spotlight-V100", ".git"]),
    )
    @settings(max_examples=80)
    def test_noise_paths_always_rejected(prefixes: list[str], noise: str):
        _check_noise_path(prefixes, noise)

    @given(st.text(max_size=120))
    @settings(max_examples=150)
    def test_sanitize_filename_safety(candidate: str):
        _check_sanitize_filename(candidate)

    @given(st.text(min_size=1, max_size=300))
    @settings(max_examples=30, deadline=None)
    def test_as_json_always_valid_json(content: str):
        _check_as_json_valid(content)

    @given(st.integers(min_value=2, max_value=5))
    @settings(max_examples=10, deadline=None)
    def test_cursed_monotonic_mutation(reads: int):
        _check_cursed_monotonic(reads)

    @given(st.from_regex(r"[a-z]{3,10}\.(log|txt|yaml)", fullmatch=True))
    @settings(max_examples=20)
    def test_whiteout_masking_and_graveyard_invariant(fname: str):
        _check_whiteout_masking(fname)

    @given(st.integers(min_value=1, max_value=6))
    @settings(max_examples=12, deadline=None)
    def test_path_traversal_and_symlink_escape_blocked(depth: int):
        _check_traversal_and_symlink_blocked(depth)

else:

    def test_normalize_path_idempotent():
        rng = random.Random(42)
        alphabet = string.ascii_letters + string.digits + "/.-_ "
        for _ in range(100):
            s = "".join(rng.choices(alphabet, k=rng.randint(0, 60)))
            _check_normalize_path(s)

    def test_noise_paths_always_rejected():
        rng = random.Random(42)
        realms = ["ghosts", "triage", "cursed", "nested", "a"]
        noises = [".DS_Store", "._appledouble", ".wh.secret.txt", ".Spotlight-V100", ".git"]
        for _ in range(80):
            prefs = rng.choices(realms, k=rng.randint(0, 4))
            _check_noise_path(prefs, rng.choice(noises))

    def test_sanitize_filename_safety():
        rng = random.Random(42)
        alphabet = string.printable
        for _ in range(150):
            s = "".join(rng.choices(alphabet, k=rng.randint(0, 100)))
            _check_sanitize_filename(s)

    def test_as_json_always_valid_json():
        rng = random.Random(42)
        for _ in range(30):
            s = "".join(rng.choices(string.printable, k=rng.randint(1, 200)))
            _check_as_json_valid(s)

    def test_cursed_monotonic_mutation():
        for reads in (2, 3, 4, 5):
            _check_cursed_monotonic(reads)

    def test_whiteout_masking_and_graveyard_invariant():
        rng = random.Random(42)
        for _ in range(20):
            stem = "".join(rng.choices(string.ascii_lowercase, k=rng.randint(3, 10)))
            ext = rng.choice(["log", "txt", "yaml"])
            _check_whiteout_masking(f"{stem}.{ext}")

    def test_path_traversal_and_symlink_escape_blocked():
        for depth in (1, 2, 3, 5):
            _check_traversal_and_symlink_blocked(depth)


def test_concurrent_incident_triage_isolation():
    """Overlapping /api/incidents/* requests must never cross-contaminate evidence, SHA, or patches."""
    async def _run():
        orig_brain = server.brain
        b = server.SpectralBrain()
        b.muted = True
        b.lm_online = False
        b._last_lm_probe = 1e12

        # Force async interleaving during ask_llm so overlapping requests overlap across awaits
        orig_ask = b.ask_llm

        async def delayed_ask(sys_p: str, usr_p: str, max_tokens: int = 420, temp: float = 0.4):
            await asyncio.sleep(0.03)
            return await orig_ask(sys_p, usr_p, max_tokens, temp)

        b.ask_llm = delayed_ask  # type: ignore[method-assign]
        server.brain = b
        try:
            r1 = make_mocked_request("POST", "/api/incidents/01-db-pool-exhaustion.log", match_info={"fixture_id": "01-db-pool-exhaustion.log"})
            r2 = make_mocked_request("POST", "/api/incidents/02-redis-oom-noeviction.log", match_info={"fixture_id": "02-redis-oom-noeviction.log"})
            resp1, resp2 = await asyncio.gather(server.handle_run_incident(r1), server.handle_run_incident(r2))
            d1 = json.loads(resp1.text)
            d2 = json.loads(resp2.text)

            assert d1["fixture"] == "01-db-pool-exhaustion.log"
            assert d2["fixture"] == "02-redis-oom-noeviction.log"
            assert d1["sha256"] != d2["sha256"]
            assert d1["sha256"] in d1["analysis"] and d1["sha256"] in d1["patch"]
            assert d2["sha256"] in d2["analysis"] and d2["sha256"] in d2["patch"]
            assert "db_acquire_timeout_ms" in d1["patch"]
            assert "maxmemory-policy" in d2["patch"]
            assert "maxmemory-policy" not in d1["patch"]
            assert "db_acquire_timeout_ms" not in d2["patch"]

            # Also verify overlapping /api/shell echo writes into /triage/ serialize cleanly under the lock
            orig_upper = server.UPPER_DIR
            with tempfile.TemporaryDirectory() as tmp_up:
                server.UPPER_DIR = Path(tmp_up)
                try:
                    class _FakeReq:
                        def __init__(self, payload: dict):
                            self._p = payload
                        async def json(self):
                            return self._p

                    s1 = server.handle_shell(_FakeReq({"cmd": "echo FATAL pool timeout > /triage/a.log"}))
                    s2 = server.handle_shell(_FakeReq({"cmd": "echo FATAL OOMKilled exit 137 > /triage/a.log"}))
                    await asyncio.gather(s1, s2)
                    # Final summoned evidence in /triage must match final disk contents of /triage/a.log
                    disk_text = (Path(tmp_up) / "triage" / "a.log").read_text()
                    assert b.triage_sources["/triage"] == disk_text
                finally:
                    server.UPPER_DIR = orig_upper
        finally:
            server.brain = orig_brain

    asyncio.run(_run())
