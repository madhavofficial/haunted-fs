# 🎃 Haunted FS — Kiroween 2026 (Frankenstein)

> **POSIX determinism meets probabilistic text — functional developer superpowers wrapped in an eerie haunted layer.**  
> A 3-layer C FUSE Union Filesystem stitched directly to a local LLM (LM Studio: Gemma 4B / Qwen), complete with a **POSIX-Pun Haunted Soundboard** (Copy-on-Write → *angry bull sound!*) and a live **Frankenstein Stitch Monitor**.

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## 🧪 Why It's Frankenstein

| Deterministic Half (Cold POSIX Kernel VFS) | Probabilistic Half (Local LLM Brain) |
|---|---|
| C FUSE UnionFS (`lower` R/O + `upper` R/W) | Local **Gemma 4B / Qwen** via LM Studio (plus offline spirit fallback) |
| Byte-exact `getattr`, `readdir`, `open`, `read`, `write` (`direct_io`) | `/as-json/<file>` converts real logs/configs into `jq`-valid JSON |
| Copy-on-Write (`lower` / `spectral` → `upper`) | `/review/<file>` auto-generates an AI code review of your CoW diff |
| `.wh.*` tombstone whiteout markers on `rm` | `/graveyard/<file>.epitaph.md` writes autopsies for deleted files |
| Executable `0755` VFS nodes + Write-to-Summon | `/dream/<spec>.py` synthesizes runnable scripts on `open()`; `/triage/` diagnoses dropped logs |

---

## 🚀 One-Command Quick Start (Self-Contained Docker Compose)

`docker-compose.yml` launches **both** the Spectral Brain + Stitch Monitor (`http://localhost:1337`) and the live C FUSE 3 mount (`/haunted/mnt`):

```bash
# Optional: Start LM Studio local server on http://localhost:1234 (Gemma 4B or Qwen)
docker compose up --build -d

# 1. Open the live Stitch Monitor Dashboard:
#    http://localhost:1337

# 2. Run the automated 10-check non-destructive FUSE end-to-end suite inside the mounted container:
docker exec haunted-fs /app/tests/test_hauntedfs.sh

# 3. Or explore interactively:
docker exec -it haunted-fs bash
cd /haunted/mnt
```

### Native macOS Setup (Optional — via FUSE-T)
```bash
pip install -r requirements.txt
python3 brain/server.py            # Terminal 1: Spectral Brain + Dashboard (:1337)

brew tap macos-fuse-t/homebrew-cask && brew install fuse-t
make && ./hauntedfs demo_env/lower demo_env/upper demo_env/mnt -f   # Terminal 2
```

---

## 🔊 POSIX-Pun Haunted Soundboard
All 9 `.wav` effects in `sounds/` are **procedurally synthesized** with zero external audio dependencies by [brain/sounds_gen.py](brain/sounds_gen.py) and played asynchronously via `afplay` (macOS) + synced Web Audio in the Stitch Monitor:

| Syscall / Event | Sound Effect |
|---|---|
| **Copy-on-Write (CoW)** | 🐂 Angry bull snort + growling *MOOOO!* (`cow_bull.wav`) |
| **`cat` / `/as-json/` / `/explain/`** | 🐈‍⬛ Black cat meow + hiss (`cat_hiss.wav`) |
| **`ls` dreaming / `/find/`** | 🔮 Eerie theremin shimmer (`theremin_dream.wav`) |
| **`cd` into ghost dir** | 🚪 Creaking haunted wooden door (`door_creak.wav`) |
| **`rm` / `/graveyard/`** | 👻 Descending ghostly wail (`ghost_wail.wav`) |
| **`rm /cursed/*`** | 😈 Sinister haunted laugh + resurrection (`cursed_laugh.wav`) |
| **`chmod 777`** | 🚨 Psycho horror screech / klaxon (`chmod_alarm.wav`) |
| **`cp` to `/triage/` / `/dream/`** | 🌩️ Deep summoning gong (`summon_gong.wav`) |
| **POSIX cache hit** | ⚡ Crisp mechanical click (`posix_click.wav`) |

---

## 🛠️ Kiro Spec-Driven Development & Testing
- **Specs:** `.kiro/specs/haunted-fs/{requirements.md, design.md, tasks.md}`
- **Steering:** `.kiro/steering/{product.md, tech.md}`
- **Agent Hooks (Kiro v1 schema):** `.kiro/hooks/haunted-fs.json`
- **Custom Agent:** `.kiro/agents/haunted-verifier.json`
- **On-Call Incident Workbench & Benchmark:** 3 known-cause fixtures in `demo_env/incidents/` runnable from the Stitch Monitor UI (`http://127.0.0.1:1337`) or via `python3 scripts/benchmark_triage.py` (with explicit provenance, Fact vs. Hypothesis separation, and `REVIEW BEFORE APPLYING` patch guards).
- **Property-Based Testing (Hypothesis):** Run `make test` (`pytest tests/test_properties.py -v` + `scripts/benchmark_triage.py`) to test path normalization idempotence, OS noise filtering, filename traversal safety, path containment & symlink-escape blocking, `/as-json/` validity, `/cursed/` monotonicity, and `.wh.*` whiteout graveyard invariants.

See [SUBMISSION.md](SUBMISSION.md) for the full Kiroween 2026 write-up and <3-minute demo script.

---

## 🩺 Troubleshooting

- **Check container health:** `docker compose ps` — both `haunted-brain` and `haunted-fs` should show `(healthy)` within ~30 seconds of `docker compose up --build -d`.
- **Verify the Stitch Monitor API:** `curl -s http://127.0.0.1:1337/api/status` — look for `"ok": true` and `"fuse_connected": true` after the FUSE container starts.
- **Tear down cleanly:** `docker compose down -v` removes both containers and the shared network; re-run `docker compose up --build -d` for a fresh start.

---

## 📄 License
MIT — see [LICENSE](LICENSE).
