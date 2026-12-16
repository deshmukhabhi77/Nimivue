#define _POSIX_C_SOURCE 200809L
#include "libtorrserver.h"
#include <arpa/inet.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static void log_callback(const char *msg) {
    if (msg) fprintf(stderr, "%s\n", msg);
}

static int request(int port) {
    struct sockaddr_in address = {0};
    address.sin_family = AF_INET;
    address.sin_port = htons((unsigned short)port);
    address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    const char req[] = "GET /echo HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n";
    const struct timespec delay = {0, 100000000};
    const struct timeval timeout = {2, 0};
    for (int i = 0; i < 100; i++) {
        int fd = socket(AF_INET, SOCK_STREAM, 0);
        if (fd < 0) return 0;
        if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) == 0 &&
            connect(fd, (struct sockaddr *)&address, sizeof(address)) == 0) {
            size_t sent = 0;
            while (sent < sizeof(req)-1) {
                ssize_t n = send(fd, req + sent, sizeof(req)-1-sent, 0);
                if (n <= 0) break;
                sent += (size_t)n;
            }
            char buf[4096] = {0};
            size_t used = 0;
            while (sent == sizeof(req)-1 && used < sizeof(buf)-1) {
                ssize_t n = recv(fd, buf + used, sizeof(buf)-1-used, 0);
                if (n <= 0) break;
                used += (size_t)n;
                buf[used] = 0;
                char *body = strstr(buf, "\r\n\r\n");
                if (body && body[4] &&
                    (!strncmp(buf, "HTTP/1.1 200 ", 13) || !strncmp(buf,"HTTP/1.0 200 ",13))) {
                    close(fd);
                    puts("PASS: loopback /echo returned HTTP 200 with response");
                    return 1;
                }
            }
        }
        close(fd);
        nanosleep(&delay, NULL);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    tsInitLogCallback(log_callback);
    freeStr(NULL);
    tsAddTrackers("");
    int port = tsStart("0", argv[1], "", "");
    if (port < 1 || port > 65535) {
        fprintf(stderr, "Bridge returned invalid port %d\n", port);
        return 1;
    }
    int ok = request(port);
    tsStop();
    if (!ok) return 1;
    puts("PASS: local bridge start, HTTP response and stop");
    return 0;
}
