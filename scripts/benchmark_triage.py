#!/usr/bin/env python3
"""
Reproducible On-Call Triage Benchmark for Haunted FS.

Runs the 3 known-cause incident fixtures in demo_env/incidents/ through the
Spectral Brain triage pipeline, measures time-to-first-useful-diagnosis (ms),
and verifies provenance, Fact-vs-Hypothesis separation, and patch review guards.
"""

import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "brain"))

import server  # noqa: E402

FIXTURES = [
    ("01-db-pool-exhaustion.log", ["pool", "timeout"]),
    ("02-redis-oom-noeviction.log", ["oom", "memory"]),
    ("03-null-retry-crash.log", ["null", "retry"]),
]


async def run_benchmark() -> None:
    b = server.SpectralBrain()
    b.muted = True
    await b.probe_lm_studio(force=True)
    mode = "Live Local LLM" if b.lm_online else "Deterministic Offline Fallback"

    print(f"=== Haunted FS On-Call Triage Benchmark ({mode}) ===")
    print("| Fixture | Time to Diagnosis (ms) | Provenance | Fact/Hypothesis | Patch Guard | Expected Signals |")
    print("|---|---:|:---:|:---:|:---:|:---:|")

    all_ok = True
    for fname, expected_keywords in FIXTURES:
        fpath = ROOT / "demo_env" / "incidents" / fname
        body = fpath.read_text(encoding="utf-8")

        t0 = time.perf_counter()
        await b.summon_triage(f"/triage/{fname}", body, source_path=f"demo_env/incidents/{fname}")
        rca = (await b.materialize_file("/triage/root-cause.md")).decode("utf-8")
        patch = (await b.materialize_file("/triage/suggested-fix.patch")).decode("utf-8")
        dt_ms = (time.perf_counter() - t0) * 1000.0

        has_prov = ("Provenance" in rca) and (fname in rca)
        has_fact_hyp = ("Fact" in rca) and ("Hypothesis" in rca)
        has_guard = "REVIEW BEFORE APPLYING" in patch
        rca_low = rca.lower()
        signals_ok = all(kw in rca_low for kw in expected_keywords)

        row_ok = has_prov and has_fact_hyp and has_guard and signals_ok
        all_ok = all_ok and row_ok

        print(
            f"| `{fname}` | {dt_ms:.1f} ms | "
            f"{'PASS' if has_prov else 'FAIL'} | "
            f"{'PASS' if has_fact_hyp else 'FAIL'} | "
            f"{'PASS' if has_guard else 'FAIL'} | "
            f"{'PASS' if signals_ok else 'FAIL'} |"
        )

    print()
    print("Note: Modest 3-fixture benchmark measuring reproducible triage latency & structure — not a claim of production-grade diagnostic accuracy.")
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_benchmark())
