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
 * said. An editor that looks for a HyperRig on its network finds this one: a datagram "HRPI?" to the same port (UDP) is
 * answered with "HRPI! KEYED PORT VERSION NAME".
 *
 * --flash names the file that is the pedal's flash chip: what the pedal keeps (presets, settings) is kept there from one run
 * to the next. Without it the pedal forgets when the program ends. The pedal is switched on as a pedal is: its kept settings
 * are loaded and it plays the preset it was left with (core/hrpedal.h, hr_pedal_switch_on). --mode M leaves that start out
 * and puts the pedal into mode M at once, as the checks do: 2 plays, 1 passes the input through.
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
#include <pthread.h>
#include <sched.h>
#include <semaphore.h>
#include <signal.h>
#include <stdatomic.h>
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
static unsigned long again_at[8];                       /* after how many blocks the card began again, the first eight times */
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
        if (stop)                                       /* the program is ending: the read was cut short for that */
            return;
        if (again < 8)                                  /* the card ran over or dry: both begin again, and it is counted */
            again_at[again] = blocks;
        ++again;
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
        if (again < 8)
            again_at[again] = blocks;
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

/* The sound comes before a line of the console: a line goes on until shortly before the card has its next block, then a clock
 * says that a block is about to be due, the line gives way where it next enters a function, the block goes by, and the line
 * goes on (core/hrpedal.h). In microseconds: how long before the block a line gives way, the shortest piece of a line (when the
 * card is already waiting, a line still gets on), and a piece when there is no card. */
enum { BEFORE = 250, SHORTEST = 150, WITHOUT_CARD = 1500 };

/* The clock is a thread of its own that sleeps until the piece's end and then says so. (Not a timer's signal: on a real-time
 * kernel a timer's signal is sent by a thread of the kernel that comes behind the sound's thread, and so never in a line.)
 * clock_at: when the piece that goes on ends, 0 when none does; clock_turn counts the pieces, so that a waking for an older
 * one says nothing. */
static atomic_llong clock_at;
static atomic_ulong clock_turn;
static sem_t clock_asked;

static void *clock_body(void *to)
{
    (void)to;
    for (;;) {
        while (sem_wait(&clock_asked))
            ;
        for (;;) {
            unsigned long turn = atomic_load(&clock_turn);
            long long at = atomic_load(&clock_at);
            struct timespec t;
            if (!at)
                break;
            t.tv_sec = (time_t)(at / 1000000000LL);
            t.tv_nsec = (long)(at % 1000000000LL);
            while (clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, 0) == EINTR)
                ;
            if (atomic_load(&clock_turn) == turn) {
                hr_pedal_due();
                break;
            }
        }
    }
    return 0;
}

/* The clock's thread comes before the sound's, which it interrupts for an instant: `first` when the sound has a real-time place. */
static void clock_begin(int first)
{
    pthread_t thread;
    pthread_attr_t how;
    struct sched_param place = { .sched_priority = 75 };
    sem_init(&clock_asked, 0, 0);
    pthread_attr_init(&how);
    if (first) {
        pthread_attr_setinheritsched(&how, PTHREAD_EXPLICIT_SCHED);
        pthread_attr_setschedpolicy(&how, SCHED_FIFO);
        pthread_attr_setschedparam(&how, &place);
    }
    if (pthread_create(&thread, &how, clock_body, 0) && (pthread_attr_init(&how), pthread_create(&thread, &how, clock_body, 0)))
        fprintf(stderr, "no clock for the lines: a long line of the console is done in one piece\n");
}

static char line[LINE];                                 /* the line that is being done */
static double longest_piece_us;                         /* the longest that a line went on before it gave way or was done */
static char longest_piece[16];

static void slice(int on, void *to)
{
    static long long from;
    (void)to;
    if (!on && (double)(now_ns() - from) / 1e3 > longest_piece_us) {
        longest_piece_us = (double)(now_ns() - from) / 1e3;
        snprintf(longest_piece, sizeof longest_piece, "%.*s", (int)strcspn(line, " "), line);
    }
    if (on) {
        long piece = WITHOUT_CARD;
        from = now_ns();
#ifdef HR_ALSA
        if (card_in) {                                  /* the frames the card still has to take in before a block is there */
            snd_pcm_sframes_t there = snd_pcm_avail_update(card_in);
            piece = there < 0 || there >= FRAMES ? 0 : (long)((FRAMES - there) * 1000000LL / RATE) - BEFORE;
        }
#endif
        atomic_store(&clock_at, from + 1000LL * (piece < SHORTEST ? SHORTEST : piece));
        atomic_fetch_add(&clock_turn, 1);
        sem_post(&clock_asked);
    } else {
        atomic_store(&clock_at, 0);
        atomic_fetch_add(&clock_turn, 1);
    }
}

/* A block that goes by while a line of the console waits for the sound task, or gave way to it: its time is not the line's. */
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
static size_t have;
static unsigned long lines, refused;
static double longest_line_us;                          /* the line that took longest, without the blocks that went by in its waits */
static char longest_line[16];

static void say(const char *text)
{
    if (editor >= 0)
        send(editor, text, strlen(text), MSG_NOSIGNAL);
}

/* What the pedal answers and the editor's connection does not take at once waits here: the sound is not kept waiting for a
 * network. An editor that leaves more than WAITS bytes untaken is let go. */
enum { WAITS = 1 << 20 };
static uint8_t waiting[WAITS];
static size_t waiting_from, waiting_count;

static void let_go(void)
{
    if (editor >= 0)
        close(editor);
    editor = -1;
    through = 0;
    have = 0;
    waiting_from = waiting_count = 0;
}

/* As much of what waits as the connection takes now. */
static void pass_on(void)
{
    while (waiting_count && editor >= 0) {
        ssize_t sent = send(editor, waiting + waiting_from, waiting_count, MSG_NOSIGNAL);
        if (sent > 0) {
            waiting_from += (size_t)sent;
            waiting_count -= (size_t)sent;
        } else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
            return;
        else if (!(sent < 0 && errno == EINTR))
            let_go();
    }
    waiting_from = 0;
}

/* What the pedal answers goes to the editor in its order: at once when nothing waits and the connection takes it. */
static void to_editor(const uint8_t *bytes, unsigned count, void *to)
{
    (void)to;
    if (editor < 0)
        return;
    if (!waiting_count)
        while (count) {
            ssize_t sent = send(editor, bytes, count, MSG_NOSIGNAL);
            if (sent > 0) {
                bytes += sent;
                count -= (unsigned)sent;
            } else if (sent < 0 && errno == EINTR)
                continue;
            else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
                break;
            else {
                let_go();
                return;
            }
        }
    if (!count)
        return;
    if (waiting_from) {                                 /* what waits stands at the buffer's start */
        memmove(waiting, waiting + waiting_from, waiting_count);
        waiting_from = 0;
    }
    if (count > WAITS - waiting_count) {
        let_go();
        return;
    }
    memcpy(waiting + waiting_count, bytes, count);
    waiting_count += count;
}

/* The lines in which the card began again, for what the program says at its end. */
static char broke_in[96];

static void a_line(void)
{
    if (through) {
        long long from = now_ns();
        unsigned long began = again;
        double took;
        between_us = 0;
        hr_pedal_line(line, to_editor, 0);
        took = (double)(now_ns() - from) / 1e3 - between_us;
        if (took > longest_line_us) {
            longest_line_us = took;
            snprintf(longest_line, sizeof longest_line, "%.*s", (int)strcspn(line, " "), line);
        }
        if (again != began && strlen(broke_in) + 20 < sizeof broke_in)
            snprintf(broke_in + strlen(broke_in), 20, " %.*s", (int)strcspn(line, " ") > 16 ? 16 : (int)strcspn(line, " "), line);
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

/* An editor that looks for a HyperRig on its network sends "HRPI?" to every machine of it (UDP, the console's port). The answer
 * goes to the one that asked: whether a key is asked for, the console's port, the version of the HyperRig that runs here and
 * the machine's name. No more than ten answers in a second. */
static int finder = -1, console_port;
static char version[40] = "-", machine[64] = "-";

static void found(void)
{
    static long long from;
    static int answered;
    char got[16], answer[160];
    struct sockaddr_in who;
    socklen_t size = sizeof who;
    ssize_t n = recvfrom(finder, got, sizeof got, 0, (struct sockaddr *)&who, &size);
    long long now = now_ns();
    if (now - from > 1000000000LL) {
        from = now;
        answered = 0;
    }
    if (n < 5 || memcmp(got, "HRPI?", 5) || (n > 5 && got[5] != '\n' && got[5] != '\r') || answered >= 10)
        return;
    ++answered;
    snprintf(answer, sizeof answer, "HRPI! %d %d %s %s\n", keyed, console_port, version, machine);
    sendto(finder, answer, strlen(answer), MSG_NOSIGNAL, (struct sockaddr *)&who, size);
}

/* The version of the HyperRig that runs here, as its own console says it ("HRID 1 VERSION BUILD ..."). */
static void hear_version(const uint8_t *bytes, unsigned count, void *to)
{
    char text[80];
    (void)to;
    snprintf(text, sizeof text, "%.*s", (int)(count < sizeof text - 1 ? count : sizeof text - 1), (const char *)bytes);
    if (!strncmp(text, "HRID ", 5))
        sscanf(text, "HRID %*d %39[0-9A-Za-z.+-]", version);
}

/* What came on the network, for up to `wait` milliseconds. */
static void serve(int wait)
{
    struct pollfd p[3] = { { listener, POLLIN, 0 }, { editor, POLLIN, 0 }, { finder, POLLIN, 0 } };   /* one that is not there is passed over */
    int one = 1;
    if (editor >= 0 && !through && now_ns() > answer_by)
        let_go();
    if (waiting_count)
        p[1].events |= POLLOUT;
    if (poll(p, 3, wait) <= 0)
        return;
    if (p[2].revents & POLLIN)
        found();
    if (editor >= 0 && (p[1].revents & POLLOUT))
        pass_on();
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
    int port = 5155, mode = -1, one = 1, k, open_to_all = 0, skipping = 0, real_time_place = 0;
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
    if (mode < 0 ? hr_pedal_switch_on(argv[1]) : hr_pedal_start(argv[1], mode))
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
    console_port = port;
    hr_pedal_line("HRID", hear_version, 0);
    if (gethostname(machine, sizeof machine - 1) || !machine[0] || strspn(machine, "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-") != strlen(machine))
        strcpy(machine, "-");
    finder = socket(AF_INET, SOCK_DGRAM, 0);            /* without it the service is there all the same, and is found by its name */
    if (finder >= 0 && bind(finder, (struct sockaddr *)&where, sizeof where)) {
        close(finder);
        finder = -1;
    }
    if (finder >= 0)
        fcntl(finder, F_SETFL, fcntl(finder, F_GETFL) | O_NONBLOCK);
    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);
    signal(SIGPIPE, SIG_IGN);
    if (card) {
#ifdef HR_ALSA
        struct sched_param real_time = { .sched_priority = 70 };
        if (open_one(&card_out, card, SND_PCM_STREAM_PLAYBACK) || open_one(&card_in, card, SND_PCM_STREAM_CAPTURE))
            return 1;
        if (mlockall(MCL_CURRENT | MCL_FUTURE))
            fprintf(stderr, "the memory is not held in place (no right to): a block may come late when it is fetched\n");
        if (sched_setscheduler(0, SCHED_FIFO, &real_time))
            fprintf(stderr, "no real-time scheduler (no right to): other programs can hold a block up\n");
        else
            real_time_place = 1;
        a_block = card_block;
#else
        return fprintf(stderr, "this build has no sound card in it (make ... ALSA=1)\n"), 2;
#endif
    }
    hr_pedal_between(block_between, 0);
    clock_begin(real_time_place);
    hr_pedal_slice(slice, 0);
    printf("hr_service: the pedal's console on port %d (%s), %s%.0d; %s%s%s\n", port, keyed ? "with its key" : "open to all",
           mode < 0 ? "switched on as a pedal is" : "mode ", mode < 0 ? 0 : mode,
           card ? "the sound card " : "no sound card: blocks of silence at the pace of real ones", card ? card : "", card && muted ? ", its output silent" : "");
    fflush(stdout);
#ifdef HR_ALSA
    if (card && card_begin())                           /* the card starts when everything else is ready: its first blocks are not kept waiting */
        return 1;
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
    for (k = 0; k < 8 && (unsigned long)k < again; ++k)
        printf("hr_service: the card began again after %lu blocks\n", again_at[k]);
    printf("hr_service: the longest that a line went on before it gave way to the sound: %.0f microseconds (%s)\n", longest_piece_us, longest_piece[0] ? longest_piece : "none");
    {
        unsigned long ways[HR_PEDAL_WAYS];
        hr_pedal_ways(ways);
        printf("hr_service: lines gave way to the sound %lu times; where they looked and did not: the processor's lock %lu, its interrupts off %lu, the sound paused %lu, "
               "the second processor held %lu, the flash's lock %lu\n", ways[0], ways[1], ways[2], ways[3], ways[4], ways[5]);
    }
    printf("hr_service: %lu lines, the longest (%s) %.0f microseconds of its own; %lu connections refused for their mark; %lu blocks, the longest %.0f microseconds, "
           "%lu longer than a block lasts; the card began again %lu times (in the lines:%s); %d times far behind the blocks' pace\n", lines,
           longest_line[0] ? longest_line : "none", longest_line_us, refused, blocks, longest_us, late, again, broke_in[0] ? broke_in : " none", skipping);
    return hr_pedal_fault() ? 1 : 0;
}
