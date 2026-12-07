/* The pedal's console on the network: what an editor reaches on a Raspberry Pi over Ethernet or Wi-Fi (core/hrpedal.c).
 *
 *     hr_service IMAGE [--port N] [--bind ADDRESS] [--mode M] [--flash FILE]
 *
 * --flash names the file that is the pedal's flash chip: what the pedal keeps (presets, settings) is kept there from one run
 * to the next. Without it the pedal forgets when the program ends.
 *
 * IMAGE is base-image.bin of the folder that tools/lift_base_pedal.py wrote. The program listens on a TCP port (5155 unless
 * told another; on every address of the machine unless --bind names one). One editor at a time: what it sends is taken line
 * by line, each line is given to the pedal's own console, and what the pedal answers goes back as the pedal sends it. A second
 * connection is told "ERR busy" and closed. Nothing asks who connects: this is for a network that is one's own.
 *
 * No sound card yet: the pedal's sound task is given blocks of silence at the pace of real blocks, so that what the console
 * says of levels and costs is what a pedal with nothing plugged in says. Lines are done between two blocks. Stops at SIGINT or
 * SIGTERM. */
#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "hrpedal.h"

enum { LINE = 1024, BLOCK_NS = 2666667, FAR_BEHIND = 64 };

static volatile sig_atomic_t stop;

static void on_signal(int number)
{
    (void)number;
    stop = 1;
}

static long long now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (long long)t.tv_sec * 1000000000LL + t.tv_nsec;
}

/* What the pedal answers goes to the editor whole; an editor that does not take it for two seconds is let go. */
static void to_editor(const uint8_t *bytes, unsigned count, void *to)
{
    int *editor = to;
    long long until = now_ns() + 2000000000LL;
    while (count && *editor >= 0) {
        ssize_t sent = send(*editor, bytes, count, MSG_NOSIGNAL);
        if (sent > 0) {
            bytes += sent;
            count -= (unsigned)sent;
        } else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK) && now_ns() < until) {
            struct pollfd p = { *editor, POLLOUT, 0 };
            poll(&p, 1, 50);
        } else if (!(sent < 0 && errno == EINTR)) {
            close(*editor);
            *editor = -1;
        }
    }
}

int main(int argc, char **argv)
{
    static const int32_t silence[HR_PEDAL_FRAMES];
    struct sockaddr_in where;
    char line[LINE];
    size_t have = 0;
    long long due;
    unsigned long lines = 0, blocks = 0;
    int port = 5155, mode = 2, listener, editor = -1, one = 1, k, skipping = 0;
    const char *bind_to = 0, *flash = 0;
    if (argc < 2)
        return fprintf(stderr, "usage: hr_service IMAGE [--port N] [--bind ADDRESS] [--mode M] [--flash FILE]\n"), 2;
    for (k = 2; k + 1 < argc; k += 2)
        if (!strcmp(argv[k], "--port"))
            port = atoi(argv[k + 1]);
        else if (!strcmp(argv[k], "--bind"))
            bind_to = argv[k + 1];
        else if (!strcmp(argv[k], "--mode"))
            mode = atoi(argv[k + 1]);
        else if (!strcmp(argv[k], "--flash"))
            flash = argv[k + 1];
        else
            return fprintf(stderr, "%s is no option\n", argv[k]), 2;
    if (flash && hr_pedal_flash(flash))
        return fprintf(stderr, "%s cannot be the pedal's flash: %s\n", flash, strerror(errno)), 1;
    if (hr_pedal_start(argv[1], mode))
        return fprintf(stderr, "the pedal does not start: %s\n", hr_pedal_fault()), 1;
    memset(&where, 0, sizeof where);
    where.sin_family = AF_INET;
    where.sin_port = htons((uint16_t)port);
    where.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind_to && inet_pton(AF_INET, bind_to, &where.sin_addr) != 1)
        return fprintf(stderr, "%s is no address\n", bind_to), 2;
    listener = socket(AF_INET, SOCK_STREAM, 0);
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (listener < 0 || bind(listener, (struct sockaddr *)&where, sizeof where) || listen(listener, 2))
        return fprintf(stderr, "port %d cannot be listened on: %s\n", port, strerror(errno)), 1;
    fcntl(listener, F_SETFL, fcntl(listener, F_GETFL) | O_NONBLOCK);
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    signal(SIGPIPE, SIG_IGN);
    printf("hr_service: the pedal's console on port %d, mode %d; no sound card: blocks of silence at the pace of real ones\n", port, mode);
    fflush(stdout);
    due = now_ns();
    while (!stop && !hr_pedal_fault()) {
        struct pollfd p[2] = { { listener, POLLIN, 0 }, { editor, POLLIN, 0 } };
        long long wait = due - now_ns();
        if (wait <= 0) {                                /* a block is due */
            int32_t left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES];
            if (wait < -(long long)FAR_BEHIND * BLOCK_NS) {
                due = now_ns();                         /* a long line was done: the blocks it took are not made up for */
                ++skipping;
            }
            hr_pedal_block(silence, left, right);
            ++blocks;
            due += BLOCK_NS;
            continue;
        }
        if (poll(p, editor >= 0 ? 2 : 1, (int)(wait / 1000000)) <= 0)
            continue;
        if (p[0].revents & POLLIN) {
            int come = accept(listener, 0, 0);
            if (come >= 0 && editor >= 0) {
                static const char busy[] = "ERR busy\n";
                send(come, busy, sizeof busy - 1, MSG_NOSIGNAL);
                close(come);
            } else if (come >= 0) {
                editor = come;
                have = 0;
                setsockopt(editor, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
                fcntl(editor, F_SETFL, fcntl(editor, F_GETFL) | O_NONBLOCK);
            }
        }
        if (editor >= 0 && (p[1].revents & (POLLIN | POLLHUP | POLLERR))) {
            char got[512];
            ssize_t n = recv(editor, got, sizeof got, 0), i;
            if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) {
                close(editor);
                editor = -1;
            }
            for (i = 0; i < n && editor >= 0; ++i)
                if (got[i] == '\n') {
                    if (have && line[have - 1] == '\r')
                        --have;
                    line[have] = 0;
                    if (have < LINE - 1 && have) {      /* a line that was too long was cut off and is not given */
                        hr_pedal_line(line, to_editor, &editor);
                        ++lines;
                    }
                    have = 0;
                } else if (have < LINE - 1)
                    line[have++] = got[i];
                else
                    have = LINE - 1;
        }
    }
    if (hr_pedal_fault())
        fprintf(stderr, "the pedal's code stopped: %s\n", hr_pedal_fault());
    printf("hr_service: %lu lines, %lu blocks; %d times far behind the blocks' pace\n", lines, blocks, skipping);
    return hr_pedal_fault() ? 1 : 0;
}
