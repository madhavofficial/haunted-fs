#ifndef SPECTRAL_H
#define SPECTRAL_H

#include <stddef.h>
#include <sys/types.h>

/* Configure the Spectral Brain host and port (defaults: 127.0.0.1:1337). */
void spectral_init(const char *host, int port);

/* Query spectral getattr: returns 0 if spectral entry exists, -1 otherwise. */
int spectral_getattr(const char *path, int *is_dir, off_t *size);

/* Query spectral readdir: fills out_buf with newline-separated "F:name" / "D:name" lines. */
int spectral_readdir(const char *path, const char *siblings, char *out_buf, size_t buf_size);

/* Materialize spectral file content: caller must free(*out_data). Returns 0 on success. */
int spectral_read(const char *path, const char *siblings, char **out_data, size_t *out_len);

/* Emit a non-fatal syscall/soundboard event to the Spectral Brain & Stitch Monitor. */
void spectral_emit_event(const char *op, const char *path, const char *layer, const char *detail, const char *sound);

/* Notify Write-to-Summon when a real file is written into /triage/. */
void spectral_summon(const char *path, const char *body, size_t body_len);

/* Notify unlink; returns 1 if the file is /cursed/ and resurrected, 0 otherwise. */
int spectral_unlink(const char *path);

#endif // SPECTRAL_H
