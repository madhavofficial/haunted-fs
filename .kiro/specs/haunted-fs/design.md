# Haunted FS — Architecture & Design

## System Diagram
```text
┌─────────────────────────────────────────────────────────────────────────┐
│  Userland POSIX Tools (ls, cat, cd, cp, vim, grep, chmod 777, rm)       │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ VFS Syscalls
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  hauntedfs (C FUSE Daemon — Linux libfuse3 & macOS FUSE-T compatible)   │
│  ├── Living Layer  (upper_dir: R/W edits, CoW promotions, .wh.* files)  │
│  ├── Physical Layer (lower_dir: R/O immutable real files)               │
│  └── Spectral Bridge (src/spectral.c: pure POSIX TCP HTTP client)       │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTP over 127.0.0.1:1337 (zero C deps)
                                ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  Spectral Brain (brain/server.py — Python aiohttp)                      │
│  ├── LM Studio Client (http://localhost:1234/v1/chat/completions)       │
│  │   └── Auto-detects Gemma 4B / Qwen + spooky offline fallback         │
│  ├── Spectral Cache (deterministic POSIX sizes + /cursed/ mutation)     │
│  ├── Write-to-Summon Triage Engine (/triage/* derived file synthesis)   │
│  ├── Haunted Soundboard (macOS afplay + Web Audio broadcast)            │
│  └── Stitch Monitor Web UI + WebSocket Hub (http://localhost:1337)      │
└─────────────────────────────────────────────────────────────────────────┘
```

## Key Design Decisions

1. **Zero External C Dependencies:**
   `src/spectral.c` speaks minimal HTTP/1.1 over standard POSIX sockets (`<sys/socket.h>`), avoiding `libcurl` or JSON library build friction across macOS and Linux/Docker.
2. **Dual FUSE Platform Support:**
   `src/fuse_compat.h` abstracts the minor signature differences between **FUSE 3 (`libfuse3`, Linux/Docker)** and **FUSE 2 (`libfuse-t`, macOS)** so the same C codebase builds cleanly on both platforms.
3. **POSIX Determinism Guardrails:**
   - System metadata noise (`.DS_Store`, `._*`, `.Spotlight-V100`, `.git`, `.Trash`, `autorun.inf`) is rejected immediately with `-ENOENT` so Finder/Spotlight never trigger LLM calls.
   - `getattr` on a spectral file returns a cached or estimated size (`st_size`), and `open`/`read` materializes and updates the exact size cleanly.
4. **Non-Blocking Audio:**
   Sound effects are dispatched via background subprocesses (`afplay` on macOS) and broadcast over WebSockets to the Stitch Monitor browser tab, ensuring zero added syscall latency.
