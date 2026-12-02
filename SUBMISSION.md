# Haunted FS — Kiroween 2026 Submission Write-Up (Frankenstein)

> **Submission Placeholders (fill in before submitting on Devpost):**
> - **Public GitHub Repo URL:** https://github.com/madhavofficial/haunted-fs
> - **Public YouTube Demo URL (<3 min):** `<INSERT_YOUTUBE_DEMO_URL>`

## Inspiration & Frankenstein Stitch
Filesystems are the most deterministic layer in userland computing: byte-exact sizes, strict POSIX invariants, immutable read-only lower branches, and Copy-on-Write isolation. Local LLMs are the exact opposite: probabilistic, contextual, and creative.

**Haunted FS** stitches a **C FUSE 3 Union Filesystem** (`hauntedfs`) directly to a **Local OpenAI-Compatible LLM Spectral Brain** (`brain/server.py`, tested live with `google/gemma-4-12b`) over a zero-dependency POSIX TCP bridge (`src/spectral.c`). The result is a functional developer tool wrapped in an eerie haunted layer:
- `cat /haunted/mnt/as-json/prod-crash.log | jq .` transforms unstructured logs into valid JSON on `open()`.
- `cat /haunted/mnt/explain/service-config.yaml` produces a live forensic audit of any file on disk.
- `cat /haunted/mnt/dream/check-open-ports.py` synthesizes executable `0755` code directly from the filename.
- `ls /haunted/mnt/find/timeout-bugs/` runs semantic search over real files in `lower` + `upper`.
- Editing any file triggers Copy-on-Write (**angry bull sound!**) and populates `/review/<file>` with an AI diff review.
- Deleting any file creates a `.wh.*` tombstone and populates `/graveyard/<file>.epitaph.md` — while deleting `/cursed/*` triggers an evil laugh and **resurrects** the file.

## Provenance & Pre-Existing Code Disclosure
In accordance with Kiroween eligibility and disclosure rules:
- **Pre-existing baseline (author-owned coursework repository):** Haunted FS builds on top of the author's earlier `mini-unionfs` OS coursework repository (`madhavofficial/mini-unionfs`, which did not include a standalone `LICENSE` file), reusing its basic 2-layer UnionFS scaffolding (`src/path_util.c`, `src/path_util.h`, `src/logger.c`, `src/logger.h`, and initial `lower`/`upper` Copy-on-Write and `.wh.*` whiteout structure), now incorporated and distributed under this project's MIT [LICENSE](LICENSE).
- **Net-new Kiroween 2026 work (built during the submission window):**
  - 3rd **Spectral LLM Layer** integrated into all FUSE callbacks (`src/fs_ops.c`, `src/cow.c` `execute_spectral_cow()`, `fi->direct_io = 1` dynamic byte streaming, `/dream/` executable `0755` nodes, `/triage/` Write-to-Summon, `/cursed/` resurrections, and `chmod 777` alerts).
  - Zero-dependency POSIX TCP HTTP/1.1 bridge (`src/spectral.c`, `src/spectral.h`) with chunked decoding, `EINTR`-safe I/O, mutex-protected IPv4 caching, 400 ms bounded `connect()`, and built-in C offline fallback.
  - Cross-platform FUSE 3 / FUSE-T compatibility layer (`src/fuse_compat.h`).
  - Complete Python Spectral Brain (`brain/server.py`), 6 functional semantic realms (`/as-json`, `/explain`, `/dream`, `/find`, `/review`, `/graveyard`), canonical path containment (`safe_resolve_under()`), and XSS-safe live **Stitch Monitor** web dashboard (`brain/dashboard/index.html`).
  - Procedural 9-sound POSIX-pun audio synthesizer (`brain/sounds_gen.py` → `sounds/*.wav`, 100% stdlib, zero third-party samples).
  - Self-contained 2-service Docker Compose stack (`Dockerfile`, `brain/Dockerfile`, `docker-compose.yml`), Hypothesis Property-Based Tests (`tests/test_properties.py`), non-destructive 10-check FUSE E2E suite (`tests/test_hauntedfs.sh`), CI workflow, and `.kiro/` specs/steering/hooks/agent.

## How Kiro Was Used
- **Kiro Surfaces Used:** Kiro spec-driven workflow, `.kiro/` workspace configuration, and `kiro-cli` (`kiro-cli agent validate --path .kiro/agents/haunted-verifier.json` succeeded and `kiro-cli agent list` discovered `haunted-verifier`).
- **Concrete Development Outcomes:**
  1. **Spec-Driven Design (`.kiro/specs/haunted-fs/{requirements.md, design.md, tasks.md}`):** Formalizing FR-1 through FR-8 separated deterministic POSIX guardrails (OS noise rejection, `direct_io` streaming, read-only `lower` immutability) from probabilistic LLM generation, directly guiding our root-cause fix when uncached spectral reads initially hit `-EIO` due to timeout inversion and missing `EINTR` handling.
  2. **Steering Docs (`.kiro/steering/{product.md, tech.md}`):** Steered the project from a novelty demo into genuinely useful developer workflows (`/as-json/`, `/explain/`, `/review/`, `/triage/`) wrapped in a subtle haunted layer.
  3. **Kiro v1 Hooks (`.kiro/hooks/haunted-fs.json`):** Configured in the documented Kiro v1 schema (`version: "v1"`, `PostFileSave`, absolute-path-safe regex matchers) to run `make test` on `src/` and `brain/` edits and keep specs synced.
  4. **Custom Agent (`.kiro/agents/haunted-verifier.json`):** Validated with `kiro-cli agent validate`, scoping `read` and `shell` permissions to run `make test`, `test_hauntedfs.sh`, and `/api/status`.
  5. **Property-Based Testing Caught a Real Bug:** Running Hypothesis (`tests/test_properties.py`) against `brain/server.py` immediately uncovered an `IndexError` in `sanitize_filename("*")` when LLM output consisted solely of stripped punctuation, which we fixed and regression-tested.
- **MCP / Kiro Powers:** None used; the C FUSE ↔ Spectral Brain bridge uses raw POSIX TCP sockets for minimal syscall latency.

## On-Call Incident-Response Workflow & Reproducible 3-Fixture Benchmark
Haunted FS is designed for an **on-call engineer** debugging a live incident inside a read-only production log/config snapshot (`lower`), where deterministic physical evidence and LLM-generated analysis coexist without ever mutating the original evidence:
1. **Drop or select an incident log** (`cp prod-crash.log /haunted/mnt/triage/` or click one of the 3 fixtures in the Stitch Monitor's **On-Call Incident Workbench**).
2. **Inspect Provenance & Fact vs. Hypothesis** in `/triage/root-cause.md`: every generated dossier records the exact source path + SHA-256 digest + generation mode (`Live Local LLM` vs. `Deterministic Offline Fallback`) and separates **`Fact (Observed Log Evidence)`** from **`Hypothesis (Generated Analysis)`**.
3. **Review Before Applying** in `/triage/suggested-fix.patch`: every patch carries an explicit `# ⚠️ RECOMMENDATION ONLY — REVIEW BEFORE APPLYING` banner (never auto-applied). When the engineer edits `service-config.yaml`, Copy-on-Write isolates the change in `upper` (leaving `lower` untouched) and `/review/service-config.yaml` provides an automated diff review.

Running `python3 scripts/benchmark_triage.py` against the 3 known-cause fixtures in `demo_env/incidents/` (offline fallback path measured below; live local LLM runs through the same script when available):

| Fixture | Known Cause | Time to Diagnosis (Fallback) | Provenance | Fact/Hypothesis | Patch Guard | Expected Signals |
|---|---|---:|:---:|:---:|:---:|:---:|
| `01-db-pool-exhaustion.log` | `db_acquire_timeout_ms: 0` pool exhaustion | `1.0 ms` | PASS | PASS | PASS | PASS |
| `02-redis-oom-noeviction.log` | `TTL=-1` + `noeviction` OOMKill (exit 137) | `0.6 ms` | PASS | PASS | PASS | PASS |
| `03-null-retry-crash.log` | `NullPointerException` on retry #5 (`refundContext`) | `0.6 ms` | PASS | PASS | PASS | PASS |

*(This modest 3-fixture benchmark validates reproducible latency, provenance, and output structure — not production-grade diagnostic accuracy.)*

## Spec Requirement → Test Traceability Matrix
| Spec Requirement (`.kiro/specs/haunted-fs/requirements.md`) | Automated Test(s) | Verified Result |
|---|---|---|
| **FR-1:** 3-Layer UnionFS (`lower` R/O + `upper` R/W + `spectral`) | `tests/test_hauntedfs.sh` [1/10, 4/10] | PASS (Docker FUSE 3) |
| **FR-2:** Context-Aware Directory Dreaming (`ls` / `readdir`) | `tests/test_hauntedfs.sh` [1/10]; `test_sanitize_filename_safety` | PASS |
| **FR-3:** Lazy File Materialization (`cat`, `direct_io`, `/cursed/` mutation) | `tests/test_hauntedfs.sh` [2/10, 3/10, 7/10]; `test_cursed_monotonic_mutation` | PASS |
| **FR-4:** Copy-on-Write (`lower`/`spectral` → `upper`, `/review/`) | `tests/test_hauntedfs.sh` [4/10] | PASS (`lower` SHA-256 unchanged) |
| **FR-5:** Write-to-Summon Automated Triage (`/triage/`) | `tests/test_hauntedfs.sh` [5/10, 6/10]; `scripts/benchmark_triage.py` | PASS (3/3 fixtures) |
| **FR-6:** Tombstone Whiteouts (`.wh.*`, `/graveyard/`) & `/cursed/` Resurrection | `tests/test_hauntedfs.sh` [9/10, 10/10]; `test_whiteout_masking_and_graveyard_invariant` | PASS |
| **FR-7:** POSIX-Pun Procedural Soundboard (`sounds/*.wav`) | `brain/sounds_gen.py` (9 mono 16-bit/22,050 Hz PCM WAVs) | PASS |
| **FR-8:** Live Stitch Monitor, On-Call Workbench & Security Containment | `test_path_traversal_and_symlink_escape_blocked`; `/api/status` | PASS (0 XSS sinks) |

## Property-Based Testing (Hypothesis)
`tests/test_properties.py` verifies 8 automated tests (7 Hypothesis property-based invariants + 1 concurrent incident isolation regression test; `8 passed` under Hypothesis):
- Path normalization idempotence & `..` elimination (`normalize_path()`).
- OS metadata & whiteout noise rejection at arbitrary nesting depths.
- LLM filename sanitization (no `/`, no `..`, no leading `.`, max 64 chars).
- Path containment (`safe_resolve_under()`): blocks `..` traversal, URL-encoded `%2e%2e%2f` request-boundary traversal, and symlink escapes pointing to outside sentinel files.
- `/as-json/` always produces `json.loads()`-valid JSON for arbitrary text files.
- `/cursed/` read monotonicity (each re-read appends a mutation).
- `.wh.<name>` whiteout masking hides `<name>` from `list_physical_files()` and surfaces `<name>.epitaph.md` in `/graveyard/`.

## Local LLM, Offline Fallback & Procedural Audio
- **OpenAI-Compatible Local LLM Integration:** Connects to `LM_STUDIO_URL` (default `http://localhost:1234/v1` locally, `http://host.docker.internal:1234/v1` in Docker; prefers smaller fast models when multiple are loaded) with a 1.5s probe timeout, 30s offline cooldown, and configurable `HAUNTED_LLM_TIMEOUT` (default `12s`, safely bounded under the C bridge's 45s read timeout).
- **Two-Tier Offline Fallback:**
  - If the local LLM is offline, `brain/server.py` serves deterministic evidence-parsing fallbacks (<2 ms).
  - If `haunted-brain` is stopped after warming the cached IPv4 address, `src/spectral.c` bounds `connect()` to **400 ms** (`FAST_CONNECT_TIMEOUT_MS = 400`, measured **0.409 s** in-container) and enters a mutex-protected 15s cooldown serving `/haunted-offline.txt` and fallback notices. *(Note: the 400 ms bound covers `connect()` on the cached address; cold `getaddrinfo()` DNS resolution on initial startup is synchronous.)*
- **Procedural Audio (`brain/sounds_gen.py`):** All 9 mono 16-bit/22,050 Hz PCM `.wav` soundboard files are synthesized procedurally using Python's standard library (`math`, `wave`, `struct`) with zero third-party audio samples.

## Judge Testing Instructions (For Devpost Form)
```bash
git clone https://github.com/madhavofficial/haunted-fs.git && cd haunted-fs
docker compose up --build -d --wait
# 1. Run all 10 non-destructive FUSE integration checks:
docker exec haunted-fs /app/tests/test_hauntedfs.sh
# 2. Verify live Brain + FUSE status JSON:
curl -s http://127.0.0.1:1337/api/status
# 3. Open the live Stitch Monitor Dashboard in your browser:
#    http://127.0.0.1:1337
# 4. Run C syntax + Hypothesis Property-Based Tests:
make test
```
*(Docker Linux FUSE 3 is the verified path; native macOS FUSE-T source compatibility is provided via `src/fuse_compat.h` but requires Homebrew `fuse-t` and was not verified in this environment.)*

## Exact Under-3-Minute Demo Sequence (~2:35 total — 25s safety buffer)
1. **0:00–0:20** — Split-screen: Terminal + Stitch Monitor (`http://127.0.0.1:1337`). Run `docker compose up -d --wait` and `ls /haunted/mnt`.
2. **0:20–0:45** — `cat /haunted/mnt/ghosts/why-did-prod-break.log` (live LLM dream + black cat hiss) & `cat /haunted/mnt/as-json/prod-crash.log | jq .` (real unstructured log piped cleanly into `jq`).
3. **0:45–1:15** — Copy-on-Write: `echo "db_acquire_timeout_ms: 5000" >> /haunted/mnt/service-config.yaml` (**angry bull MOOO!**), show `lower/` untouched, then `cat /haunted/mnt/review/service-config.yaml` for the live AI diff review.
4. **1:15–1:50** — On-Call Workbench & Write-to-Summon: click Incident #1 in the Stitch Monitor (showing Physical Evidence vs. Fact/Hypothesis vs. `REVIEW BEFORE APPLYING` patch), or `cp /haunted/mnt/prod-crash.log /haunted/mnt/triage/` → `cat root-cause.md`.
5. **1:50–2:20** — `chmod 777 /haunted/mnt/service-config.yaml` (horror klaxon) + `rm /haunted/mnt/cursed/do-not-delete.txt && cat /haunted/mnt/cursed/do-not-delete.txt` (evil laugh + resurrection!).
6. **2:20–2:35** — Show `.kiro/` specs, v1 hooks, `kiro-cli agent validate`, and `make test` (`8 passed` + 3/3 benchmark rows).

## License
MIT License ([LICENSE](LICENSE)).
