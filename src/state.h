#ifndef STATE_H
#define STATE_H

#include "fuse_compat.h"

struct haunted_state {
    char *lower_dir;
    char *upper_dir;
    char *brain_host;
    int brain_port;
};

#define UNIONFS_DATA ((struct haunted_state *) fuse_get_context()->private_data)

#endif // STATE_H
