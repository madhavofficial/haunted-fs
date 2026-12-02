#ifndef FUSE_COMPAT_H
#define FUSE_COMPAT_H

#ifdef __APPLE__
  #define FUSE_USE_VERSION 26
  #include <fuse.h>
  #define HF_FILLER(filler, buf, name) filler(buf, name, NULL, 0)
  #define HF_GETATTR_SIG(fn) static int fn(const char *path, struct stat *stbuf)
  #define HF_READDIR_SIG(fn) static int fn(const char *path, void *buf, fuse_fill_dir_t filler, off_t offset, struct fuse_file_info *fi)
  #define HF_TRUNCATE_SIG(fn) static int fn(const char *path, off_t size)
  #define HF_CHMOD_SIG(fn) int fn(const char *path, mode_t mode)
  #define HF_CHOWN_SIG(fn) int fn(const char *path, uid_t uid, gid_t gid)
  #define HF_UTIMENS_SIG(fn) int fn(const char *path, const struct timespec tv[2])
  #define HF_HAS_FI 0
#else
  #define FUSE_USE_VERSION 31
  #include <fuse3/fuse.h>
  #define HF_FILLER(filler, buf, name) filler(buf, name, NULL, 0, 0)
  #define HF_GETATTR_SIG(fn) static int fn(const char *path, struct stat *stbuf, struct fuse_file_info *fi)
  #define HF_READDIR_SIG(fn) static int fn(const char *path, void *buf, fuse_fill_dir_t filler, off_t offset, struct fuse_file_info *fi, enum fuse_readdir_flags flags)
  #define HF_TRUNCATE_SIG(fn) static int fn(const char *path, off_t size, struct fuse_file_info *fi)
  #define HF_CHMOD_SIG(fn) int fn(const char *path, mode_t mode, struct fuse_file_info *fi)
  #define HF_CHOWN_SIG(fn) int fn(const char *path, uid_t uid, gid_t gid, struct fuse_file_info *fi)
  #define HF_UTIMENS_SIG(fn) int fn(const char *path, const struct timespec tv[2], struct fuse_file_info *fi)
  #define HF_HAS_FI 1
#endif

#endif // FUSE_COMPAT_H
