#include "fs_ops.h"
#include "state.h"
#include "path_util.h"
#include "cow.h"
#include "logger.h"
#include "spectral.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

/* File handle wrapper supporting both real POSIX fds and in-memory spectral buffers. */
struct haunted_fh {
    int is_spectral;
    int fd;
    int wrote_triage;
    char *spectral_buf;
    size_t spectral_len;
};

static int is_triage_path(const char *path) {
    return strncmp(path, "/triage/", 8) == 0;
}

static int is_cursed_path(const char *path) {
    return strncmp(path, "/cursed/", 8) == 0;
}

/* Collect comma-separated physical sibling names for LLM context. */
static void collect_siblings(const char *dir_path, char *out, size_t out_size) {
    out[0] = '\0';
    size_t pos = 0;
    const char *bases[2] = { UNIONFS_DATA->upper_dir, UNIONFS_DATA->lower_dir };

    for (int b = 0; b < 2; b++) {
        char full[PATH_MAX];
        snprintf(full, sizeof(full), "%s%s", bases[b], dir_path);
        DIR *dp = opendir(full);
        if (!dp) continue;
        struct dirent *de;
        while ((de = readdir(dp)) != NULL) {
            if (strcmp(de->d_name, ".") == 0 || strcmp(de->d_name, "..") == 0) continue;
            if (strncmp(de->d_name, ".wh.", 4) == 0) continue;
            if (pos + strlen(de->d_name) + 2 >= out_size) break;
            if (pos > 0) out[pos++] = ',';
            size_t nlen = strlen(de->d_name);
            memcpy(out + pos, de->d_name, nlen);
            pos += nlen;
            out[pos] = '\0';
        }
        closedir(dp);
    }
}

HF_GETATTR_SIG(haunted_getattr) {
#if HF_HAS_FI
    (void) fi;
#endif
    char resolved_path[PATH_MAX];
    int res = resolve_path(path, resolved_path, NULL);
    if (res == 0) {
        if (lstat(resolved_path, stbuf) == -1) return -errno;
        return 0;
    }

    /* Fall back to Spectral Layer */
    int is_dir = 0;
    off_t sz = 0;
    if (spectral_getattr(path, &is_dir, &sz) == 0) {
        memset(stbuf, 0, sizeof(struct stat));
        stbuf->st_uid = getuid();
        stbuf->st_gid = getgid();
        stbuf->st_atime = stbuf->st_mtime = stbuf->st_ctime = time(NULL);
        if (is_dir) {
            stbuf->st_mode = S_IFDIR | 0755;
            stbuf->st_nlink = 2;
            stbuf->st_size = 4096;
        } else {
            int is_dream_exec = (strncmp(path, "/dream/", 7) == 0) &&
                (strstr(path, ".py") != NULL || strstr(path, ".sh") != NULL);
            stbuf->st_mode = S_IFREG | (is_dream_exec ? 0755 : 0644);
            stbuf->st_nlink = 1;
            stbuf->st_size = sz > 0 ? sz : 512;
        }
        return 0;
    }

    return -ENOENT;
}

HF_READDIR_SIG(haunted_readdir) {
    (void) offset;
    (void) fi;
#if HF_HAS_FI
    (void) flags;
#endif
    char upper_dir_path[PATH_MAX];
    char lower_dir_path[PATH_MAX];
    snprintf(upper_dir_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    snprintf(lower_dir_path, PATH_MAX, "%s%s", UNIONFS_DATA->lower_dir, path);

    HF_FILLER(filler, buf, ".");
    HF_FILLER(filler, buf, "..");

    /* Track emitted names to prevent duplicates across upper/lower/spectral */
    char seen[4096];
    seen[0] = '\0';
    size_t seen_len = 0;

    #define ALREADY_SEEN(nm) ({ \
        char needle[280]; \
        snprintf(needle, sizeof(needle), "|%s|", (nm)); \
        strstr(seen, needle) != NULL; \
    })
    #define MARK_SEEN(nm) do { \
        char tok[280]; \
        int tl = snprintf(tok, sizeof(tok), "|%s|", (nm)); \
        if (tl > 0 && seen_len + (size_t)tl + 1 < sizeof(seen)) { \
            memcpy(seen + seen_len, tok, (size_t)tl); \
            seen_len += (size_t)tl; \
            seen[seen_len] = '\0'; \
        } \
    } while (0)

    /* 1. Living Layer (upper) */
    DIR *dp = opendir(upper_dir_path);
    if (dp != NULL) {
        struct dirent *de;
        while ((de = readdir(dp)) != NULL) {
            if (strncmp(de->d_name, ".wh.", 4) == 0) continue;
            if (strcmp(de->d_name, ".") == 0 || strcmp(de->d_name, "..") == 0) continue;
            if (!ALREADY_SEEN(de->d_name)) {
                HF_FILLER(filler, buf, de->d_name);
                MARK_SEEN(de->d_name);
            }
        }
        closedir(dp);
    }

    /* 2. Physical Layer (lower), respecting whiteouts */
    dp = opendir(lower_dir_path);
    if (dp != NULL) {
        struct dirent *de;
        while ((de = readdir(dp)) != NULL) {
            if (strcmp(de->d_name, ".") == 0 || strcmp(de->d_name, "..") == 0) continue;
            if (ALREADY_SEEN(de->d_name)) continue;

            char wh_path[PATH_MAX];
            char child_path[PATH_MAX];
            if (strcmp(path, "/") == 0) snprintf(child_path, PATH_MAX, "/%s", de->d_name);
            else snprintf(child_path, PATH_MAX, "%s/%s", path, de->d_name);

            get_whiteout_path(child_path, wh_path);
            if (access(wh_path, F_OK) != 0) {
                HF_FILLER(filler, buf, de->d_name);
                MARK_SEEN(de->d_name);
            }
        }
        closedir(dp);
    }

    /* 3. Spectral Layer (LLM dreamed ghosts) */
    char siblings[1024];
    collect_siblings(path, siblings, sizeof(siblings));

    char spec_buf[8192];
    if (spectral_readdir(path, siblings, spec_buf, sizeof(spec_buf)) == 0) {
        char *saveptr = NULL;
        char *line = strtok_r(spec_buf, "\r\n", &saveptr);
        while (line != NULL) {
            const char *name = (strlen(line) > 2 && line[1] == ':') ? line + 2 : line;
            if (name[0] && !ALREADY_SEEN(name)) {
                char child_path[PATH_MAX];
                char wh_path[PATH_MAX];
                if (strcmp(path, "/") == 0) snprintf(child_path, PATH_MAX, "/%s", name);
                else snprintf(child_path, PATH_MAX, "%s/%s", path, name);
                get_whiteout_path(child_path, wh_path);

                if (access(wh_path, F_OK) != 0) {
                    HF_FILLER(filler, buf, name);
                    MARK_SEEN(name);
                }
            }
            line = strtok_r(NULL, "\r\n", &saveptr);
        }
    }

    #undef ALREADY_SEEN
    #undef MARK_SEEN
    return 0;
}

static int haunted_open(const char *path, struct fuse_file_info *fi) {
    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);
    int wants_write = (fi->flags & (O_WRONLY | O_RDWR | O_APPEND)) != 0;

    if (res != 0) {
        /* Not physical -> try Spectral Layer */
        int is_dir = 0;
        off_t sz = 0;
        if (spectral_getattr(path, &is_dir, &sz) != 0 || is_dir) {
            return -ENOENT;
        }

        if (wants_write) {
            /* Spectral Copy-on-Write: promote ghost into Living Layer! */
            res = execute_spectral_cow(path);
            if (res != 0) return res;
            snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
            int fd = open(resolved_path, fi->flags);
            if (fd == -1) return -errno;
            struct haunted_fh *h = calloc(1, sizeof(struct haunted_fh));
            if (!h) { close(fd); return -ENOMEM; }
            h->is_spectral = 0;
            h->fd = fd;
            h->wrote_triage = is_triage_path(path);
            fi->fh = (uint64_t)(uintptr_t)h;
            return 0;
        }

        /* Read-only spectral open: materialize content in memory with direct_io */
        char parent_dir[PATH_MAX];
        snprintf(parent_dir, sizeof(parent_dir), "%s", path);
        char *slash = strrchr(parent_dir, '/');
        if (slash && slash != parent_dir) *slash = '\0';
        else snprintf(parent_dir, sizeof(parent_dir), "/");

        char siblings[1024];
        collect_siblings(parent_dir, siblings, sizeof(siblings));

        char *data = NULL;
        size_t len = 0;
        if (spectral_read(path, siblings, &data, &len) != 0) {
            return -EIO;
        }
        struct haunted_fh *h = calloc(1, sizeof(struct haunted_fh));
        if (!h) { free(data); return -ENOMEM; }
        h->is_spectral = 1;
        h->fd = -1;
        h->spectral_buf = data;
        h->spectral_len = len;
        fi->fh = (uint64_t)(uintptr_t)h;
        fi->direct_io = 1;
        return 0;
    }

    /* Physical file: trigger CoW if writing to lower */
    if (is_lower && wants_write) {
        res = execute_cow(path);
        if (res != 0) return res;
        snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    } else if (!wants_write) {
        spectral_emit_event("OPEN", path, is_lower ? "LOWER" : "UPPER", "physical read", "CACHE_HIT");
    }

    int fd = open(resolved_path, fi->flags | O_NOFOLLOW);
    if (fd == -1) return -errno;

    struct haunted_fh *h = calloc(1, sizeof(struct haunted_fh));
    if (!h) { close(fd); return -ENOMEM; }
    h->is_spectral = 0;
    h->fd = fd;
    h->wrote_triage = wants_write && is_triage_path(path);
    fi->fh = (uint64_t)(uintptr_t)h;
    return 0;
}

static int haunted_read(const char *path, char *buf, size_t size, off_t offset, struct fuse_file_info *fi) {
    (void) path;
    struct haunted_fh *h = (struct haunted_fh *)(uintptr_t)fi->fh;
    if (!h) return -EBADF;

    if (h->is_spectral) {
        if ((size_t)offset >= h->spectral_len) return 0;
        size_t avail = h->spectral_len - (size_t)offset;
        size_t to_copy = size < avail ? size : avail;
        memcpy(buf, h->spectral_buf + offset, to_copy);
        return (int)to_copy;
    }

    ssize_t res = pread(h->fd, buf, size, offset);
    if (res == -1) return -errno;
    return (int)res;
}

static int haunted_write(const char *path, const char *buf, size_t size, off_t offset, struct fuse_file_info *fi) {
    struct haunted_fh *h = (struct haunted_fh *)(uintptr_t)fi->fh;
    if (!h || h->is_spectral) return -EBADF;
    if (is_triage_path(path)) h->wrote_triage = 1;

    ssize_t res = pwrite(h->fd, buf, size, offset);
    if (res == -1) return -errno;
    return (int)res;
}

static int haunted_unlink(const char *path) {
    /* Ask Spectral Brain first (handles /cursed/ resurrections & soundboard!) */
    if (is_cursed_path(path)) {
        if (spectral_unlink(path) == 1) {
            log_msg("Cursed file %s refused to die and resurrected!\n", path);
            return 0;
        }
    }

    char upper_path[PATH_MAX];
    char lower_path[PATH_MAX];
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    snprintf(lower_path, PATH_MAX, "%s%s", UNIONFS_DATA->lower_dir, path);

    int upper_exists = (access(upper_path, F_OK) == 0);
    int lower_exists = (access(lower_path, F_OK) == 0);

    if (upper_exists) {
        if (unlink(upper_path) == -1) return -errno;
    }

    /* Create tombstone whiteout if it existed in lower or spectral */
    if (lower_exists || !upper_exists) {
        char wh_path[PATH_MAX];
        get_whiteout_path(path, wh_path);
        int res = ensure_parent_dirs(path);
        if (res != 0) return res;
        int fd = open(wh_path, O_CREAT | O_WRONLY, 0644);
        if (fd == -1) return -errno;
        close(fd);
    }

    spectral_unlink(path);
    return 0;
}

static int haunted_create(const char *path, mode_t mode, struct fuse_file_info *fi) {
    char upper_path[PATH_MAX];
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);

    int res = ensure_parent_dirs(path);
    if (res != 0) return res;

    char wh_path[PATH_MAX];
    get_whiteout_path(path, wh_path);
    unlink(wh_path);

    int fd = open(upper_path, fi->flags, mode);
    if (fd == -1) return -errno;

    struct haunted_fh *h = calloc(1, sizeof(struct haunted_fh));
    if (!h) { close(fd); return -ENOMEM; }
    h->is_spectral = 0;
    h->fd = fd;
    h->wrote_triage = is_triage_path(path);
    fi->fh = (uint64_t)(uintptr_t)h;

    spectral_emit_event("CREATE", path, "UPPER", "new living file", "CACHE_HIT");
    return 0;
}

static int haunted_mkdir(const char *path, mode_t mode) {
    char upper_path[PATH_MAX];
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);

    int res = ensure_parent_dirs(path);
    if (res != 0) return res;

    char wh_path[PATH_MAX];
    get_whiteout_path(path, wh_path);
    unlink(wh_path);

    if (mkdir(upper_path, mode) == -1) return -errno;
    spectral_emit_event("MKDIR", path, "UPPER", "created dir", "CD_GHOST");
    return 0;
}

static int haunted_rmdir(const char *path) {
    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);
    if (res != 0) return res;

    if (is_lower) {
        char wh_path[PATH_MAX];
        get_whiteout_path(path, wh_path);
        int res2 = ensure_parent_dirs(path);
        if (res2 != 0) return res2;
        int fd = open(wh_path, O_CREAT | O_WRONLY, 0644);
        if (fd == -1) return -errno;
        close(fd);
    } else {
        if (rmdir(resolved_path) == -1) return -errno;
        char lower_path[PATH_MAX];
        snprintf(lower_path, PATH_MAX, "%s%s", UNIONFS_DATA->lower_dir, path);
        if (access(lower_path, F_OK) == 0) {
            char wh_path[PATH_MAX];
            get_whiteout_path(path, wh_path);
            int fd = open(wh_path, O_CREAT | O_WRONLY, 0644);
            if (fd != -1) close(fd);
        }
    }
    spectral_emit_event("RMDIR", path, "UPPER", "removed dir", "UNLINK");
    return 0;
}

HF_TRUNCATE_SIG(haunted_truncate) {
    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);

    if (res != 0) {
        int is_dir = 0;
        off_t sz = 0;
        if (spectral_getattr(path, &is_dir, &sz) == 0 && !is_dir) {
            res = execute_spectral_cow(path);
            if (res != 0) return res;
            snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
        } else {
            return -ENOENT;
        }
    } else if (is_lower) {
        res = execute_cow(path);
        if (res != 0) return res;
        snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    }

#if HF_HAS_FI
    if (fi != NULL && fi->fh != 0) {
        struct haunted_fh *h = (struct haunted_fh *)(uintptr_t)fi->fh;
        if (h && !h->is_spectral) return ftruncate(h->fd, size) == -1 ? -errno : 0;
    }
#endif
    return truncate(resolved_path, size) == -1 ? -errno : 0;
}

static int haunted_release(const char *path, struct fuse_file_info *fi) {
    struct haunted_fh *h = (struct haunted_fh *)(uintptr_t)fi->fh;
    if (!h) return 0;

    if (h->is_spectral) {
        free(h->spectral_buf);
    } else {
        int wrote_triage = h->wrote_triage;
        close(h->fd);

        /* Write-to-Summon: if a real file was dropped into /triage/, trigger LLM analysis! */
        if (wrote_triage) {
            char upper_path[PATH_MAX];
            snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
            int rfd = open(upper_path, O_RDONLY);
            if (rfd >= 0) {
                char tbuf[4096];
                ssize_t n = read(rfd, tbuf, sizeof(tbuf) - 1);
                close(rfd);
                if (n > 0) {
                    tbuf[n] = '\0';
                    spectral_summon(path, tbuf, (size_t)n);
                }
            }
        }
    }

    free(h);
    fi->fh = 0;
    return 0;
}

HF_CHMOD_SIG(haunted_chmod) {
#if HF_HAS_FI
    (void) fi;
#endif
    if ((mode & 0777) == 0777) {
        spectral_emit_event("CHMOD_777", path, "UPPER", "chmod 777 — SECURITY HORROR!", "CHMOD_777");
    }

    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);
    if (res != 0) {
        int is_dir = 0;
        off_t sz = 0;
        if (spectral_getattr(path, &is_dir, &sz) == 0 && !is_dir) {
            res = execute_spectral_cow(path);
            if (res != 0) return res;
            snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
        } else {
            return -ENOENT;
        }
    } else if (is_lower) {
        res = execute_cow(path);
        if (res != 0) return res;
        snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    }

    if (chmod(resolved_path, mode) == -1) return -errno;
    return 0;
}

HF_CHOWN_SIG(haunted_chown) {
#if HF_HAS_FI
    (void) fi;
#endif
    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);
    if (res != 0) return res;

    if (is_lower) {
        res = execute_cow(path);
        if (res != 0) return res;
        snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    }

    if (chown(resolved_path, uid, gid) == -1) return -errno;
    return 0;
}

HF_UTIMENS_SIG(haunted_utimens) {
#if HF_HAS_FI
    (void) fi;
#endif
    char resolved_path[PATH_MAX];
    int is_lower = 0;
    int res = resolve_path(path, resolved_path, &is_lower);
    if (res != 0) return res;

    if (is_lower) {
        res = execute_cow(path);
        if (res != 0) return res;
        snprintf(resolved_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    }

    if (utimensat(AT_FDCWD, resolved_path, tv, AT_SYMLINK_NOFOLLOW) == -1) return -errno;
    return 0;
}

int haunted_mknod(const char *path, mode_t mode, dev_t rdev) {
    char upper_path[PATH_MAX];
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);

    int res = ensure_parent_dirs(path);
    if (res != 0) return res;

    char wh_path[PATH_MAX];
    get_whiteout_path(path, wh_path);
    unlink(wh_path);

    if (S_ISREG(mode)) {
        res = open(upper_path, O_CREAT | O_EXCL | O_WRONLY, mode);
        if (res >= 0) {
            close(res);
            return 0;
        }
    } else {
        res = mknod(upper_path, mode, rdev);
    }

    if (res == -1) return -errno;
    return 0;
}

struct fuse_operations haunted_oper = {
    .getattr  = haunted_getattr,
    .readdir  = haunted_readdir,
    .open     = haunted_open,
    .read     = haunted_read,
    .write    = haunted_write,
    .unlink   = haunted_unlink,
    .create   = haunted_create,
    .mkdir    = haunted_mkdir,
    .rmdir    = haunted_rmdir,
    .truncate = haunted_truncate,
    .release  = haunted_release,
    .chmod    = haunted_chmod,
    .chown    = haunted_chown,
    .utimens  = haunted_utimens,
    .mknod    = haunted_mknod,
};
