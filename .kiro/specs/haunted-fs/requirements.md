# Haunted FS — Requirements Specification

## Overview
**Haunted FS** is a Frankenstein 3-layer FUSE Union Filesystem that stitches deterministic POSIX kernel VFS semantics directly to a probabilistic local LLM (via LM Studio: Gemma 4B / Qwen), complete with a POSIX-pun Haunted Soundboard and a live Stitch Monitor Web UI.

## Core Functional Requirements

### FR-1: Three-Layer Union Namespace
- **Living Layer (`upper`, Read/Write):** Stores user-created files, Copy-on-Write promoted files, and `.wh.<name>` tombstone whiteout markers.
- **Physical Layer (`lower`, Read-Only):** Preserves an immutable underlying directory (e.g., real logs, source code, configs).
- **Spectral Layer (`ether`, Local LLM):** Generates virtual directories and files on demand when paths do not exist physically or when merging context-aware ghost files into directory listings.

### FR-2: Context-Aware Directory Dreaming (`ls` / `readdir`)
- Listing `/ghosts/*`, `/seance/*`, `/cursed/*`, `/triage/*`, or any non-existent spectral path queries the Spectral Brain (`GET /readdir`).
- The LLM inspects the directory path and existing physical sibling filenames to dream up 4–6 contextually plausible filenames.
- Results are cached per directory so subsequent `ls` calls remain fast and POSIX-consistent.

### FR-3: Lazy File Materialization (`cat` / `open` + `read`)
- Reading a spectral file (`cat /mnt/haunted/ghosts/why-did-prod-break`) calls the Spectral Brain (`GET /read`) to generate file contents from the path, sibling context, and (for `/triage/`) real sibling file contents.
- Materialized content is cached so `getattr` returns accurate byte sizes (`st_size`) and repeated reads are deterministic.
- Files under `/cursed/` subtly mutate on every read to embody probabilistic haunting.

### FR-4: Spectral Copy-on-Write (CoW)
- Opening a `lower` or `spectral` file with write flags (`O_WRONLY`, `O_RDWR`, `O_APPEND`) or `truncate`/`chmod` promotes it to `upper` (Copy-on-Write).
- Every CoW event emits a `COW` telemetry event and triggers the **Angry Bull (`cow_bull.wav`)** sound effect.

### FR-5: Write-to-Summon Automated Triage (`cp` / `echo >`)
- Writing or copying a real file (such as `prod-error.log`) into `/triage/` notifies the Spectral Brain (`POST /summon`).
- The Spectral Brain inspects the uploaded content and automatically manifests sibling analysis files (`root-cause.md`, `suggested-fix.patch`, `blameless-postmortem.md`) in the same directory.

### FR-6: Tombstone Whiteouts & Cursed Resurrection (`rm`)
- Unlinking a `lower` file creates a `.wh.<name>` tombstone in `upper` and plays `ghost_wail.wav`.
- Unlinking a file inside `/cursed/` triggers an eerie laugh (`cursed_laugh.wav`) and resurrects the file with an appended haunting log entry.

### FR-7: POSIX-Pun Haunted Soundboard
- Non-blocking audio effects mapped to kernel VFS events:
  - `COW` → Angry bull snort/moo (`cow_bull.wav`)
  - `CAT` / `READ` (spectral) → Black cat hiss/meow (`cat_hiss.wav`)
  - `READDIR` (spectral dream) → Theremin shimmer (`theremin_dream.wav`)
  - `CD` / `LOOKUP` (new ghost dir) → Creaking haunted door (`door_creak.wav`)
  - `UNLINK` → Ghostly wail (`ghost_wail.wav`)
  - `RESURRECT` (`/cursed/`) → Evil haunted laugh (`cursed_laugh.wav`)
  - `CHMOD_777` → Horror screech / security klaxon (`chmod_alarm.wav`)
  - `SUMMON` → Deep summoning gong (`summon_gong.wav`)
  - `CACHE_HIT` → Crisp mechanical POSIX click (`posix_click.wav`)

### FR-8: Live Stitch Monitor Web UI
- Real-time dark-mode dashboard served at `http://localhost:1337` via WebSockets:
  - Left pane: Deterministic POSIX VFS syscall stream (`GETATTR`, `READDIR`, `OPEN`, `READ`, `COW`, `UNLINK`, `CHMOD`).
  - Right pane: Probabilistic Local LLM inference feed (model, prompt, latency, generated output).
  - Bottom/Center: Interactive Haunted Directory Tree, Soundboard trigger pad & mute toggle, and live Haunted Terminal simulator.
