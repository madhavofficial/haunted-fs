# Haunted FS — Technical Steering

- **C FUSE Core (`src/`):** Pure C11 + POSIX sockets. No third-party C libraries beyond `fuse3` (Linux) or `fuse-t` (macOS).
- **Spectral Brain (`brain/`):** Python 3.12 + `aiohttp` (already available in environment). Connects to LM Studio at `LM_STUDIO_URL` (default `http://localhost:1234/v1`).
- **Audio:** Procedural `.wav` files in `sounds/` played non-blocking via `afplay` (macOS) and synced via Web Audio in the Stitch Monitor UI.
- **Safety:** Never hallucinate OS metadata files (`.DS_Store`, `._*`, `.git`, `.Spotlight*`, `.fseventsd`). Always keep `lower` strictly read-only.
