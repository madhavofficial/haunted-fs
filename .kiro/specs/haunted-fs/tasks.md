# Haunted FS — Implementation Tasks

- [x] Start from author-owned `mini-unionfs` baseline (`path_util`, `logger`, basic UnionFS layout), now distributed under this project's MIT `LICENSE` with full provenance disclosure in `SUBMISSION.md`
- [x] Author `.kiro/` specs, steering docs, agent hooks, and custom verifier agent
- [x] Build `brain/sounds_gen.py` to procedurally synthesize all 9 POSIX-pun `.wav` sound effects
- [x] Build `brain/server.py` (Spectral Brain, LM Studio integration, 6 semantic realms, Write-to-Summon triage, Soundboard, WebSocket hub, offline fallback)
- [x] Build `brain/dashboard/index.html` (Live Stitch Monitor UI: FUSE/LM Studio/WS status pills, Syscall feed, LLM feed, Haunted Tree, Soundboard, Interactive Shell)
- [x] Upgrade C FUSE core (`src/spectral.c`, `src/spectral.h`, `src/fuse_compat.h`, `src/fs_ops.c`, `src/cow.c`, `src/main.c`, `Makefile`) with `direct_io`, `EINTR`-safe sockets, chunked decoding, and C offline fallback
- [x] Make `docker-compose.yml` a self-contained 2-service stack (`brain` + `hauntedfs`) with healthchecks and `requirements.txt`
- [x] Replace legacy `mini-unionfs` tests with Hypothesis PBT (`tests/test_properties.py`) and `tests/test_hauntedfs.sh`
- [x] Add MIT `LICENSE`, GitHub Actions CI (`.github/workflows/ci.yml`), `README.md`, and `SUBMISSION.md`
- [x] Run `make test` and commit cleanly to `main`
