# Haunted FS — Kiroween 2026 Submission Write-Up (Frankenstein)

> **Submission Placeholders (fill in before submitting):**
> - **Public GitHub Repo URL:** `<INSERT_PUBLIC_GITHUB_URL>`
> - **Public YouTube Demo URL (<3 min):** `<INSERT_YOUTUBE_DEMO_URL>`

## Inspiration & Frankenstein Stitch
Filesystems are the most deterministic layer in userland computing: byte-exact sizes, strict POSIX invariants, immutable read-only lower branches, and Copy-on-Write isolation. Local LLMs are the exact opposite: probabilistic, contextual, and creative.

**Haunted FS** stitches a **C FUSE 3 Union Filesystem** (`hauntedfs`) directly to a **Local LLM Spectral Brain** (LM Studio running Gemma 4B / Qwen) over a zero-dependency POSIX TCP bridge (`src/spectral.c`). The result is a functional developer tool wrapped in an eerie haunted layer:
- `cat /haunted/mnt/as-json/prod-crash.log | jq .` transforms unstructured logs into valid JSON on `open()`.
- `cat /haunted/mnt/explain/service-config.yaml` produces a live forensic audit of any file on disk.
- `cat /haunted/mnt/dream/check-open-ports.py` synthesizes executable `0755` code directly from the filename.
- `ls /haunted/mnt/find/timeout-bugs/` runs semantic search over real files in `lower` + `upper`.
- Editing any file triggers Copy-on-Write (**angry bull sound!**) and populates `/review/<file>` with an AI diff review.
- Deleting any file creates a `.wh.*` tombstone and populates `/graveyard/<file>.epitaph.md` — while deleting `/cursed/*` triggers an evil laugh and **resurrects** the file.

## How Kiro Was Used (Honest Inventory)
1. **Spec-Driven Development (`.kiro/specs/haunted-fs/`):**
   - `requirements.md` defined 8 formal functional requirements (FR-1 through FR-8) separating deterministic POSIX guardrails from probabilistic LLM synthesis.
   - `design.md` specified the zero-C-dependency POSIX TCP bridge, `direct_io` spectral streaming, and dual Linux FUSE 3 / macOS FUSE-T compatibility (`src/fuse_compat.h`).
   - `tasks.md` tracked implementation through Docker Compose orchestration and testing.
2. **Steering Docs (`.kiro/steering/`):**
   - `product.md` steered the project away from gimmicky Halloween clutter toward real developer utility wrapped in a creepy layer.
   - `tech.md` enforced OS metadata noise filtering (`.DS_Store`, `._*`, `.wh.*`) and read-only `lower` immutability.
3. **Kiro v1 Hooks (`.kiro/hooks/haunted-fs.json`):**
   - Authored in the documented Kiro v1 hook schema (`version: "v1"`, `PostFileSave`, absolute-path-safe regex matchers for `src/` + `brain/` running `make test`, and Docker/test spec-sync reminders).
4. **Custom Agent (`.kiro/agents/haunted-verifier.json`):**
   - Authored in the documented Kiro agent schema (`prompt`, `tools: ["read", "shell"]`, `permissions.rules`, and relative `file://` resources pointing to `README.md`, `requirements.md`, and `design.md`).
5. **MCP / Kiro Powers:** No custom MCP servers or Kiro powers were required for Haunted FS; the C FUSE ↔ Spectral Brain seam communicates directly over a zero-dependency POSIX TCP bridge to keep latency minimal.

## Property-Based Testing (Hypothesis)
`tests/test_properties.py` uses **Hypothesis** to verify 7 invariants across randomized inputs:
- Path normalization idempotence & `..` elimination (`normalize_path()`).
- OS metadata & whiteout noise rejection at arbitrary nesting depths.
- LLM filename sanitization (no `/`, no `..`, no leading `.`, max 64 chars).
- Path containment (`safe_resolve_under()`): blocks `..` traversal, URL-encoded `%2e%2e%2f` request-boundary traversal, and symlink escapes pointing to outside sentinel files.
- `/as-json/` always produces `json.loads()`-valid JSON for arbitrary text files.
- `/cursed/` read monotonicity (each re-read appends a mutation).
- `.wh.<name>` whiteout masking hides `<name>` from `list_physical_files()` and surfaces `<name>.epitaph.md` in `/graveyard/`.

## Local LLM, Fast Offline Fallback & Procedural Audio
- **LM Studio Integration:** Connects to `LM_STUDIO_URL` (default `http://localhost:1234/v1` locally, `http://host.docker.internal:1234/v1` in Docker), auto-detecting Gemma 4B / Qwen with a 1.5s probe timeout, 30s offline cooldown, and 15s generation timeout.
- **Two-Tier Fast Offline Fallback:** If LM Studio is offline, the Python Spectral Brain serves deterministic evidence-parsing fallbacks (<2 ms); if the Spectral Brain container itself is stopped, `src/spectral.c` uses a mutex-protected cached IP + 1s non-blocking `connect()` + 15s cooldown to fail fast and serve `/haunted-offline.txt` and fallback notices without 40s DNS stalls.
- **Procedural Audio (`brain/sounds_gen.py`):** All 9 `.wav` soundboard files are synthesized procedurally using Python's standard library (`math`, `wave`, `struct`).

## Docker vs. Native macOS Testing Status
- **Docker (`docker compose up --build -d`):** **Verified end-to-end** — 2-service stack (`brain` bound to `127.0.0.1:1337` + `hauntedfs` on Ubuntu 24.04 `libfuse3`, both reporting `healthy`, passing all 10 non-destructive FUSE integration checks in `tests/test_hauntedfs.sh`).
- **Native macOS:** Source compatibility is provided via `src/fuse_compat.h` (`FUSE_USE_VERSION 26`), but native macOS compilation requires `fuse-t` installed and was **not** verified in this environment (Docker Linux FUSE 3 is the verified path).

## Exact Under-3-Minute Demo Sequence
1. **0:00–0:25** — Split-screen: Terminal + Stitch Monitor (`http://127.0.0.1:1337`). Run `docker compose up -d` and `ls /haunted/mnt`.
2. **0:25–0:55** — `cat /haunted/mnt/ghosts/why-did-prod-break.log` (live LLM dream + black cat hiss) & `cat /haunted/mnt/as-json/prod-crash.log | jq .` (real unstructured log piped cleanly into `jq`).
3. **0:55–1:30** — Copy-on-Write: `echo "db_acquire_timeout_ms: 5000" >> /haunted/mnt/service-config.yaml` (**angry bull MOOO!**), show `lower/` untouched, then `cat /haunted/mnt/review/service-config.yaml` for the live AI diff review.
4. **1:30–2:05** — Write-to-Summon: `cp /haunted/mnt/prod-crash.log /haunted/mnt/triage/` (summoning gong), then `cat /haunted/mnt/triage/root-cause.md` and `cat /haunted/mnt/triage/suggested-fix.patch`.
5. **2:05–2:40** — `chmod 777 /haunted/mnt/service-config.yaml` (horror klaxon) + `rm /haunted/mnt/cursed/do-not-delete.txt && cat /haunted/mnt/cursed/do-not-delete.txt` (evil laugh + resurrection!).
6. **2:40–2:55** — Show `.kiro/` specs, v1 hooks, custom agent, and `make test` Hypothesis PBT green output.

## License
MIT License ([LICENSE](LICENSE)).
