#include "cow.h"
#include "state.h"
#include "logger.h"
#include "path_util.h"
#include "spectral.h"
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <errno.h>
#include <limits.h>

#define BUF_SIZE 4096

int execute_cow(const char *path) {
    char lower_path[PATH_MAX];
    char upper_path[PATH_MAX];

    snprintf(lower_path, PATH_MAX, "%s%s", UNIONFS_DATA->lower_dir, path);
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);

    log_msg("Executing CoW (Physical -> Upper) for %s\n", path);
    spectral_emit_event("COW", path, "UPPER", "Copy-on-Write from lower -> MOOO!", "COW");

    int res = ensure_parent_dirs(path);
    if (res != 0) return res;

    int fd_lower = open(lower_path, O_RDONLY | O_NOFOLLOW);
    if (fd_lower == -1) return -errno;

    struct stat st;
    if (fstat(fd_lower, &st) == -1) {
        close(fd_lower);
        return -errno;
    }

    int fd_upper = open(upper_path, O_WRONLY | O_CREAT | O_TRUNC | O_NOFOLLOW, st.st_mode);
    if (fd_upper == -1) {
        close(fd_lower);
        return -errno;
    }

    char buf[BUF_SIZE];
    ssize_t bytes_read, bytes_written;

    while ((bytes_read = read(fd_lower, buf, BUF_SIZE)) > 0) {
        char *ptr = buf;
        while (bytes_read > 0) {
            bytes_written = write(fd_upper, ptr, (size_t)bytes_read);
            if (bytes_written <= 0) {
                close(fd_lower);
                close(fd_upper);
                return -errno;
            }
            bytes_read -= bytes_written;
            ptr += bytes_written;
        }
    }

    close(fd_lower);
    close(fd_upper);

    chmod(upper_path, st.st_mode);
    if (chown(upper_path, st.st_uid, st.st_gid) != 0) {
        /* Ignore EPERM when running unprivileged */
    }

    return 0;
}

int execute_spectral_cow(const char *path) {
    char upper_path[PATH_MAX];
    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);

    log_msg("Executing Spectral CoW (Ghost -> Upper) for %s\n", path);
    spectral_emit_event("COW", path, "UPPER", "Spectral Copy-on-Write (Ghost -> Real) MOOO!", "COW");

    int res = ensure_parent_dirs(path);
    if (res != 0) return res;

    char *data = NULL;
    size_t len = 0;
    if (spectral_read(path, "", &data, &len) != 0) {
        data = NULL;
        len = 0;
    }

    int fd = open(upper_path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd == -1) {
        free(data);
        return -errno;
    }

    if (data && len > 0) {
        size_t written = 0;
        while (written < len) {
            ssize_t n = write(fd, data + written, len - written);
            if (n <= 0) break;
            written += (size_t)n;
        }
    }

    close(fd);
    free(data);
    return 0;
}
