# Haunted FS — Kiroween 2026 Submission Write-Up (Frankenstein)

## Inspiration & Frankenstein Stitch
Filesystems are the most deterministic layer in userland computing: byte-exact sizes, strict POSIX invariants, immutable read-only lower branches, and Copy-on-Write isolation. Local LLMs are the exact opposite: probabilistic, contextual, and creative.

**Haunted FS** stitches a **C FUSE 3 Union Filesystem** (`hauntedfs`) directly to a **Local LLM Spectral Brain** (LM Studio running Gemma 4B / Qwen) over a zero-dependency POSIX TCP bridge (`src/spectral.c`). The result is a functional developer tool wrapped in a subtle haunted layer:
- `cat /haunted/mnt/as-json/prod-crash.log | jq .` transforms unstructured logs into valid JSON on `open()`.
- `cat /haunted/mnt/explain/service-config.yaml` produces a live forensic audit of any file on disk.
- `cat /haunted/mnt/dream/check-open-ports.py` synthesizes executable `0755` code directly from the filename.
- `ls /haunted/mnt/find/timeout-bugs/` runs semantic search over real files in `lower` + `upper`.
- Editing any file triggers Copy-on-Write (**angry bull sound!**) and populates `/review/<file>` with an AI diff review.
- Deleting any file creates a `.wh.*` tombstone and populates `/graveyard/<file>.epitaph.md` — while deleting `/cursed/*` triggers an evil laugh and **resurrects** the file.

## How Kiro Was Used
1. **Spec-Driven Development (`.kiro/specs/haunted-fs/`):**
   - `requirements.md` defined 8 formal functional requirements (FR-1 through FR-8) separating deterministic POSIX guardrails from probabilistic LLM synthesis.
   - `design.md` locked in the zero-C-dependency POSIX TCP bridge, `direct_io` spectral streaming, and dual Linux FUSE 3 / macOS FUSE-T compatibility (`src/fuse_compat.h`).
   - `tasks.md` tracked implementation from C core upgrade through Docker Compose orchestration and testing.
2. **Steering Docs (`.kiro/steering/`):**
   - `product.md` steered the project away from gimmicky Halloween clutter toward real developer utility wrapped in an eerie layer.
   - `tech.md` enforced OS metadata noise filtering (`.DS_Store`, `._*`, `.wh.*`) and read-only `lower` immutability.
3. **Kiro Agent Hooks (`.kiro/hooks/`):**
   - `verify-on-save.kiro.hook` runs `make test` (C `-Wall -Wextra` syntax + Hypothesis PBT) on edits to `src/*` or `brain/*`.
   - `spec-sync.kiro.hook` keeps `.kiro/specs/haunted-fs/tasks.md` synchronized with Docker and test changes.
4. **Custom Agent (`.kiro/agents/haunted-verifier.json`):**
   - Dedicated verifier profile checking C compilation, Hypothesis PBT invariants, and the live two-service Docker Compose FUSE mount.

## Property-Based Testing (Hypothesis)
`tests/test_properties.py` uses **Hypothesis** to verify 6 invariants across randomized inputs:
- Path normalization idempotence (`normalize_path(normalize_path(p)) == normalize_path(p)`).
- OS metadata & whiteout noise rejection at arbitrary nesting depths.
- LLM filename sanitization (no `/`, no `..`, no leading `.`, max 64 chars).
- `/as-json/` always produces `json.loads()`-valid JSON for arbitrary text files.
- `/cursed/` read monotonicity (each re-read appends a mutation).
- `.wh.<name>` whiteout masking hides `<name>` from `list_physical_files()` and surfaces `<name>.epitaph.md` in `/graveyard/`.

## Local LLM, Offline Fallback & Procedural Audio
- **LM Studio Integration:** Connects to `LM_STUDIO_URL` (default `http://localhost:1234/v1` locally, `http://host.docker.internal:1234/v1` in Docker), auto-detecting Gemma 4B / Qwen with a 1.5s probe timeout, 30s offline cooldown, and 15s generation timeout.
- **Two-Tier Offline Fallback:** If LM Studio is offline, the Python Spectral Brain serves deterministic evidence-parsing fallbacks; if the Spectral Brain itself is unreachable, `src/spectral.c` serves a built-in C offline fallback so FUSE reads never crash with raw `EIO`.
- **Procedural Audio (`brain/sounds_gen.py`):** All 9 `.wav` soundboard files (`cow_bull.wav`, `cat_hiss.wav`, `theremin_dream.wav`, `door_creak.wav`, `ghost_wail.wav`, `cursed_laugh.wav`, `chmod_alarm.wav`, `summon_gong.wav`, `posix_click.wav`) are synthesized procedurally using Python's standard library (`math`, `wave`, `struct`).

## Docker vs. Native macOS
- **Docker (`docker compose up --build -d`):** Fully self-contained 2-service stack (`brain` + `hauntedfs` on Ubuntu 24.04 with `libfuse3`, healthchecks, and published dashboard at `http://localhost:1337`).
- **Native macOS:** Supported via `src/fuse_compat.h` (`FUSE_USE_VERSION 26`) with Homebrew `fuse-t`.

## Exact Under-3-Minute Demo Sequence
1. **0:00–0:25** — Split-screen: Terminal + Stitch Monitor (`http://localhost:1337`). Run `docker compose up -d` and `ls /haunted/mnt`.
2. **0:25–0:55** — `cat /haunted/mnt/ghosts/why-did-prod-break.log` (live LLM dream + black cat hiss) & `cat /haunted/mnt/as-json/prod-crash.log | jq .` (real unstructured log piped cleanly into `jq`).
3. **0:55–1:30** — Copy-on-Write: `echo "db_acquire_timeout_ms: 5000" >> /haunted/mnt/service-config.yaml` (**angry bull MOOO!**), show `lower/` untouched, then `cat /haunted/mnt/review/service-config.yaml` for the live AI diff review.
4. **1:30–2:05** — Write-to-Summon: `cp /haunted/mnt/prod-crash.log /haunted/mnt/triage/` (summoning gong), then `ls /haunted/mnt/triage` and `cat /haunted/mnt/triage/root-cause.md`.
5. **2:05–2:40** — `chmod 777 /haunted/mnt/service-config.yaml` (horror klaxon) + `rm /haunted/mnt/cursed/do-not-delete.txt && cat /haunted/mnt/cursed/do-not-delete.txt` (evil laugh + resurrection!).
6. **2:40–2:55** — Show `.kiro/` specs, hooks, and `make test` Hypothesis PBT green output.

## License
MIT License ([LICENSE](LICENSE)).
