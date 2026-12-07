/* HyperRig on a Raspberry Pi as a program: the pedal's sound through a sound card, and the pedal's console on the network for
 * an editor (core/hrpedal.c, core/hrkey.c).
 *
 *     hr_service IMAGE (--key FILE | --open) [--port N] [--bind ADDRESS] [--mode M] [--flash FILE]
 *                [--card DEVICE [--input left|right] [--mute]]
 *
 * IMAGE is base-image.bin of the folder that tools/lift_base_pedal.py wrote.
 *
 * The console. The program listens on a TCP port (5155 unless told another; on every address of the machine unless --bind
 * names one). One editor at a time; a second connection is told "ERR busy" and closed. A connection is greeted with
 * "HRPI 1 NONCE" and has five seconds to answer "HRPI MARK", the mark that only the key of FILE makes of that nonce
 * (core/hrkey.h); after "HRPI ok" what it sends is taken line by line, each line is given to the pedal's own console, and what
 * the pedal answers goes back as the pedal sends it. A wrong mark is told "HRPI no", and nothing is listened to for a second.
 * --open leaves the key out, for a trial on a network that is one's own: the greeting is then "HRPI 0". One of the two must be
 * said.
 *
 * --flash names the file that is the pedal's flash chip: what the pedal keeps (presets, settings) is kept there from one run
 * to the next. Without it the pedal forgets when the program ends.
 *
 * The sound. With --card (a build with the ALSA library: make ... ALSA=1) the card's input goes through the pedal's sound path
 * and comes out of the card's two outputs, block for block of 128 frames at 48 kHz; --input says which of the card's two
 * input channels is the instrument (left unless told); --mute sends silence out instead of the sound, for a trial that must
 * not be heard. Without --card the pedal's sound task is given blocks of silence at the pace of real ones. Lines are done
 * between two blocks, and a line that waits for the sound task lets blocks go by. Stops at SIGINT or SIGTERM, and says what
 * it did. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#ifdef HR_ALSA
#include <alsa/asoundlib.h>
#endif
#include "hrkey.h"
#include "hrpedal.h"

enum { LINE = 1024, BLOCK_NS = 2666667, FAR_BEHIND = 64, RATE = 48000, FRAMES = HR_PEDAL_FRAMES };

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

/* --- the sound --- */
static unsigned long blocks, late, again;               /* blocks made; blocks that took longer than a block lasts; the card begun again */
static double longest_us;
static int muted, input_channel;

static void one_block(const int32_t *in, int32_t *left, int32_t *right)
{
    long long from = now_ns();
    double took;
    hr_pedal_block(in, left, right);
    took = (double)(now_ns() - from) / 1e3;
    if (took > longest_us)
        longest_us = took;
    late += took > BLOCK_NS / 1e3;
    ++blocks;
}

#ifdef HR_ALSA
static snd_pcm_t *card_in, *card_out;

static int open_one(snd_pcm_t **pcm, const char *device, snd_pcm_stream_t way)
{
    snd_pcm_hw_params_t *hw;
    snd_pcm_sw_params_t *sw;
    snd_pcm_uframes_t period = FRAMES, buffer = 2 * FRAMES;
    unsigned rate = RATE;
    int said = snd_pcm_open(pcm, device, way, 0);
    if (said < 0)
        return fprintf(stderr, "%s: %s\n", device, snd_strerror(said)), -1;
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(*pcm, hw);
    if ((said = snd_pcm_hw_params_set_access(*pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0 ||
        (said = snd_pcm_hw_params_set_format(*pcm, hw, SND_PCM_FORMAT_S32_LE)) < 0 ||
        (said = snd_pcm_hw_params_set_channels(*pcm, hw, 2)) < 0 ||
        (said = snd_pcm_hw_params_set_rate_near(*pcm, hw, &rate, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_period_size_near(*pcm, hw, &period, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_buffer_size_near(*pcm, hw, &buffer)) < 0 ||
        (said = snd_pcm_hw_params(*pcm, hw)) < 0)
        return fprintf(stderr, "%s: the card does not take 32-bit, two channels, %d Hz, blocks of %d: %s\n", device, RATE, FRAMES, snd_strerror(said)), -1;
    if (rate != RATE || period != FRAMES)
        return fprintf(stderr, "%s: the card gives %u Hz and blocks of %lu, not %d and %d\n", device, rate, (unsigned long)period, RATE, FRAMES), -1;
    snd_pcm_sw_params_alloca(&sw);
    snd_pcm_sw_params_current(*pcm, sw);
    snd_pcm_sw_params_set_avail_min(*pcm, sw, FRAMES);
    snd_pcm_sw_params_set_start_threshold(*pcm, sw, way == SND_PCM_STREAM_PLAYBACK ? buffer : 1);
    if ((said = snd_pcm_sw_params(*pcm, sw)) < 0)
        return fprintf(stderr, "%s: %s\n", device, snd_strerror(said)), -1;
    return 0;
}

/* Both directions ready and started together: two blocks of silence wait in the output. */
static int card_begin(void)
{
    static int32_t silence[2 * FRAMES * 2];
    int said;
    snd_pcm_drop(card_in);
    snd_pcm_drop(card_out);
    if ((said = snd_pcm_prepare(card_out)) < 0 || (said = snd_pcm_prepare(card_in)) < 0)
        return fprintf(stderr, "the card does not start: %s\n", snd_strerror(said)), -1;
    if (snd_pcm_writei(card_out, silence, 2 * FRAMES) != (snd_pcm_sframes_t)(2 * FRAMES))
        return fprintf(stderr, "the output does not take its first blocks\n"), -1;
    if ((said = snd_pcm_start(card_in)) < 0)
        return fprintf(stderr, "the input does not start: %s\n", snd_strerror(said)), -1;
    return 0;
}

/* A block of the card: its input through the pedal, to its outputs. The card's words have 32 bits, the pedal's samples 24. */
static void card_block(void *to)
{
    int32_t frames[2 * FRAMES], in[FRAMES], left[FRAMES], right[FRAMES];
    int i;
    (void)to;
    if (snd_pcm_readi(card_in, frames, FRAMES) != (snd_pcm_sframes_t)FRAMES) {
        ++again;                                        /* the card ran over or dry: both begin again, and it is counted */
        if (card_begin())
            stop = 1;
        return;
    }
    for (i = 0; i < FRAMES; ++i)
        in[i] = frames[2 * i + input_channel] >> 8;
    one_block(in, left, right);
    for (i = 0; i < FRAMES; ++i) {
        frames[2 * i] = muted ? 0 : (int32_t)((uint32_t)left[i] << 8);
        frames[2 * i + 1] = muted ? 0 : (int32_t)((uint32_t)right[i] << 8);
    }
    if (snd_pcm_writei(card_out, frames, FRAMES) != (snd_pcm_sframes_t)FRAMES) {
        ++again;
        if (card_begin())
            stop = 1;
    }
}
#endif

static void silent_block(void *to)
{
    static const int32_t silence[FRAMES];
    int32_t left[FRAMES], right[FRAMES];
    (void)to;
    one_block(silence, left, right);
}

static double between_us;                               /* the time of the blocks that went by inside the line that is being done */
static void (*a_block)(void *to) = silent_block;

/* A block that goes by while a line of the console waits for the sound task: its time is not the line's. */
static void block_between(void *to)
{
    long long from = now_ns();
    a_block(to);
    between_us += (double)(now_ns() - from) / 1e3;
}

/* --- the console --- */
static int listener = -1, editor = -1, through;         /* through: the editor showed the key, or none is asked for */
static uint8_t key[HR_KEY_BYTES], nonce[HR_KEY_NONCE];
static int keyed;
static long long answer_by, quiet_until;
static char line[LINE];
static size_t have;
static unsigned long lines, refused;
static double longest_line_us;                          /* the line that took longest, without the blocks that went by in its waits */
static char longest_line[16];

static void say(const char *text)
{
    if (editor >= 0)
        send(editor, text, strlen(text), MSG_NOSIGNAL);
}

static void let_go(void)
{
    if (editor >= 0)
        close(editor);
    editor = -1;
    through = 0;
    have = 0;
}

/* What the pedal answers goes to the editor whole; an editor that does not take it for two seconds is let go. */
static void to_editor(const uint8_t *bytes, unsigned count, void *to)
{
    long long until = now_ns() + 2000000000LL;
    (void)to;
    while (count && editor >= 0) {
        ssize_t sent = send(editor, bytes, count, MSG_NOSIGNAL);
        if (sent > 0) {
            bytes += sent;
            count -= (unsigned)sent;
        } else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK) && now_ns() < until) {
            struct pollfd p = { editor, POLLOUT, 0 };
            poll(&p, 1, 20);
        } else if (!(sent < 0 && errno == EINTR))
            let_go();
    }
}

static void a_line(void)
{
    if (through) {
        long long from = now_ns();
        double took;
        between_us = 0;
        hr_pedal_line(line, to_editor, 0);
        took = (double)(now_ns() - from) / 1e3 - between_us;
        if (took > longest_line_us) {
            longest_line_us = took;
            snprintf(longest_line, sizeof longest_line, "%.*s", (int)strcspn(line, " "), line);
        }
        ++lines;
        return;
    }
    {                                                   /* before anything else: the mark of the nonce under the key */
        uint8_t said[HR_KEY_MARK], wanted[HR_KEY_MARK];
        hr_key_mark(key, nonce, wanted);
        if (strlen(line) == 5 + 2 * HR_KEY_MARK && !strncmp(line, "HRPI ", 5) && !hr_key_unhex(line + 5, said, HR_KEY_MARK) && hr_key_same(said, wanted, HR_KEY_MARK)) {
            through = 1;
            say("HRPI ok\n");
        } else {
            say("HRPI no\n");
            ++refused;
            quiet_until = now_ns() + 1000000000LL;
            let_go();
        }
    }
}

/* What came on the network, for up to `wait` milliseconds. */
static void serve(int wait)
{
    struct pollfd p[2] = { { listener, POLLIN, 0 }, { editor, POLLIN, 0 } };
    int one = 1;
    if (editor >= 0 && !through && now_ns() > answer_by)
        let_go();
    if (poll(p, editor >= 0 ? 2 : 1, wait) <= 0)
        return;
    if (p[0].revents & POLLIN) {
        int come = accept(listener, 0, 0);
        if (come >= 0 && (editor >= 0 || now_ns() < quiet_until)) {
            static const char busy[] = "ERR busy\n";
            send(come, busy, sizeof busy - 1, MSG_NOSIGNAL);
            close(come);
        } else if (come >= 0) {
            char greeting[16 + 2 * HR_KEY_NONCE] = "HRPI 0\n";
            editor = come;
            have = 0;
            setsockopt(editor, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
            fcntl(editor, F_SETFL, fcntl(editor, F_GETFL) | O_NONBLOCK);
            through = !keyed;
            if (keyed) {
                char digits[2 * HR_KEY_NONCE + 1];
                if (hr_key_nonce(nonce)) {
                    let_go();
                    return;
                }
                hr_key_hex(nonce, HR_KEY_NONCE, digits);
                snprintf(greeting, sizeof greeting, "HRPI 1 %s\n", digits);
                answer_by = now_ns() + 5000000000LL;
            }
            say(greeting);
        }
    }
    if (editor >= 0 && (p[1].revents & (POLLIN | POLLHUP | POLLERR))) {
        char got[512];
        ssize_t n = recv(editor, got, sizeof got, 0), i;
        if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR))
            let_go();
        for (i = 0; i < n && editor >= 0; ++i)
            if (got[i] == '\n') {
                if (have && line[have - 1] == '\r')
                    --have;
                line[have] = 0;
                if (have < LINE - 1 && have)            /* a line that was too long was cut off and is not given */
                    a_line();
                have = 0;
            } else if (have < LINE - 1)
                line[have++] = got[i];
            else
                have = LINE - 1;
    }
}

int main(int argc, char **argv)
{
    struct sockaddr_in where;
    int port = 5155, mode = 2, one = 1, k, open_to_all = 0, skipping = 0;
    const char *bind_to = 0, *flash = 0, *key_file = 0, *card = 0;
    if (argc < 2)
        return fprintf(stderr, "usage: hr_service IMAGE (--key FILE | --open) [--port N] [--bind ADDRESS] [--mode M] [--flash FILE] [--card DEVICE [--input left|right] [--mute]]\n"), 2;
    for (k = 2; k < argc; ++k)
        if (!strcmp(argv[k], "--open"))
            open_to_all = 1;
        else if (!strcmp(argv[k], "--mute"))
            muted = 1;
        else if (k + 1 >= argc)
            return fprintf(stderr, "%s wants a word behind it, or is no option\n", argv[k]), 2;
        else if (!strcmp(argv[k], "--port"))
            port = atoi(argv[++k]);
        else if (!strcmp(argv[k], "--bind"))
            bind_to = argv[++k];
        else if (!strcmp(argv[k], "--mode"))
            mode = atoi(argv[++k]);
        else if (!strcmp(argv[k], "--flash"))
            flash = argv[++k];
        else if (!strcmp(argv[k], "--key"))
            key_file = argv[++k];
        else if (!strcmp(argv[k], "--card"))
            card = argv[++k];
        else if (!strcmp(argv[k], "--input"))
            input_channel = !strcmp(argv[++k], "right");
        else
            return fprintf(stderr, "%s is no option\n", argv[k]), 2;
    if (!key_file == !open_to_all)
        return fprintf(stderr, "say --key FILE, or --open for a trial on a network that is one's own\n"), 2;
    if (key_file && hr_key_read(key_file, key))
        return fprintf(stderr, "%s is no key: 64 hexadecimal digits\n", key_file), 1;
    keyed = !!key_file;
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
    if (card) {
#ifdef HR_ALSA
        struct sched_param real_time = { .sched_priority = 70 };
        if (open_one(&card_out, card, SND_PCM_STREAM_PLAYBACK) || open_one(&card_in, card, SND_PCM_STREAM_CAPTURE) || card_begin())
            return 1;
        if (mlockall(MCL_CURRENT | MCL_FUTURE))
            fprintf(stderr, "the memory is not held in place (no right to): a block may come late when it is fetched\n");
        if (sched_setscheduler(0, SCHED_FIFO, &real_time))
            fprintf(stderr, "no real-time scheduler (no right to): other programs can hold a block up\n");
        a_block = card_block;
#else
        return fprintf(stderr, "this build has no sound card in it (make ... ALSA=1)\n"), 2;
#endif
    }
    hr_pedal_between(block_between, 0);
    printf("hr_service: the pedal's console on port %d (%s), mode %d; %s%s%s\n", port, keyed ? "with its key" : "open to all", mode,
           card ? "the sound card " : "no sound card: blocks of silence at the pace of real ones", card ? card : "", card && muted ? ", its output silent" : "");
    fflush(stdout);
#ifdef HR_ALSA
    while (card && !stop && !hr_pedal_fault()) {
        card_block(0);
        serve(0);
    }
#endif
    if (!card) {
        long long due = now_ns();
        while (!stop && !hr_pedal_fault()) {
            long long wait = due - now_ns();
            if (wait <= 0) {
                if (wait < -(long long)FAR_BEHIND * BLOCK_NS) {
                    due = now_ns();                     /* a long line was done: the blocks it took are not made up for */
                    ++skipping;
                }
                silent_block(0);
                due += BLOCK_NS;
            } else
                serve((int)(wait / 1000000));
        }
    }
    if (hr_pedal_fault())
        fprintf(stderr, "the pedal's code stopped: %s\n", hr_pedal_fault());
    printf("hr_service: %lu lines, the longest (%s) %.0f microseconds of its own; %lu connections refused for their mark; %lu blocks, the longest %.0f microseconds, "
           "%lu longer than a block lasts; the card began again %lu times; %d times far behind the blocks' pace\n", lines, longest_line[0] ? longest_line : "none",
           longest_line_us, refused, blocks, longest_us, late, again, skipping);
    return hr_pedal_fault() ? 1 : 0;
}
