#ifndef FS_OPS_H
#define FS_OPS_H

#include "fuse_compat.h"

extern struct fuse_operations haunted_oper;

HF_CHMOD_SIG(haunted_chmod);
HF_CHOWN_SIG(haunted_chown);
HF_UTIMENS_SIG(haunted_utimens);
int haunted_mknod(const char *path, mode_t mode, dev_t rdev);

#endif // FS_OPS_H
