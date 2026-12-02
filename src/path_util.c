#include "path_util.h"
#include "state.h"
#include "logger.h"
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <libgen.h>
#include <sys/stat.h>

/* Verify that `candidate` is not a symlink and resolves strictly inside `root_dir`. */
static int path_is_safe_under(const char *root_dir, const char *candidate) {
    struct stat st;
    if (lstat(candidate, &st) != 0) return 0;
    if (S_ISLNK(st.st_mode)) return 0;

    char real_root[PATH_MAX];
    char real_cand[PATH_MAX];
    if (!realpath(root_dir, real_root) || !realpath(candidate, real_cand)) {
        return 0;
    }
    size_t rlen = strlen(real_root);
    if (strncmp(real_cand, real_root, rlen) != 0) return 0;
    return (real_cand[rlen] == '/' || real_cand[rlen] == '\0');
}

void get_whiteout_path(const char *path, char *wh_path) {
    char temp_path[PATH_MAX];
    snprintf(temp_path, PATH_MAX, "%s", path);
    
    char *dir = dirname(temp_path);
    char temp_path2[PATH_MAX];
    snprintf(temp_path2, PATH_MAX, "%s", path);
    char *base = basename(temp_path2);
    
    if (strcmp(dir, "/") == 0) {
        snprintf(wh_path, PATH_MAX, "%s/.wh.%s", UNIONFS_DATA->upper_dir, base);
    } else {
        snprintf(wh_path, PATH_MAX, "%s%s/.wh.%s", UNIONFS_DATA->upper_dir, dir, base);
    }
}

int resolve_path(const char *path, char *resolved_path, int *is_lower) {
    char wh_path[PATH_MAX];
    char upper_path[PATH_MAX];
    char lower_path[PATH_MAX];

    snprintf(upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, path);
    snprintf(lower_path, PATH_MAX, "%s%s", UNIONFS_DATA->lower_dir, path);
    get_whiteout_path(path, wh_path);

    // 1. Check if whiteouted (must check FIRST to hide lower files)
    if (access(wh_path, F_OK) == 0) {
        return -ENOENT;
    }

    // 2. Check upper dir (reject symlinks & out-of-root escapes)
    struct stat st;
    if (lstat(upper_path, &st) == 0) {
        if (!path_is_safe_under(UNIONFS_DATA->upper_dir, upper_path)) {
            log_msg("[security] blocked unsafe/symlink upper path: %s\n", path);
            return -EACCES;
        }
        snprintf(resolved_path, PATH_MAX, "%s", upper_path);
        if (is_lower) *is_lower = 0;
        return 0;
    }

    // 3. Check lower dir (reject symlinks & out-of-root escapes)
    if (lstat(lower_path, &st) == 0) {
        if (!path_is_safe_under(UNIONFS_DATA->lower_dir, lower_path)) {
            log_msg("[security] blocked unsafe/symlink lower path: %s\n", path);
            return -EACCES;
        }
        snprintf(resolved_path, PATH_MAX, "%s", lower_path);
        if (is_lower) *is_lower = 1;
        return 0;
    }

    return -ENOENT;
}

int ensure_parent_dirs(const char *path) {
    char dir_path[PATH_MAX];
    char full_upper_path[PATH_MAX];
    snprintf(dir_path, PATH_MAX, "%s", path);
    
    char *parent = dirname(dir_path);
    if (strcmp(parent, "/") == 0 || strcmp(parent, ".") == 0) return 0;

    snprintf(full_upper_path, PATH_MAX, "%s%s", UNIONFS_DATA->upper_dir, parent);
    
    if (access(full_upper_path, F_OK) == 0) return 0;

    // Recursive call to create grandparents
    int res = ensure_parent_dirs(parent);
    if (res != 0) return res;
    
    log_msg("Creating parent directory in upper: %s\n", full_upper_path);
    if (mkdir(full_upper_path, 0755) == -1 && errno != EEXIST) {
        return -errno;
    }
    return 0;
}