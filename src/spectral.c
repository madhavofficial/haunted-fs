#define _GNU_SOURCE
#include "spectral.h"
#include "logger.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static char g_brain_host[256] = "127.0.0.1";
static int g_brain_port = 1337;

/* Synchronized connection-cache & offline cooldown state across FUSE worker threads. */
static pthread_mutex_t g_spectral_mu = PTHREAD_MUTEX_INITIALIZER;
static struct sockaddr_in g_cached_addr;
static int g_has_cached_addr = 0;
static time_t g_brain_down_until = 0;

#define BRAIN_OFFLINE_COOLDOWN_SEC 15
#define FAST_CONNECT_TIMEOUT_MS 400

void spectral_init(const char *host, int port) {
    pthread_mutex_lock(&g_spectral_mu);
    if (host && host[0]) {
        snprintf(g_brain_host, sizeof(g_brain_host), "%s", host);
    }
    if (port > 0) {
        g_brain_port = port;
    }
    g_has_cached_addr = 0;
    g_brain_down_until = 0;
    pthread_mutex_unlock(&g_spectral_mu);
}

static void url_encode(const char *src, char *dst, size_t dst_size) {
    static const char hex[] = "0123456789ABCDEF";
    size_t j = 0;
    for (size_t i = 0; src && src[i] && j + 4 < dst_size; i++) {
        unsigned char c = (unsigned char)src[i];
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
            (c >= '0' && c <= '9') || c == '-' || c == '_' || c == '.' || c == '/' || c == ',') {
            dst[j++] = (char)c;
        } else {
            dst[j++] = '%';
            dst[j++] = hex[(c >> 4) & 0xF];
            dst[j++] = hex[c & 0xF];
        }
    }
    dst[j] = '\0';
}

/* Non-blocking TCP connect with a bounded millisecond timeout (prevents 40s stalls). */
static int connect_with_timeout(int fd, const struct sockaddr *addr, socklen_t addrlen, int timeout_ms) {
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0) return -1;
    if (fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) return -1;

    int rc = connect(fd, addr, addrlen);
    if (rc == 0) {
        fcntl(fd, F_SETFL, flags);
        return 0;
    }
    if (errno != EINPROGRESS) {
        int saved = errno;
        fcntl(fd, F_SETFL, flags);
        errno = saved;
        return -1;
    }

    struct timespec start_ts, now_ts;
    clock_gettime(CLOCK_MONOTONIC, &start_ts);

    int sel;
    for (;;) {
        clock_gettime(CLOCK_MONOTONIC, &now_ts);
        long elapsed_ms = (now_ts.tv_sec - start_ts.tv_sec) * 1000L +
                          (now_ts.tv_nsec - start_ts.tv_nsec) / 1000000L;
        long rem_ms = timeout_ms - elapsed_ms;
        if (rem_ms <= 0) {
            sel = 0;
            break;
        }

        fd_set wfds;
        FD_ZERO(&wfds);
        FD_SET(fd, &wfds);

        struct timeval tv;
        tv.tv_sec = rem_ms / 1000;
        tv.tv_usec = (rem_ms % 1000) * 1000;

        sel = select(fd + 1, NULL, &wfds, NULL, &tv);
        if (sel < 0 && errno == EINTR) continue;
        break;
    }

    if (sel <= 0) {
        fcntl(fd, F_SETFL, flags);
        errno = (sel == 0) ? ETIMEDOUT : errno;
        return -1;
    }

    int so_err = 0;
    socklen_t len = sizeof(so_err);
    if (getsockopt(fd, SOL_SOCKET, SO_ERROR, &so_err, &len) < 0 || so_err != 0) {
        fcntl(fd, F_SETFL, flags);
        errno = so_err ? so_err : ECONNREFUSED;
        return -1;
    }

    fcntl(fd, F_SETFL, flags);
    return 0;
}

/* Reliable send loop handling partial writes and EINTR. */
static int send_all(int fd, const char *buf, size_t len) {
    size_t sent = 0;
    while (sent < len) {
        ssize_t n = send(fd, buf + sent, len - sent, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (n == 0) return -1;
        sent += (size_t)n;
    }
    return 0;
}

/* Decode HTTP/1.1 Transfer-Encoding: chunked body in place. */
static size_t decode_chunked(char *buf, size_t len) {
    size_t r = 0, w = 0;
    while (r < len) {
        char *line_end = strstr(buf + r, "\r\n");
        if (!line_end) break;
        size_t chunk_sz = (size_t)strtoull(buf + r, NULL, 16);
        r = (size_t)((line_end + 2) - buf);
        if (chunk_sz == 0) break;
        if (r + chunk_sz > len) chunk_sz = len - r;
        memmove(buf + w, buf + r, chunk_sz);
        w += chunk_sz;
        r += chunk_sz;
        if (r + 2 <= len && buf[r] == '\r' && buf[r + 1] == '\n') {
            r += 2;
        }
    }
    buf[w] = '\0';
    return w;
}

static void mark_brain_offline(void) {
    pthread_mutex_lock(&g_spectral_mu);
    g_brain_down_until = time(NULL) + BRAIN_OFFLINE_COOLDOWN_SEC;
    pthread_mutex_unlock(&g_spectral_mu);
}

/*
 * Minimal zero-dependency HTTP/1.1 client over POSIX TCP sockets.
 * Uses a mutex-protected cached IP + 1s non-blocking connect + 15s offline cooldown
 * so even the very FIRST offline read after stopping the brain fails fast (<1s).
 * Returns:
 *   0  on HTTP response received (*status_code populated),
 *  -2  when Spectral Brain TCP endpoint is unreachable (triggers C offline fallback),
 *  -1  on other protocol/timeout errors.
 */
static int http_request(
    const char *method,
    const char *uri,
    const char *body,
    size_t body_len,
    int timeout_sec,
    int *status_code,
    char **resp_body,
    size_t *resp_len
) {
    if (status_code) *status_code = 0;
    if (resp_body) *resp_body = NULL;
    if (resp_len) *resp_len = 0;

    time_t now = time(NULL);
    struct sockaddr_in target_addr;
    int use_cached = 0;
    char host_copy[256];
    int port_copy = 1337;

    pthread_mutex_lock(&g_spectral_mu);
    if (g_brain_down_until > now) {
        pthread_mutex_unlock(&g_spectral_mu);
        return -2;
    }
    snprintf(host_copy, sizeof(host_copy), "%s", g_brain_host);
    port_copy = g_brain_port;
    if (g_has_cached_addr) {
        target_addr = g_cached_addr;
        use_cached = 1;
    }
    pthread_mutex_unlock(&g_spectral_mu);

    int fd = -1;

    /* Fast path: connect directly to previously resolved IP without DNS round-trip */
    if (use_cached) {
        fd = socket(AF_INET, SOCK_STREAM, 0);
        if (fd >= 0) {
            if (connect_with_timeout(fd, (struct sockaddr *)&target_addr, sizeof(target_addr), FAST_CONNECT_TIMEOUT_MS) == 0) {
                goto connected;
            }
            close(fd);
            fd = -1;
            /* Cached IP refused/timed out: enter cooldown immediately so first offline cat is fast! */
            log_msg("[spectral] fast connect to cached %s:%d failed (errno=%d); entering %ds offline cooldown\n",
                    host_copy, port_copy, errno, BRAIN_OFFLINE_COOLDOWN_SEC);
            pthread_mutex_lock(&g_spectral_mu);
            g_has_cached_addr = 0; /* Re-resolve DNS once cooldown expires in case container IP changed */
            g_brain_down_until = time(NULL) + BRAIN_OFFLINE_COOLDOWN_SEC;
            pthread_mutex_unlock(&g_spectral_mu);
            return -2;
        }
    }

    /* Cold path (startup or post-cooldown reconnect): resolve DNS once and cache IPv4 address */
    struct addrinfo hints, *res = NULL;
    memset(&hints, 0, sizeof(hints));
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;

    char port_str[16];
    snprintf(port_str, sizeof(port_str), "%d", port_copy);
    if (getaddrinfo(host_copy, port_str, &hints, &res) != 0 || !res) {
        log_msg("[spectral] DNS failed for %s:%d; entering %ds offline cooldown\n",
                host_copy, port_copy, BRAIN_OFFLINE_COOLDOWN_SEC);
        mark_brain_offline();
        return -2;
    }

    fd = socket(res->ai_family, res->ai_socktype, res->ai_protocol);
    if (fd < 0) {
        freeaddrinfo(res);
        return -1;
    }

    if (connect_with_timeout(fd, res->ai_addr, res->ai_addrlen, FAST_CONNECT_TIMEOUT_MS) < 0) {
        int err = errno;
        close(fd);
        freeaddrinfo(res);
        log_msg("[spectral] connect(%s:%d) failed: errno=%d (%s); entering %ds offline cooldown\n",
                host_copy, port_copy, err, strerror(err), BRAIN_OFFLINE_COOLDOWN_SEC);
        mark_brain_offline();
        return -2;
    }

    if (res->ai_addrlen == sizeof(struct sockaddr_in)) {
        pthread_mutex_lock(&g_spectral_mu);
        memcpy(&g_cached_addr, res->ai_addr, sizeof(struct sockaddr_in));
        g_has_cached_addr = 1;
        g_brain_down_until = 0;
        pthread_mutex_unlock(&g_spectral_mu);
    }
    freeaddrinfo(res);

connected: ;
    struct timeval tv;
    tv.tv_sec = timeout_sec;
    tv.tv_usec = 0;
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof(tv));

    char header[4096];
    int hlen = snprintf(
        header, sizeof(header),
        "%s %s HTTP/1.1\r\n"
        "Host: %s:%d\r\n"
        "Connection: close\r\n"
        "Content-Length: %zu\r\n\r\n",
        method, uri, host_copy, port_copy, body_len
    );
    if (hlen <= 0 || (size_t)hlen >= sizeof(header)) {
        close(fd);
        return -1;
    }

    if (send_all(fd, header, (size_t)hlen) != 0) {
        log_msg("[spectral] send header failed for %s: errno=%d\n", uri, errno);
        close(fd);
        return -1;
    }
    if (body && body_len > 0 && send_all(fd, body, body_len) != 0) {
        log_msg("[spectral] send body failed for %s: errno=%d\n", uri, errno);
        close(fd);
        return -1;
    }

    size_t cap = 16384;
    size_t total = 0;
    char *buf = malloc(cap);
    if (!buf) {
        close(fd);
        return -1;
    }

    for (;;) {
        if (total + 4096 >= cap) {
            cap *= 2;
            if (cap > 2 * 1024 * 1024) break;
            char *nbuf = realloc(buf, cap);
            if (!nbuf) {
                free(buf);
                close(fd);
                return -1;
            }
            buf = nbuf;
        }
        ssize_t n = recv(fd, buf + total, cap - total - 1, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            log_msg("[spectral] recv error on %s: errno=%d (%s), bytes_so_far=%zu\n",
                    uri, errno, strerror(errno), total);
            break;
        }
        if (n == 0) break;
        total += (size_t)n;
    }
    close(fd);
    buf[total] = '\0';

    char *hdr_end = strstr(buf, "\r\n\r\n");
    if (!hdr_end) {
        log_msg("[spectral] malformed/empty HTTP response for %s (total=%zu)\n", uri, total);
        free(buf);
        return -1;
    }

    int code = 0;
    sscanf(buf, "HTTP/%*s %d", &code);
    if (status_code) *status_code = code;

    *hdr_end = '\0';
    int is_chunked = (strcasestr(buf, "transfer-encoding: chunked") != NULL);

    char *body_start = hdr_end + 4;
    size_t blen = total - (size_t)(body_start - buf);

    if (resp_body) {
        char *out = malloc(blen + 1);
        if (!out) {
            free(buf);
            return -1;
        }
        memcpy(out, body_start, blen);
        out[blen] = '\0';
        if (is_chunked) {
            blen = decode_chunked(out, blen);
        }
        *resp_body = out;
        if (resp_len) *resp_len = blen;
    }

    free(buf);
    return 0;
}

/* --- Built-in C Offline Fallback when Spectral Brain is unreachable --- */

static int offline_getattr(const char *path, int *is_dir, off_t *size) {
    if (strcmp(path, "/ghosts") == 0 || strcmp(path, "/triage") == 0 || strcmp(path, "/cursed") == 0) {
        if (is_dir) *is_dir = 1;
        if (size) *size = 4096;
        return 0;
    }
    if (strcmp(path, "/haunted-offline.txt") == 0 ||
        strcmp(path, "/ghosts/brain-offline-notice.txt") == 0 ||
        strcmp(path, "/triage/README-brain-offline.txt") == 0 ||
        strcmp(path, "/cursed/do-not-delete.txt") == 0) {
        if (is_dir) *is_dir = 0;
        if (size) *size = 512;
        return 0;
    }
    return -1;
}

static int offline_readdir(const char *path, char *out_buf, size_t buf_size) {
    if (strcmp(path, "/") == 0) {
        snprintf(out_buf, buf_size, "F:haunted-offline.txt\nD:ghosts\nD:triage\nD:cursed\n");
        return 0;
    }
    if (strcmp(path, "/ghosts") == 0) {
        snprintf(out_buf, buf_size, "F:brain-offline-notice.txt\n");
        return 0;
    }
    if (strcmp(path, "/triage") == 0) {
        snprintf(out_buf, buf_size, "F:README-brain-offline.txt\n");
        return 0;
    }
    if (strcmp(path, "/cursed") == 0) {
        snprintf(out_buf, buf_size, "F:do-not-delete.txt\n");
        return 0;
    }
    return -1;
}

static int offline_read(const char *path, char **out_data, size_t *out_len) {
    char host_copy[256];
    int port_copy = 1337;
    pthread_mutex_lock(&g_spectral_mu);
    snprintf(host_copy, sizeof(host_copy), "%s", g_brain_host);
    port_copy = g_brain_port;
    pthread_mutex_unlock(&g_spectral_mu);

    char msg[1024];
    int n = snprintf(
        msg, sizeof(msg),
        "[Haunted FS :: C FUSE Offline Fallback]\n"
        "Path: %s\n"
        "Spectral Brain (%s:%d) is currently unreachable (cached fast-fail active for %ds).\n"
        "Physical UnionFS (lower/upper/CoW/whiteouts) remains 100%% operational.\n"
        "Start the Spectral Brain (`docker compose up -d` or `python3 brain/server.py`) for live LLM synthesis.\n",
        path, host_copy, port_copy, BRAIN_OFFLINE_COOLDOWN_SEC
    );
    if (n <= 0) return -1;
    char *copy = malloc((size_t)n + 1);
    if (!copy) return -1;
    memcpy(copy, msg, (size_t)n + 1);
    *out_data = copy;
    if (out_len) *out_len = (size_t)n;
    return 0;
}

/* --- Public Spectral Bridge API --- */

int spectral_getattr(const char *path, int *is_dir, off_t *size) {
    char enc[2048];
    url_encode(path, enc, sizeof(enc));

    char uri[2560];
    snprintf(uri, sizeof(uri), "/fuse/getattr?path=%s", enc);

    int status = 0;
    char *body = NULL;
    size_t blen = 0;
    int rc = http_request("GET", uri, NULL, 0, 5, &status, &body, &blen);
    if (rc == -2) {
        free(body);
        return offline_getattr(path, is_dir, size);
    }
    if (rc != 0 || status != 200 || !body) {
        free(body);
        return -1;
    }

    char kind = 'F';
    long long sz = 0;
    if (sscanf(body, "%c:%lld", &kind, &sz) == 2) {
        if (is_dir) *is_dir = (kind == 'D');
        if (size) *size = (off_t)sz;
        free(body);
        return 0;
    }

    free(body);
    return -1;
}

int spectral_readdir(const char *path, const char *siblings, char *out_buf, size_t buf_size) {
    char enc_path[1536], enc_sib[1536];
    url_encode(path, enc_path, sizeof(enc_path));
    url_encode(siblings ? siblings : "", enc_sib, sizeof(enc_sib));

    char uri[3584];
    snprintf(uri, sizeof(uri), "/fuse/readdir?path=%s&siblings=%s", enc_path, enc_sib);

    int status = 0;
    char *body = NULL;
    size_t blen = 0;
    int rc = http_request("GET", uri, NULL, 0, 30, &status, &body, &blen);
    if (rc == -2) {
        free(body);
        return offline_readdir(path, out_buf, buf_size);
    }
    if (rc != 0 || status != 200 || !body) {
        free(body);
        return -1;
    }

    snprintf(out_buf, buf_size, "%s", body);
    free(body);
    return 0;
}

int spectral_read(const char *path, const char *siblings, char **out_data, size_t *out_len) {
    char enc_path[1536], enc_sib[1536];
    url_encode(path, enc_path, sizeof(enc_path));
    url_encode(siblings ? siblings : "", enc_sib, sizeof(enc_sib));

    char uri[3584];
    snprintf(uri, sizeof(uri), "/fuse/read?path=%s&siblings=%s", enc_path, enc_sib);

    int status = 0;
    int rc = http_request("GET", uri, NULL, 0, 45, &status, out_data, out_len);
    if (rc == -2) {
        free(*out_data);
        *out_data = NULL;
        *out_len = 0;
        return offline_read(path, out_data, out_len);
    }
    if (rc != 0 || status != 200) {
        log_msg("[spectral] spectral_read(%s) failed: rc=%d status=%d\n", path, rc, status);
        free(*out_data);
        *out_data = NULL;
        *out_len = 0;
        return -1;
    }
    return 0;
}

void spectral_emit_event(const char *op, const char *path, const char *layer, const char *detail, const char *sound) {
    char ep[1024], ed[1024];
    url_encode(path ? path : "/", ep, sizeof(ep));
    url_encode(detail ? detail : "", ed, sizeof(ed));

    char uri[3072];
    snprintf(
        uri, sizeof(uri),
        "/fuse/event?op=%s&path=%s&layer=%s&detail=%s&sound=%s",
        op ? op : "SYSCALL", ep, layer ? layer : "POSIX", ed, sound ? sound : ""
    );

    int status = 0;
    http_request("POST", uri, NULL, 0, 2, &status, NULL, NULL);
}

void spectral_summon(const char *path, const char *body, size_t body_len) {
    char ep[1536];
    url_encode(path ? path : "/triage/log.txt", ep, sizeof(ep));

    char uri[2048];
    snprintf(uri, sizeof(uri), "/fuse/summon?path=%s", ep);

    int status = 0;
    http_request("POST", uri, body, body_len, 8, &status, NULL, NULL);
}

int spectral_unlink(const char *path) {
    char ep[1536];
    url_encode(path ? path : "/", ep, sizeof(ep));

    char uri[2048];
    snprintf(uri, sizeof(uri), "/fuse/unlink?path=%s", ep);

    int status = 0;
    char *body = NULL;
    size_t blen = 0;
    if (http_request("POST", uri, NULL, 0, 4, &status, &body, &blen) == 0 && status == 200 && body) {
        int res = (strncmp(body, "RESURRECT", 9) == 0) ? 1 : 0;
        free(body);
        return res;
    }
    free(body);
    return 0;
}
