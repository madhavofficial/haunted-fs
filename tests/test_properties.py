"""
Property-Based Tests (Hypothesis) for Haunted FS POSIX x Spectral Invariants.

Verifies that probabilistic LLM synthesis never violates deterministic POSIX
path normalization, OS noise filtering, filename safety, JSON validity,
cursed-file read monotonicity, or UnionFS whiteout masking.

Uses `hypothesis` when installed (pinned in requirements.txt, CI, and Docker),
with a deterministic randomized property-testing fallback for minimal local envs.
"""

import asyncio
import json
import random
import string
import sys
from pathlib import Path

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
