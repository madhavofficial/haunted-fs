#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "state.h"
#include "fs_ops.h"
#include "logger.h"
#include "spectral.h"

int main(int argc, char *argv[]) {
    if (argc < 4) {
        fprintf(stderr, "Usage: %s <lower_dir> <upper_dir> <mount_point> [FUSE options]\n", argv[0]);
        fprintf(stderr, "Env: HAUNTED_BRAIN_HOST (default 127.0.0.1), HAUNTED_BRAIN_PORT (default 1337)\n");
        exit(1);
    }

    struct haunted_state *state = calloc(1, sizeof(struct haunted_state));
    if (!state) {
        perror("Failed to allocate memory");
        exit(1);
    }

    state->lower_dir = realpath(argv[1], NULL);
    state->upper_dir = realpath(argv[2], NULL);

    const char *env_host = getenv("HAUNTED_BRAIN_HOST");
    const char *env_port = getenv("HAUNTED_BRAIN_PORT");
    state->brain_host = strdup(env_host && env_host[0] ? env_host : "127.0.0.1");
    state->brain_port = (env_port && atoi(env_port) > 0) ? atoi(env_port) : 1337;

    if (!state->lower_dir || !state->upper_dir) {
        fprintf(stderr, "Error resolving paths. Make sure lower and upper directories exist.\n");
        free(state->lower_dir);
        free(state->upper_dir);
        free(state->brain_host);
        free(state);
        exit(1);
    }

    spectral_init(state->brain_host, state->brain_port);
    log_init();
    log_msg("Starting Haunted FS\nLower: %s\nUpper: %s\nBrain: %s:%d\n",
            state->lower_dir, state->upper_dir, state->brain_host, state->brain_port);

    int fuse_argc = argc - 2;
    char **fuse_argv = malloc((size_t)fuse_argc * sizeof(char *));
    fuse_argv[0] = argv[0];
    for (int i = 3; i < argc; i++) {
        fuse_argv[i - 2] = argv[i];
    }

    int ret = fuse_main(fuse_argc, fuse_argv, &haunted_oper, state);

    log_close();
    free(state->lower_dir);
    free(state->upper_dir);
    free(state->brain_host);
    free(state);
    free(fuse_argv);

    return ret;
}
