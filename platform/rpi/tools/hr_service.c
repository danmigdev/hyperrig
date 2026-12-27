/* HyperRig on a Raspberry Pi as a program: the pedal's sound through a sound card, and the pedal's console on the network for
 * an editor (core/hrpedal.c, core/hrkey.c).
 *
 *     hr_service IMAGE (--key FILE | --open) [--port N] [--web-port N] [--bind ADDRESS] [--mode M] [--flash FILE]
 *                [--settings FILE] [--card DEVICE] [--input left|right|stereo] [--mute] [--midi DEVICE]
 *
 * IMAGE is base-image.bin of the folder that tools/lift_base_pedal.py wrote.
 *
 * The console. The program listens on a TCP port (5155 unless told another; on every address of the machine unless --bind
 * names one). A connection is greeted with "HRPI 1 NONCE" and has five seconds to answer with the mark that only the key of
 * FILE makes of that nonce (core/hrkey.h): "HRPI MARK" asks for the pedal's console, and after "HRPI ok" what it sends is
 * taken line by line, each line is given to the pedal's own console, and what the pedal answers goes back as the pedal sends
 * it. One editor has the console at a time; a second one is told "ERR busy" and closed. A wrong mark is told "HRPI no", and
 * nothing is listened to for a second. --open leaves the key out, for a trial on a network that is one's own: the greeting
 * is then "HRPI 0". One of the two must be said. An editor that looks for a HyperRig on its network finds this one: a
 * datagram "HRPI?" to the same port (UDP) is answered with "HRPI! KEYED PORT VERSION NAME".
 *
 * The service's own lines. A line that begins with "HRPI " is not the pedal's: the service answers it, with one line.
 *     HRPI sound [card=DEVICE] [input=left|right|stereo]
 *                      one input, or both into a single chain's first split (left to A, right to B). With no options it only
 *                      answers. "HRPI sound on card=DEVICE input=SIDE playing=0|1 [why=TEXT]" ("mute" for "on" in a run with
 *                      --mute). The sound is never turned off: "on", "off" and "mute" are refused.
 *     HRPI cards       the sound cards with an input and an output: "HRPI cards DEVICE|NAME;DEVICE|NAME"
 *     HRPI setup [guitar|voice|both|shared|out=mix|out=split]   active instruments, independent of editor focus
 *     HRPI inputtrim [DB]   this line's input gain (-30..12 dB), before any filters or blocks: "HRPI inputtrim DB"
 *     HRPI inputpeak        "HRPI inputpeak RAW TRIMMED", the two peak magnitudes (0..8388608) since the previous read
 *     HRPI level LINE DB MUTE     a line's output trim (-30..0 dB) and mute (0 or 1), after the chain
 *     HRPI midi [DEVICE|off]   the MIDI device that the pedal hears, and sends its own MIDI to when the device has an output:
 *                      "HRPI midi DEVICE|off open=0|1 bytes=N out=0|1 sent=N [why=TEXT]", bytes that came in and went out
 *     HRPI midis       the devices with a MIDI input, as the cards are listed
 *     HRPI about       "HRPI about version=V blocks=N late=N again=N longest=MICROSECONDS lines=N [splitinput=1] setup=1 actions=1 inputtrim=1"
 *     HRPI lines [1|2] [out=mix|split]   one line or two, and how two come out: "HRPI lines N out=mix|split line=K [why=TEXT]",
 *                      K the line whose console asks (1 or 2)
 *     HRPI links, HRPI link PRESET SCENE|-1 VOICE|-1, HRPI voices   the preset of line 2 that a preset or scene of line 1 calls
 *                      up, and line 2's presets (the original editor's commands)
 *     HRPI slots, target, actions, action, recent, keep, clear, protect    links in either direction (hr_actions.h)
 *     HRPI copies [N]  the copies of the pedal's application that are the line's chain, one behind the other, 1 to "most" (below,
 *                      "the copies of a line"): "HRPI copies N most=M ticks=T amp=A [why=TEXT]", T the time the copies share for
 *                      their effects in the application's ticks, A what an AMP that plays takes of it
 *     HRPI cbegin SLOT BYTES NAME, HRPI cb AT HEX, HRPI cend CRC   a capture put into the line's library without its amp (below,
 *                      "a capture put into a line's library")
 *     HRPI look K, HRPI names, HRPI name K NAME|-   a line's chain at a glance, and the lines' names (below, "a line's chain at
 *                      a glance")
 *     HRPI pair      a minute for letting another device in: "HRPI pair CODE SECONDS ADDRESSES", six digits and the Pi's
 *                      own addresses (a comma between two, "-" for none). A device that answers
 *                      the greeting with "HRPC CODE" in that minute is told "HRPC KEY", the key in 64 digits, and the minute
 *                      ends; three wrong codes end it too. The key then goes over the network once, as the pedal gives its
 *                      own in its minute: anyone who listens on the network then has it. Only one who is in opens the minute.
 * A connection that answers the greeting with "HRPS MARK" ("HRPS" where there is no key) does not ask for the console: it is
 * told "HRPS ok", sends such lines only, and is taken while an editor has the console.
 *
 * An editor in a web view (the Android app) has no plain connections: it reaches the same on the next port (--web-port, 0
 * for none) with a WebSocket at the path /hyperrig (core/hrws.h). Everything is then as above, in frames: the greeting, the
 * mark, the lines, the answers. Only the app's own pages are taken there (their origins: the app's, and pages of this
 * computer's for a trial); a page of any other site that tries is refused before the greeting.
 *
 * --flash names the file that is the pedal's flash chip: what the pedal keeps (presets, settings) is kept there from one run
 * to the next. Without it the pedal forgets when the program ends. The pedal is switched on as a pedal is: its kept settings
 * are loaded and it plays the preset it was left with (core/hrpedal.h, hr_pedal_switch_on). --mode M leaves that start out
 * and puts the pedal into mode M at once, as the checks do: 2 plays, 1 passes the input through.
 *
 * The sound. With a build that has the ALSA library (make ... ALSA=1) the card's input goes through the pedal's sound path
 * and comes out of the card's two outputs, block for block of 128 frames at 48 kHz, always: the service has no way to turn
 * its sound off. With which card and from which of its inputs is what "HRPI sound" says and --settings FILE keeps from one
 * run to the next (card=, input=, midi=; as installed: hw:pisound, left, off; a sound= of an older install is not read).
 * --card and --input say it for one run instead; --mute sends silence out instead of the sound, for a trial started by hand
 * that must not be heard (the installed service never has it). Without a card the pedal's sound task is given blocks of
 * silence at the pace of real ones, and the card is tried again every two seconds: one that is not there yet, or that failed
 * and was let go, comes back by itself. MIDI that comes in at
 * --midi's device is given to the pedal as its console takes it ("MIDI >" and the bytes); what the pedal sends goes out at
 * the same device's output, when it has one.
 *
 * Every 10 ms, between two lines, the pedal's control has its turn (core/hrpedal.h, hr_pedal_turn): what the pedal does
 * every 10 ms of its own that needs none of its hardware, MIDI out among it. What the pedal says in it goes to the editor.
 *
 * Two lines. The service runs one pedal, or two (lines=2 in the settings, "HRPI lines 2"): a guitar and a microphone, say,
 * each with a chain, presets and a console of its own (core/hrpedal.h, hr_pedal_use). Line 1 takes the input that the
 * settings name, line 2 the other one. Their outputs are added into the card's two (out=mix), or line 1's left side goes to
 * the left output and line 2's to the right (out=split). Line 2's console is on the two ports behind line 1's (5157, and
 * 5158 for a web view), an editor finds it as a HyperRig of its own on that port, and the same key lets it in; its flash
 * is a file beside line 1's ("-2" before ".bin"). Its pedal is switched on the first time it is asked for, and stays in
 * memory when the service goes back to one line. MIDI that comes in goes to both: each pedal's own MIDI settings (its
 * channel) say what it does with it; what both send goes out.
 *
 * Two effects of the pedal's application (pitchpro, spectral) work with a transform of the pedal's chip, which no other
 * machine has: core/hrfft.c does it in its place (close to the chip's, not the same to the bit). A program built from a pedal
 * folder that is older than that tells a line that asks for one so ("ERR ..."), and does not give it to the pedal.
 *
 * Lines are done between two blocks, and a line gives way to the sound (below). Stops at SIGINT or SIGTERM, and says what
 * it did. */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <ifaddrs.h>
#include <math.h>
#include <net/if.h>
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
#include "hrnam.h"
#include "hrpedal.h"
#include "hrws.h"
#include "../../../firmware/ultrarig/mini/product/input.h"

enum { LINE = 1024, BLOCK_NS = 2666667, FAR_BEHIND = 64, RATE = 48000, FRAMES = HR_PEDAL_FRAMES, NAME = 48, TURN_NS = 10000000 };
_Static_assert((int)FRAMES == (int)HR_INPUT_FRAMES, "Input ramp must span one audio block");

/* The lines. Lane k is line k + 1. A line's chain is one or more copies of the pedal's application one behind the other (core/
 * hrpedal.h, copies in series): copy 0 is the line's own pedal (k), the others are pedals of their own, made when they are
 * first needed and kept in memory. Copy 0's console is the line's; another copy's lines are asked with "@N " in front, and
 * every copy's with "@* "; what a copy other than 0 says comes back with "@N " in front of each of its lines. */
enum { LANES = 2, COPIES_MOST = (HR_PEDAL_PEDALS - LANES) / LANES + 1 };
struct visitor;
struct lane;
struct copy_voice {                                     /* what a copy says, on its way to the line's editor */
    struct lane *lane;
    int copy, fresh;                                    /* fresh: the next byte begins a line */
};
struct lane {
    int started;                                        /* its pedal was switched on: it stays in memory when the lane is not run */
    int listener, web_listener, port, web_port;         /* its console's ports */
    struct visitor *editor;                             /* the one that has its console */
    uint8_t *waiting;                                   /* what its pedal answered and its editor's connection did not take yet */
    size_t waiting_from, waiting_count;
    int copies, made;                                   /* the copies that run, and the copies that were made */
    int pedal[COPIES_MOST];                             /* the pedal of each copy */
    struct copy_voice voice[COPIES_MOST];
};
static struct lane lanes[LANES];
static int next_pedal = LANES;                          /* the pedal the next copy that is made takes */
static int copies_apply(int k, int wanted);
static char copies_says[200];                           /* why a copy that was asked for is not there */
/* MIDI's settings and map as the editor wrote them, for a line whose chain is copies (below, "MIDI of a line whose chain is
 * copies"): known when they were read or written; the preset they were last given to the copies for; where each copy's places
 * begin in the whole chain, and how many it has. */
enum { MIDI_BYTES = 30, MAP_ENTRIES = 24, MAP_BYTES = 8, MIDI_OFF = 255, MIDI_KNOBS = 4, M_BLOCKS = 9, M_KNOB = 10,
       A_SWITCH_BLOCK = 8, A_HELD_BLOCK = 20, A_KNOB_OF = 21, A_AMP = 10, M_AMP = 7, BY_PLACE = 255, TYPES_MOST = 128, CHAIN_MOST = 32,
       AMP_BLOCK = 98 };                                  /* the number the editor gives an AMP block that stands as a block (product-copies.js) */
static struct line_midi {
    int known, preset, place[COPIES_MOST], count[COPIES_MOST];
    uint8_t set[MIDI_BYTES], map[MAP_ENTRIES][MAP_BYTES];
    long long due;
} lmidi[LANES];
static void midi_remap(int k);
static int hex_bytes(const char *text, uint8_t *to, size_t count);
#ifdef HR_ALSA
static unsigned midi_kept(const uint8_t *bytes, unsigned count, uint8_t *out);
#endif
static int lanes_on = 1, split;                         /* the lanes that run; their outputs added (0), or one to each side (1) */
/* Keep each instrument on its own pedal and flash. The two editor connections can stay open when just one
 * instrument plays. The editor's visible row is deliberately not a setting of the service. */
static int solo;                                        /* 0 = all available, 1 = guitar, 2 = voice */
static int active(int k) { return k < lanes_on && (!solo || solo == k + 1); }
static int both_active(void) { return active(0) && active(1); }
/* The input follows the instrument when the jacks are swapped. It is independent of every preset and capture. */
static struct input_stage {
    int db, gain, previous;                             /* Q16 gains, zero previous only at startup */
    int raw_peak, trimmed_peak;
} inputs[LANES] = { { .gain = 65536 }, { .gain = 65536 } };
static void set_input_trim(int k, int db)
{
    inputs[k].db = db;
    inputs[k].gain = hr_input_gain(db);
}
static int trim_db[LANES], muted[LANES], level[LANES] = { 65536, 65536 };
static void set_level(int k, int db, int mute)
{
    trim_db[k] = db;
    muted[k] = mute;
    level[k] = mute ? 0 : (int)lround(65536.0 * pow(10.0, db / 20.0));
}
static char lanes_says[200];                            /* why line 2 is not there when it was asked for */
enum { LINE_NAME = 17 };
static char line_names[LANES][LINE_NAME];               /* the names the lines were given ("HRPI name"; name1=, name2=), "" none */

/* A line's name: 1 to 16 letters, digits, spaces, '.', '_' and '-', not beginning or ending with a space. */
static int line_name_ok(const char *name)
{
    size_t n = strlen(name), i;
    if (n < 1 || n >= LINE_NAME || name[0] == ' ' || name[n - 1] == ' ')
        return 0;
    for (i = 0; i < n; ++i)
        if (!((name[i] >= 'a' && name[i] <= 'z') || (name[i] >= 'A' && name[i] <= 'Z') || (name[i] >= '0' && name[i] <= '9') || strchr(" ._-", name[i])))
            return 0;
    return 1;
}

/* Two samples of 24 bits added, kept in 24 bits. */
static int32_t added(int32_t a, int32_t b)
{
    int32_t s = a + b;
    return s > 8388607 ? 8388607 : s < -8388608 ? -8388608 : s;
}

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

/* A device as ALSA names a card: hw: or plughw:, and the card's own name or number. */
static int device_named(const char *text)
{
    size_t head = !strncmp(text, "hw:", 3) ? 3 : !strncmp(text, "plughw:", 7) ? 7 : 0, rest = strlen(text + head);
    return head && rest >= 1 && rest <= 32 && strspn(text + head, "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_,-") == rest;
}

/* --- the sound --- */
enum { SOUND_ON, SOUND_MUTE };                         /* the sound is always on; muted only in a run started with --mute */
static const char *const SOUND_WORD[] = { "on", "mute" };
enum { INPUT_LEFT, INPUT_RIGHT, INPUT_STEREO };
static const char *const INPUT_WORD[] = { "left", "right", "stereo" };
static int sound = SOUND_ON, input_mode = INPUT_LEFT;

static int input_of(const char *text)
{
    for (int i = INPUT_LEFT; i <= INPUT_STEREO; ++i)
        if (!strcmp(text, INPUT_WORD[i]) && (i != INPUT_STEREO || hr_pedal_has_split_input()))
            return i;
    return -1;
}
static char card_name[NAME] = "hw:pisound";
static char sound_says[200];                            /* why the card that is asked for is not in use */
static const long long CARD_AGAIN_NS = 2000000000LL;     /* while no card plays, it is tried again this often */
static unsigned long blocks, late, again;               /* blocks made; blocks that took longer than a block lasts; the card begun again */
static unsigned long again_at[8];                       /* after how many blocks the card began again, the first eight times */
static double longest_us;

/* Keep the converter's signed 24-bit range at the pedal's input. Meter both sides before any stereo summing. */
static int32_t input_sample(struct input_stage *s, int32_t raw, int gain)
{
    int32_t sample = gain == HR_INPUT_UNITY ? raw : hr_input_sample(raw, gain);
    if (abs(raw) > s->raw_peak)
        s->raw_peak = abs(raw);
    if (abs(sample) > s->trimmed_peak)
        s->trimmed_peak = abs(sample);
    return sample;
}

/* Apply the saved gain from the first frame, then ramp changes over a block, once for the whole line. */
static void input_block(int k, const int32_t *first, const int32_t *second, int32_t *a, int32_t *b)
{
    struct input_stage *s = &inputs[k];
    const int from = s->previous ? s->previous : s->gain;
    for (int i = 0; i < FRAMES; ++i) {
        const int gain = hr_input_ramp(from, s->gain, i);
        a[i] = input_sample(s, first[i], gain);
        if (second)
            b[i] = input_sample(s, second[i], gain);
    }
    s->previous = s->gain;
}

/* A line's block: its copies in series, each fed by the one before; a copy that plays nested (a branch of a split in another
 * copy, core/hrpedal.c) is left out. The global EQ is the last copy's of the series, which a preset can change. */
static void lane_block(int k, const int32_t *in, const int32_t *second, int32_t *left, int32_t *right)
{
    const struct lane *l = &lanes[k];
    int32_t a[FRAMES], b[FRAMES];
    int32_t held_left[FRAMES], held_right[FRAMES], card[FRAMES];
    int c, i, held = -1, last = l->copies - 1;
    input_block(k, in, second, a, b);
    while (last > 0 && hr_pedal_nested(l->pedal[last]))
        --last;
    for (c = 0; c < l->copies; ++c) {
        if (c && hr_pedal_nested(l->pedal[c]))
            continue;
        hr_pedal_use(l->pedal[c]);
        hr_pedal_inner(c != last);
        if (!c || second) {                            /* deleting blocks can leave empty copies in front of the split */
            if (hr_pedal_input_block(a, second ? b : NULL, left, right))
                second = NULL;
        } else {
            if (held)
                for (i = 0; i < FRAMES; ++i) {
                    held_left[i] = left[i] * 8;         /* 24 bits up to the application's scale */
                    held_right[i] = right[i] * 8;
                }
            memcpy(card, left, sizeof card);           /* what its own input sees (its meters): the copy before's output */
            hr_pedal_feed(HR_PEDAL_FED_LINE, held_left, held_right);
            hr_pedal_block(card, left, right);
        }
        held = hr_pedal_held(held_left, held_right);
    }
}

/* Ramp the trim over one audio block. Keep unity samples bit-for-bit unchanged. */
static void output_level(int k, int32_t *left, int32_t *right)
{
    static int gain[LANES] = { -1, -1 };
    /* Honour a saved mute even on the first frame after boot. */
    const int to = level[k], from = gain[k] < 0 ? to : gain[k];
    if (from != 65536 || to != 65536)
        for (int i = 0; i < FRAMES; ++i) {
            const int g = from + (to - from) * (i + 1) / FRAMES;
            left[i] = (int32_t)(((int64_t)left[i] * g) >> 16);
            right[i] = (int32_t)(((int64_t)right[i] * g) >> 16);
        }
    gain[k] = to;
}

static void one_block(const int32_t *in_left, const int32_t *in_right, int32_t *left, int32_t *right)
{
    const int32_t *first = input_mode == INPUT_RIGHT ? in_right : in_left;
    const int32_t *second = input_mode == INPUT_RIGHT ? in_left : in_right;
    long long from = now_ns();
    double took;
    int was = hr_pedal_use(0), i;
    if (active(0)) {
        lane_block(0, first, input_mode == INPUT_STEREO ? second : NULL, left, right);
        output_level(0, left, right);
    } else {
        memset(left, 0, FRAMES * sizeof *left);
        memset(right, 0, FRAMES * sizeof *right);
    }
    if (active(1)) {
        int32_t left2[FRAMES], right2[FRAMES];
        lane_block(1, second, NULL, left2, right2);
        output_level(1, left2, right2);
        for (i = 0; i < FRAMES; ++i)
            if (split)
                right[i] = left2[i];
            else {
                left[i] = added(left[i], left2[i]);
                right[i] = added(right[i], right2[i]);
            }
    } else if (split && input_mode != INPUT_STEREO)
        memset(right, 0, FRAMES * sizeof *right);
    hr_pedal_use(was);
    took = (double)(now_ns() - from) / 1e3;
    if (took > longest_us)
        longest_us = took;
    late += took > BLOCK_NS / 1e3;
    ++blocks;
}

#ifdef HR_ALSA
static snd_pcm_t *card_in, *card_out;

/* ALSA's library says nothing of its own: the service says why a card or a MIDI device is not in use (sound_says, midi_says),
 * and a card that is not there is tried again every two seconds, which would put a line of the library's into the log each time. */
static void alsa_quiet(const char *file, int line, const char *function, int err, const char *fmt, ...)
{
    (void)file, (void)line, (void)function, (void)err, (void)fmt;
}

static int open_one(snd_pcm_t **pcm, const char *device, snd_pcm_stream_t way)
{
    snd_pcm_hw_params_t *hw;
    snd_pcm_sw_params_t *sw;
    snd_pcm_uframes_t period = FRAMES, buffer = 2 * FRAMES;
    unsigned rate = RATE;
    int said = snd_pcm_open(pcm, device, way, 0);
    if (said < 0) {
        *pcm = 0;
        return snprintf(sound_says, sizeof sound_says, "%s: %s", device, snd_strerror(said)), -1;
    }
    snd_pcm_hw_params_alloca(&hw);
    snd_pcm_hw_params_any(*pcm, hw);
    if ((said = snd_pcm_hw_params_set_access(*pcm, hw, SND_PCM_ACCESS_RW_INTERLEAVED)) < 0 ||
        (said = snd_pcm_hw_params_set_format(*pcm, hw, SND_PCM_FORMAT_S32_LE)) < 0 ||
        (said = snd_pcm_hw_params_set_channels(*pcm, hw, 2)) < 0 ||
        (said = snd_pcm_hw_params_set_rate_near(*pcm, hw, &rate, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_period_size_near(*pcm, hw, &period, 0)) < 0 ||
        (said = snd_pcm_hw_params_set_buffer_size_near(*pcm, hw, &buffer)) < 0 ||
        (said = snd_pcm_hw_params(*pcm, hw)) < 0)
        return snprintf(sound_says, sizeof sound_says, "%s does not take 32-bit, two channels, %d Hz, blocks of %d: %s", device, RATE, FRAMES, snd_strerror(said)), -1;
    if (rate != RATE || period != FRAMES)
        return snprintf(sound_says, sizeof sound_says, "%s gives %u Hz and blocks of %lu, not %d and %d", device, rate, (unsigned long)period, RATE, FRAMES), -1;
    snd_pcm_sw_params_alloca(&sw);
    snd_pcm_sw_params_current(*pcm, sw);
    snd_pcm_sw_params_set_avail_min(*pcm, sw, FRAMES);
    snd_pcm_sw_params_set_start_threshold(*pcm, sw, way == SND_PCM_STREAM_PLAYBACK ? buffer : 1);
    if ((said = snd_pcm_sw_params(*pcm, sw)) < 0)
        return snprintf(sound_says, sizeof sound_says, "%s: %s", device, snd_strerror(said)), -1;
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
        return snprintf(sound_says, sizeof sound_says, "the card does not start: %s", snd_strerror(said)), -1;
    if (snd_pcm_writei(card_out, silence, 2 * FRAMES) != (snd_pcm_sframes_t)(2 * FRAMES))
        return snprintf(sound_says, sizeof sound_says, "the card's output does not take its first blocks"), -1;
    if ((said = snd_pcm_start(card_in)) < 0)
        return snprintf(sound_says, sizeof sound_says, "the card's input does not start: %s", snd_strerror(said)), -1;
    return 0;
}

static void card_end(void)
{
    if (card_in)
        snd_pcm_close(card_in);
    if (card_out)
        snd_pcm_close(card_out);
    card_in = card_out = 0;
}

/* The card ran over or dry: both directions begin again, and it is counted. A card that does not begin again is let go, and
 * tried again with the others (CARD_AGAIN_NS). */
static void card_again(void)
{
    if (again < 8)
        again_at[again] = blocks;
    ++again;
    if (card_begin()) {
        card_end();
        fprintf(stderr, "hr_service: the sound card is let go: %s\n", sound_says);
    }
}

/* A block of the card: its input through the pedal, to its outputs. The card's words have 32 bits, the pedal's samples 24. */
static void card_block(void)
{
    int32_t frames[2 * FRAMES], in[FRAMES], other[FRAMES], left[FRAMES], right[FRAMES];
    int i;
    if (snd_pcm_readi(card_in, frames, FRAMES) != (snd_pcm_sframes_t)FRAMES) {
        if (!stop)                                      /* when the program is ending, the read was cut short for that */
            card_again();
        return;
    }
    for (i = 0; i < FRAMES; ++i) {
        in[i] = frames[2 * i] >> 8;
        other[i] = frames[2 * i + 1] >> 8;
    }
    one_block(in, other, left, right);
    for (i = 0; i < FRAMES; ++i) {
        frames[2 * i] = sound == SOUND_MUTE ? 0 : (int32_t)((uint32_t)left[i] << 8);
        frames[2 * i + 1] = sound == SOUND_MUTE ? 0 : (int32_t)((uint32_t)right[i] << 8);
    }
    if (snd_pcm_writei(card_out, frames, FRAMES) != (snd_pcm_sframes_t)FRAMES)
        card_again();
}
#endif

static int playing(void)
{
#ifdef HR_ALSA
    return card_in != 0;
#else
    return 0;
#endif
}

/* The card as the settings have it now: the one that was in use is closed, and the one that is asked for is opened and started.
 * When it cannot be, sound_says says why, and the service goes on without a card until it is tried again (CARD_AGAIN_NS). */
static void sound_apply(void)
{
    sound_says[0] = 0;
#ifdef HR_ALSA
    card_end();
    if (open_one(&card_out, card_name, SND_PCM_STREAM_PLAYBACK) || open_one(&card_in, card_name, SND_PCM_STREAM_CAPTURE) || card_begin())
        card_end();
#else
    snprintf(sound_says, sizeof sound_says, "this build has no sound card in it (make ... ALSA=1)");
#endif
}

/* A block now: the card's when one is in use, else one of silence. */
static void a_block(void)
{
#ifdef HR_ALSA
    if (card_in) {
        card_block();
        return;
    }
#endif
    {
        static const int32_t silence[FRAMES];
        int32_t left[FRAMES], right[FRAMES];
        one_block(silence, silence, left, right);
    }
}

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

static const char *doing = "";                          /* the line that is being done */
static double longest_piece_us;                         /* the longest that a line went on before it gave way or was done */
static char longest_piece[16];
static double between_us;                               /* the time of the blocks that went by inside the line that is being done */

static void slice(int on, void *to)
{
    static long long from;
    (void)to;
    if (!on && (double)(now_ns() - from) / 1e3 > longest_piece_us) {
        longest_piece_us = (double)(now_ns() - from) / 1e3;
        snprintf(longest_piece, sizeof longest_piece, "%.*s", (int)strcspn(doing, " "), doing);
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
    (void)to;
    a_block();
    between_us += (double)(now_ns() - from) / 1e3;
}

/* --- MIDI in --- */
static char midi_name[NAME] = "off";
static char midi_says[160];
static unsigned long midi_bytes;
static unsigned long midi_sent;
#ifdef HR_ALSA
static snd_rawmidi_t *midi_in, *midi_out;

/* What the pedal sends, out at the device's output. A device that takes no more for now loses it: the pedal tells the
 * state again when it changes. One that fails is let go. */
static void midi_write(const uint8_t *bytes, unsigned count, void *to)
{
    ssize_t n;
    uint8_t kept[512];
    (void)to;
    if (!midi_out || count > sizeof kept)
        return;
    count = midi_kept(bytes, count, kept);              /* a copy behind the first: its blocks' states alone */
    if (!count)
        return;
    n = snd_rawmidi_write(midi_out, kept, count);
    if (n > 0)
        midi_sent += (unsigned long)n;
    else if (n < 0 && n != -EAGAIN && n != -EINTR) {
        snprintf(midi_says, sizeof midi_says, "%s: %s", midi_name, snd_strerror((int)n));
        snd_rawmidi_close(midi_out);
        midi_out = 0;
        hr_pedal_midi_out(0, 0);
    }
}

/* The device's input and, when it has one, its output. 0, or ALSA's word why the input is not there. */
static int midi_device(const char *name, snd_rawmidi_t **in, snd_rawmidi_t **out)
{
    int said = snd_rawmidi_open(in, out, name, SND_RAWMIDI_NONBLOCK);
    if (said < 0) {
        *out = 0;
        said = snd_rawmidi_open(in, 0, name, SND_RAWMIDI_NONBLOCK);
    }
    if (said < 0)
        *in = 0;
    return said < 0 ? said : 0;
}

static void midi_close(void)
{
    hr_pedal_midi_out(0, 0);
    if (midi_in)
        snd_rawmidi_close(midi_in);
    if (midi_out)
        snd_rawmidi_close(midi_out);
    midi_in = midi_out = 0;
}

/* What was opened, in use: the pedal's MIDI out goes to its output. */
static void midi_take(snd_rawmidi_t *in, snd_rawmidi_t *out)
{
    midi_in = in;
    midi_out = out;
    hr_pedal_midi_out(midi_out ? midi_write : 0, 0);
}
#endif

static int midi_open(void)
{
#ifdef HR_ALSA
    return midi_in != 0;
#else
    return 0;
#endif
}

static int midi_out_open(void)
{
#ifdef HR_ALSA
    return midi_out != 0;
#else
    return 0;
#endif
}

static void midi_apply(void)
{
    midi_says[0] = 0;
#ifdef HR_ALSA
    midi_close();
    if (strcmp(midi_name, "off")) {
        snd_rawmidi_t *in, *out;
        int said = midi_device(midi_name, &in, &out);
        if (said < 0)
            snprintf(midi_says, sizeof midi_says, "%s: %s", midi_name, snd_strerror(said));
        else
            midi_take(in, out);
    }
#else
    if (strcmp(midi_name, "off"))
        snprintf(midi_says, sizeof midi_says, "this build has no MIDI in it (make ... ALSA=1)");
#endif
}

/* What came in at the MIDI input since the last look goes to the pedal as its console takes it: "MIDI >" and the bytes, which
 * the pedal does as if they had come over its own port. Of the bytes that are no message's (the clock's are kept) none is
 * passed. Between two lines of an editor, never inside one. */
static void midi_turn(void)
{
#ifdef HR_ALSA
    uint8_t got[32];
    char text[8 + 2 * sizeof got + 1] = "MIDI >";
    ssize_t n, i;
    size_t at = 6;
    if (!midi_in)
        return;
    n = snd_rawmidi_read(midi_in, got, sizeof got);
    if (n < 0 && n != -EAGAIN && n != -EINTR) {
        snprintf(midi_says, sizeof midi_says, "%s: %s", midi_name, snd_strerror((int)n));
        midi_close();
    }
    for (i = 0; i < n; ++i)
        if (got[i] < 0xf9)
            at += (size_t)sprintf(text + at, "%02x", got[i]);
    if (at == 6)
        return;
    midi_bytes += (at - 6) / 2;
    doing = text;
    for (i = 0; i < lanes_on; ++i) {                    /* each line's copies: its own MIDI channel says what it does with it */
        int c;
        if (!active(i))
            continue;
        for (c = 0; c < lanes[i].copies; ++c) {
            int was = hr_pedal_use(lanes[i].pedal[c]);
            hr_pedal_line(text, 0, 0);
            hr_pedal_use(was);
        }
    }
    doing = "";
#endif
}

static void midi_answer(char *to, size_t room)
{
    snprintf(to, room, "HRPI midi %s open=%d bytes=%lu out=%d sent=%lu%s%s\n", midi_name, midi_open(), midi_bytes, midi_out_open(), midi_sent,
             midi_says[0] ? " why=" : "", midi_says);
}

/* --- links between presets and scenes (hr_actions.h) ---
 * The first editor's guitar-to-voice links are kept in the original settings format, links=PRESET.SCENE>PRESET,...
 *     HRPI links                          "HRPI links P.S>V,..." or "HRPI links -"
 *     HRPI link PRESET SCENE|-1 VOICE|-1  sets one (VOICE -1 takes it away), and answers as "HRPI links"
 *     HRPI voices                         line 2's presets: "HRPI voices N:NAME;..." or "HRPI voices -" */
enum { PRESETS = 30, SCENES = 8, LINKS_MOST = 64, ACTION_ROOM = 400 };
static signed char links[PRESETS][SCENES + 1];         /* [preset][scene + 1]: line 2's preset, or -1 */
static int protected_edits[LANES];
static void action_read(char *value);
static void action_settings(char *to, size_t room);
static void action_forget(int k, int preset, int scene);

struct heard {
    char text[16384];
    size_t n;
};

static void heard_into(const uint8_t *bytes, unsigned count, void *to)
{
    struct heard *h = to;
    size_t room = sizeof h->text - 1 - h->n;
    if (count > room)
        count = (unsigned)room;
    memcpy(h->text + h->n, bytes, count);
    h->n += count;
    h->text[h->n] = 0;
}

/* A line of one lane's pedal, its answer into H. */
static void lane_ask(int lane, const char *line, struct heard *h)
{
    int was = hr_pedal_use(lane);
    h->n = 0;
    h->text[0] = 0;
    hr_pedal_line(line, heard_into, h);
    hr_pedal_use(was);
}

static void links_clear(void)
{
    memset(links, -1, sizeof links);
}

static int links_count(void)
{
    int p, s, n = 0;
    for (p = 0; p < PRESETS; ++p)
        for (s = 0; s <= SCENES; ++s)
            n += links[p][s] >= 0;
    return n;
}

/* "P.S>V,..." or "-" */
static void links_text(char *to, size_t room)
{
    int p, s;
    size_t at = 0;
    to[0] = 0;
    for (p = 0; p < PRESETS; ++p)
        for (s = 0; s <= SCENES; ++s)
            if (links[p][s] >= 0 && at + 16 < room)
                at += (size_t)snprintf(to + at, room - at, "%s%d.%d>%d", at ? "," : "", p, s - 1, links[p][s]);
    if (!at)
        snprintf(to, room, "-");
}

static int link_set(int preset, int scene, int voice)
{
    if (preset < 0 || preset >= PRESETS || scene < -1 || scene >= SCENES || voice < -1 || voice >= PRESETS)
        return -1;
    if (voice >= 0 && links[preset][scene + 1] < 0 && links_count() >= LINKS_MOST)
        return -1;
    links[preset][scene + 1] = (signed char)voice;
    return 0;
}

static void links_read(const char *value)
{
    links_clear();
    while (*value) {
        int p, s, v, used = 0;
        if (sscanf(value, "%d.%d>%d%n", &p, &s, &v, &used) == 3)
            link_set(p, s, v);
        value += used ? used : 1;
        while (*value == ',')
            ++value;
    }
}

static int number_of(const char *text, long low, long high, int *out)
{
    char *end;
    long n;
    if (!text || !*text)
        return -1;
    n = strtol(text, &end, 10);
    if (*end || n < low || n > high)
        return -1;
    *out = (int)n;
    return 0;
}

/* A line's presets, from its PLIST: "N:NAME;..." (a ';' of a name is said as ','), or "-". */
static void slots_text(int k, char *to, size_t room)
{
    struct heard h;
    char *line, *rest;
    size_t at = 0;
    lane_ask(k, "PLIST", &h);
    to[0] = 0;
    for (line = strtok_r(h.text, "\r\n", &rest); line; line = strtok_r(0, "\r\n", &rest)) {
        int slot;
        char *first = strchr(line, '\''), *last = strrchr(line, '\''), *c;
        if (sscanf(line, "PRE %d ", &slot) != 1 || slot < 0 || slot >= PRESETS || !first || last <= first)
            continue;
        *last = 0;
        for (c = first + 1; *c; ++c)
            if (*c == ';' || *c < ' ' || *c > '~')
                *c = *c == ';' ? ',' : '?';
        if (at + strlen(first + 1) + 8 < room)
            at += (size_t)snprintf(to + at, room - at, "%s%d:%s", at ? ";" : "", slot, first + 1);
    }
    if (!at)
        snprintf(to, room, "-");
}

/* --- a capture put into a line's library, not into its amp ---
 * The editor's upload of a capture goes through the amp on a pedal (LDBEGIN, LDB, LDEND load it and the amp plays it, CSAVE keeps
 * it), which on a Pi with capture blocks would change the amp's sound for a capture meant for a block. Here it goes straight into
 * its slot (core/hrnam.c, hr_nam_keep), in pieces, the line's own (the line of the port that was asked), one at a time:
 *     HRPI cbegin SLOT BYTES NAME   a capture of BYTES for slot SLOT (0 to 14), under NAME: "HRPI cbegin SLOT BYTES"
 *     HRPI cb AT HEX                its bytes from AT, in order (a piece may be sent again): "HRPI cb AT COUNT"
 *     HRPI cend CRC                 all of it there, its CRC-32 in 8 digits: written, "HRPI cend ok SLOT BYTES 'NAME'"
 * Only an A2-Lite capture whose last four bytes are the CRC-32 of the rest is taken; a CSAVE of the same capture keeps the same
 * bytes in the slot. The amp plays on as it did, also when it plays that slot (the editor loads it again then). */
enum { PIECE_MOST = 480 };
static struct upload {
    int open, slot;
    uint32_t size, have;
    char name[24];
    uint8_t data[HR_NAM_MOST];
} uploads[LANES];

static void upload_line(int lane, const char *word, char *answer, size_t room)
{
    struct upload *u = &uploads[lane];
    if (!strcmp(word, "cbegin")) {
        char *a = strtok(0, " "), *b = strtok(0, " "), *name = strtok(0, "");
        int slot, size;
        size_t length = name ? strlen(name) : 0, k;
        int bad = number_of(a, 0, HR_NAM_SLOTS - 1, &slot) || number_of(b, 64, HR_NAM_MOST, &size) || !length || length > 23
            || name[0] == ' ' || name[length - 1] == ' ';
        for (k = 0; !bad && k < length; ++k)
            bad = name[k] < 0x20 || name[k] > 0x7E || name[k] == '\'';
        if (bad)
            snprintf(answer, room, "HRPI ERR cbegin SLOT BYTES NAME: a slot 0 to %u, 64 to %u bytes, a name of 1 to 23 letters\n", HR_NAM_SLOTS - 1, HR_NAM_MOST);
        else {
            u->open = 1;
            u->slot = slot;
            u->size = (uint32_t)size;
            u->have = 0;
            memcpy(u->name, name, length + 1);
            snprintf(answer, room, "HRPI cbegin %d %d\n", slot, size);
        }
    } else if (!strcmp(word, "cb")) {
        char *a = strtok(0, " "), *hex = strtok(0, " ");
        size_t digits = hex ? strlen(hex) : 0, count = digits / 2;
        int at;
        if (!u->open)
            snprintf(answer, room, "HRPI ERR cb: no capture begun\n");
        else if (strtok(0, " ") || number_of(a, 0, (long)u->size - 1, &at) || !count || digits % 2 || count > PIECE_MOST
                 || (uint32_t)at > u->have || (uint32_t)at + count > u->size || hr_key_unhex(hex, u->data + at, count))
            snprintf(answer, room, "HRPI ERR cb AT HEX: in order, up to %d bytes, within the capture\n", PIECE_MOST);
        else {
            if ((uint32_t)at + count > u->have)
                u->have = (uint32_t)at + (uint32_t)count;
            snprintf(answer, room, "HRPI cb %d %zu\n", at, count);
        }
    } else {
        char *a = strtok(0, " "), *end = 0;
        unsigned long crc = a && strlen(a) == 8 ? strtoul(a, &end, 16) : 0;
        int rc, was;
        if (!u->open)
            snprintf(answer, room, "HRPI ERR cend: no capture begun\n");
        else if (strtok(0, " ") || !end || *end)
            snprintf(answer, room, "HRPI ERR cend CRC: 8 digits\n");
        else if (u->have != u->size)
            snprintf(answer, room, "HRPI ERR cend: %u of %u bytes came\n", u->have, u->size);
        else if (hr_nam_crc(u->data, u->size) != (uint32_t)crc)
            snprintf(answer, room, "HRPI ERR cend: the CRC is not the bytes'\n");
        else {
            was = hr_pedal_use(lane);
            rc = hr_nam_keep((uint32_t)u->slot, u->name, u->data, u->size);
            hr_pedal_use(was);
            u->open = 0;
            if (rc)
                snprintf(answer, room, "HRPI ERR cend: %s\n", rc == -3 || rc == -4 ? "not a capture the Raspberry Pi takes" : "the library cannot be written");
            else
                snprintf(answer, room, "HRPI cend ok %d %u '%s'\n", u->slot, u->size, u->name);
        }
    }
}

/* --- what is kept of the service's own settings --- */
static const char *settings_file;
static int old_settings;
static int copies_kept[LANES] = { 1, 1 };               /* the copies each line had (copies=, copies2=): made again at the start */

static void settings_read(void)
{
    char row[2048];
    int has_setup = 0;
    FILE *f = settings_file ? fopen(settings_file, "r") : 0;
    old_settings = f != NULL;
    while (f && fgets(row, sizeof row, f)) {
        char *value = strchr(row, '=');
        row[strcspn(row, "\r\n")] = 0;
        if (!value)
            continue;
        *value++ = 0;
        if (!strcmp(row, "card") && device_named(value))
            strcpy(card_name, value);
        else if (!strcmp(row, "input") && input_of(value) >= 0)
            input_mode = input_of(value);
        else if (!strcmp(row, "midi") && (device_named(value) || !strcmp(value, "off")))
            strcpy(midi_name, value);
        else if (!strcmp(row, "lines"))
            lanes_on = !strcmp(value, "2") ? 2 : 1;
        else if (!strcmp(row, "out"))
            split = !strcmp(value, "split");
        else if (!strcmp(row, "solo")) {
            has_setup = 1;
            solo = !strcmp(value, "2") ? 2 : !strcmp(value, "1") ? 1 : 0;
        }
        else if (!strcmp(row, "inputtrim1") || !strcmp(row, "inputtrim2")) {
            int db;
            old_settings = 0;
            if (!number_of(value, HR_INPUT_MIN, HR_INPUT_MAX, &db))
                set_input_trim(row[9] - '1', db);
        }
        else if (!strcmp(row, "trim1") || !strcmp(row, "trim2")) {
            int db, mute;
            char *flag = strchr(value, ',');
            if (flag) {
                *flag++ = 0;
                if (!number_of(value, -30, 0, &db) && !number_of(flag, 0, 1, &mute))
                    set_level(row[4] - '1', db, mute);
            }
        }
        else if (!strcmp(row, "links"))
            links_read(value);
        else if (!strcmp(row, "action1"))
            action_read(value);
        else if (!strcmp(row, "copies") || !strcmp(row, "copies2"))
            copies_kept[row[6] == '2'] = atoi(value) >= 1 && atoi(value) <= COPIES_MOST ? atoi(value) : 1;
        else if (!strcmp(row, "cmidi") || !strcmp(row, "cmidi2"))
            lmidi[row[5] == '2'].known = !hex_bytes(value, lmidi[row[5] == '2'].set, MIDI_BYTES);
        else if ((!strcmp(row, "cmap") || !strcmp(row, "cmap2")) && strlen(value) >= 2 * MAP_ENTRIES * MAP_BYTES)
            hex_bytes(value, &lmidi[row[4] == '2'].map[0][0], MAP_ENTRIES * MAP_BYTES);
        else if ((!strcmp(row, "name1") || !strcmp(row, "name2")) && line_name_ok(value))
            strcpy(line_names[row[4] == '2'], value);
    }
    /* Before instrument selection, out=split only applied while both lines
     * were running. A saved single line still played through both outputs. */
    if (!has_setup && lanes_on == 1)
        split = 0;
    if (f)
        fclose(f);
}

/* The settings as the file has them. */
static void settings_text(char *to, size_t room)
{
    char kept[1200];
    links_text(kept, sizeof kept);
    int k;
    size_t at;
    snprintf(to, room, "card=%s\ninput=%s\nmidi=%s\nlines=%d\nout=%s\nlinks=%s\ncopies=%d\ncopies2=%d\n", card_name,
             INPUT_WORD[input_mode], midi_name, lanes_on, split ? "split" : "mix", kept, lanes[0].copies,
             lanes[1].started ? lanes[1].copies : copies_kept[1]);
    at = strlen(to);
    if (at < room)
        snprintf(to + at, room - at, "solo=%d\ntrim1=%d,%d\ntrim2=%d,%d\ninputtrim1=%d\ninputtrim2=%d\n",
                 solo, trim_db[0], muted[0], trim_db[1], muted[1], inputs[0].db, inputs[1].db);
    for (k = 0; k < LANES; ++k)                         /* the lines' names */
        if (line_names[k][0] && (at = strlen(to)) + LINE_NAME + 8 < room)
            snprintf(to + at, room - at, "name%d=%s\n", k + 1, line_names[k]);
    for (k = 0; k < LANES; ++k)                         /* MIDI's own forms of a line, as the editor wrote them */
        if (lmidi[k].known && (at = strlen(to)) + 2 * (MIDI_BYTES + MAP_ENTRIES * MAP_BYTES) + 20 < room) {
            snprintf(to + at, room - at, "cmidi%s=", k ? "2" : "");
            hr_key_hex(lmidi[k].set, MIDI_BYTES, to + strlen(to));
            at = strlen(to);
            snprintf(to + at, room - at, "\ncmap%s=", k ? "2" : "");
            hr_key_hex(&lmidi[k].map[0][0], MAP_ENTRIES * MAP_BYTES, to + strlen(to));
            strcat(to, "\n");
        }
    action_settings(to, room);
}

/* Written beside the file and put in its place whole, so that a Pi that loses its power keeps the old or the new. It waits for
 * the card it is written to: not for the sound's thread (the errands below). */
static void settings_write(const char *text)
{
    char beside[512];
    FILE *f;
    if (!settings_file || snprintf(beside, sizeof beside, "%s.new", settings_file) >= (int)sizeof beside || !(f = fopen(beside, "w")))
        return;
    fputs(text, f);
    if (fflush(f) || fsync(fileno(f)) || fclose(f) || rename(beside, settings_file))
        fprintf(stderr, "hr_service: the settings are not kept: %s\n", strerror(errno));
}

/* --- the visitors: editors and those who ask the service itself --- */
enum { VISITORS = 6, WAITS = 1 << 20 };
enum { GONE, GREETED, UNDECIDED, CONSOLE, SIDE, SHAKING };   /* GREETED: the mark is awaited; UNDECIDED: no key, and no line yet; */
                                                                /* SHAKING: a WebSocket's request is awaited */
enum { FRAMES_ROOM = 16384 };
struct visitor {
    int fd, state, web;                                 /* web: a WebSocket's, whose bytes go in frames */
    int at;                                             /* the lane whose ports it came to */
    uint8_t frames[FRAMES_ROOM];                        /* of a WebSocket: what came and is no whole frame yet, or the request */
    size_t framed;
    unsigned long visit;                                /* counts the visits of this place, so that an answer finds the one that asked */
    uint8_t nonce[HR_KEY_NONCE];
    long long answer_by;
    char line[LINE];
    size_t have;
};
static struct visitor visitors[VISITORS];
static int keyed;
/* The pages a WebSocket is taken from: the Android app's (Capacitor's origin there), and this computer's own for a trial. */
static const char ORIGINS[] = "https://localhost\0capacitor://localhost\0http://localhost\0http://localhost:\0http://127.0.0.1:\0";
static uint8_t key[HR_KEY_BYTES];
static long long quiet_until;
static unsigned long lines, refused;
static double longest_line_us;                          /* the line that took longest, without the blocks that went by in its waits */
static char longest_line[16];
static char broke_in[96];                               /* the lines in which the card began again */
static char version[40] = "-", machine[64] = "-";
/* The minute for letting another device in (HRPI pair): its code, when it ends, the wrong codes that were tried. */
enum { PAIR_SECONDS = 60, PAIR_TRIES = 3 };
static struct {
    char code[7];
    long long until;
    int wrong;
} pairing;

/* What a pedal answers and its editor's connection does not take at once waits in its lane (WAITS bytes): the sound is not
 * kept waiting for a network. An editor that leaves more than that untaken is let go. */

/* Bytes to a visitor that is not the editor with something waiting: as they are, or as a WebSocket's frame. */
static void say_bytes(struct visitor *v, const void *bytes, size_t count, int opcode)
{
    if (v->state == GONE)
        return;
    if (v->web && v->state != SHAKING) {
        uint8_t head[10];
        send(v->fd, head, (size_t)hr_ws_head(head, count, opcode), MSG_NOSIGNAL | (count ? MSG_MORE : 0));
    }
    if (count)
        send(v->fd, bytes, count, MSG_NOSIGNAL);
}

static void say(struct visitor *v, const char *text)
{
    say_bytes(v, text, strlen(text), HR_WS_BINARY);
}

static void let_go(struct visitor *v)
{
    if (v->state != GONE)
        close(v->fd);
    v->state = GONE;
    v->fd = -1;
    v->have = 0;
    v->framed = 0;
    v->web = 0;
    if (lanes[v->at].editor == v) {
        protected_edits[v->at] = 0;
        lanes[v->at].editor = 0;
        lanes[v->at].waiting_from = lanes[v->at].waiting_count = 0;
    }
}

/* --- the lanes' start and their ports --- */
static const char *image;                               /* what each pedal is switched on from */
static int start_mode = -1;                             /* -1: switched on as a pedal is; else the mode it is put into */
static char flash_1[512], flash_2[512];                 /* line 1's flash; line 2's beside it; "" for one that forgets */
static struct sockaddr_in bound;                        /* the address the ports are on */

/* A port listened on, or -1. */
static int listen_on(int port)
{
    struct sockaddr_in where = bound;
    int fd = socket(AF_INET, SOCK_STREAM, 0), one = 1;
    if (fd < 0)
        return -1;
    where.sin_port = htons((uint16_t)port);
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    if (bind(fd, (struct sockaddr *)&where, sizeof where) || listen(fd, 4)) {
        close(fd);
        return -1;
    }
    fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    return fd;
}

/* A lane's console: its port, and the next for a web view unless that is 0. 0, or -1 when its port cannot be had. */
static int lane_listen(int k)
{
    struct lane *l = &lanes[k];
    if (l->listener < 0 && (l->listener = listen_on(l->port)) < 0)
        return -1;
    if (l->web_port && l->web_listener < 0 && (l->web_listener = listen_on(l->web_port)) < 0)
        fprintf(stderr, "port %d cannot be listened on for a web view: %s\n", l->web_port, strerror(errno));
    return 0;
}

static void lane_close(int k)
{
    struct lane *l = &lanes[k];
    int i;
    for (i = 0; i < VISITORS; ++i)
        if (visitors[i].state != GONE && visitors[i].at == k)
            let_go(&visitors[i]);
    if (l->listener >= 0)
        close(l->listener);
    if (l->web_listener >= 0)
        close(l->web_listener);
    l->listener = l->web_listener = -1;
}

/* Older voices and copies read their owner's global settings. Preserve that
 * starting point when their own sector is still erased. Never overwrite a
 * private setting, or any of the preset, capture or IR slots. */
static int open_line_flash(const char *file, int owner)
{
    enum { GLOBALS = 0xFE000, SIZE = 4096 };
    const int inherit = old_settings && access(file, F_OK) == 0;
    if (hr_pedal_flash(file))
        return -1;
    if (inherit) {
        uint8_t sector[SIZE];
        if (hr_pedal_flash_read(GLOBALS, sector, SIZE))
            return -1;
        for (int i = 0; i < SIZE; ++i)
            if (sector[i] != 0xff)
                return 0;
        int was = hr_pedal_use(owner);
        int result = hr_pedal_flash_read(GLOBALS, sector, SIZE);
        hr_pedal_use(was);
        if (result)
            return -1;
        return hr_pedal_flash_put(GLOBALS, sector, SIZE);
    }
    return 0;
}

/* One line or two. Line 2's pedal is switched on the first time (the card is started again behind it: it waited), and its
 * console's ports are opened; going back to one, its console is closed and its pedal waits in memory. */
static void lanes_apply(int wanted)
{
    lanes_says[0] = 0;
    if (wanted > 1 && !lanes[1].started) {
        int was = hr_pedal_use(1);
        if (flash_2[0] && open_line_flash(flash_2, 0))
            snprintf(lanes_says, sizeof lanes_says, "line 2's flash cannot be had: %s", strerror(errno));
        else if (start_mode < 0 ? hr_pedal_switch_on(image) : hr_pedal_start(image, start_mode))
            snprintf(lanes_says, sizeof lanes_says, "line 2 does not start: %s", hr_pedal_fault() ? hr_pedal_fault() : "-");
        else
            lanes[1].started = 1;
        hr_pedal_use(was);
        if (lanes[1].started && copies_kept[1] > 1 && copies_apply(1, copies_kept[1]))
            snprintf(lanes_says, sizeof lanes_says, "line 2: %.180s", copies_says);
        if (playing())
            sound_apply();
    }
    if (wanted > 1 && lanes[1].started && lane_listen(1)) {
        snprintf(lanes_says, sizeof lanes_says, "line 2's port %d cannot be listened on: %s", lanes[1].port, strerror(errno));
        lane_close(1);
    }
    if (wanted > 1 && lanes[1].started && lanes[1].listener >= 0)
        lanes_on = 2;
    else {
        if (lanes_on > 1)
            lane_close(1);
        lanes_on = 1;
    }
}

/* Why a running line's pedal (one of its copies) stopped, or 0. */
static const char *lanes_fault(void)
{
    int k, c;
    for (k = 0; k < lanes_on; ++k)
        for (c = 0; c < lanes[k].copies; ++c) {
            int was = hr_pedal_use(lanes[k].pedal[c]);
            const char *why = hr_pedal_fault();
            hr_pedal_use(was);
            if (why)
                return why;
        }
    return 0;
}

/* As much of what waits as the lane's editor's connection takes now. */
static void pass_on(struct lane *l)
{
    while (l->waiting_count && l->editor) {
        ssize_t sent = send(l->editor->fd, l->waiting + l->waiting_from, l->waiting_count, MSG_NOSIGNAL);
        if (sent > 0) {
            l->waiting_from += (size_t)sent;
            l->waiting_count -= (size_t)sent;
        } else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
            return;
        else if (!(sent < 0 && errno == EINTR))
            let_go(l->editor);
    }
    l->waiting_from = 0;
}

/* What a pedal answers goes to its lane's editor in its order: at once when nothing waits and the connection takes it. */
static void editor_bytes(struct lane *l, const uint8_t *bytes, unsigned count)
{
    if (!l->editor)
        return;
    if (!l->waiting_count)
        while (count) {
            ssize_t sent = send(l->editor->fd, bytes, count, MSG_NOSIGNAL);
            if (sent > 0) {
                bytes += sent;
                count -= (unsigned)sent;
            } else if (sent < 0 && errno == EINTR)
                continue;
            else if (sent < 0 && (errno == EAGAIN || errno == EWOULDBLOCK))
                break;
            else {
                let_go(l->editor);
                return;
            }
        }
    if (!count)
        return;
    if (!l->waiting && !(l->waiting = malloc(WAITS))) {
        let_go(l->editor);
        return;
    }
    if (l->waiting_from) {                              /* what waits stands at the buffer's start */
        memmove(l->waiting, l->waiting + l->waiting_from, l->waiting_count);
        l->waiting_from = 0;
    }
    if (count > WAITS - l->waiting_count) {
        let_go(l->editor);
        return;
    }
    memcpy(l->waiting + l->waiting_count, bytes, count);
    l->waiting_count += count;
}

/* The same, as a frame of its own to an editor that came with a WebSocket. `to` is the lane. */
static void to_editor(const uint8_t *bytes, unsigned count, void *to)
{
    struct lane *l = to ? to : &lanes[0];
    if (l->editor && l->editor->web) {
        uint8_t head[10];
        editor_bytes(l, head, (unsigned)hr_ws_head(head, count, HR_WS_BINARY));
    }
    editor_bytes(l, bytes, count);
}

/* What a copy other than 0 says, to the line's editor with "@N " in front of each of its lines. */
static void copy_said(const uint8_t *bytes, unsigned count, void *to)
{
    struct copy_voice *v = to;
    char head[16];
    unsigned from = 0, k;
    for (k = 0; k < count; ++k) {
        if (v->fresh) {
            if (k > from)
                to_editor(bytes + from, k - from, v->lane);
            from = k;
            snprintf(head, sizeof head, "@%d ", v->copy);
            to_editor((const uint8_t *)head, (unsigned)strlen(head), v->lane);
            v->fresh = 0;
        }
        if (bytes[k] == '\n')
            v->fresh = 1;
    }
    if (count > from)
        to_editor(bytes + from, count - from, v->lane);
}

/* --- the copies of a line ---
 * A copy that is needed is made as line 2's pedal is: switched on from the image (or started in the mode asked for), with a
 * flash of its own beside the line's ("-c1" and on before ".bin": its presets and settings), the line's library, and its place
 * in the chain (all but the last leave the global EQ to the last). Copies stay made; fewer copies run when fewer are asked. */

static void copy_places(struct lane *l)
{
    int c;
    for (c = 0; c < l->copies; ++c) {
        int was = hr_pedal_use(l->pedal[c]);
        hr_pedal_inner(c < l->copies - 1);
        hr_pedal_use(was);
    }
    hr_pedal_lane(l->pedal, l->copies);                 /* the line's copies, in order: blocks that stand for branches name them */
}

static int copies_apply(int k, int wanted)
{
    struct lane *l = &lanes[k];
    copies_says[0] = 0;
    if (wanted < 1)
        wanted = 1;
    if (wanted > COPIES_MOST)
        wanted = COPIES_MOST;
    while (l->made < wanted) {
        const int c = l->made;
        char file[sizeof flash_2 + 16];
        int was, failed = 0;
        if (next_pedal >= HR_PEDAL_PEDALS) {
            snprintf(copies_says, sizeof copies_says, "no more copies in this program");
            break;
        }
        int fresh = 1;                                  /* a copy that had no flash yet: no AMP block in it until one is put there */
        was = hr_pedal_use(next_pedal);
        if (flash_1[0]) {
            const char *base = k ? flash_2 : flash_1;
            size_t length = strlen(base), stem = length > 4 && !strcmp(base + length - 4, ".bin") ? length - 4 : length;
            snprintf(file, sizeof file, "%.*s-c%d%s", (int)stem, base, c, base + stem);
            fresh = access(file, F_OK) != 0;
            if (open_line_flash(file, l->pedal[0])) {
                snprintf(copies_says, sizeof copies_says, "copy %d's flash cannot be had: %s", c, strerror(errno));
                failed = 1;
            }
        }
        if (!failed && (start_mode < 0 ? hr_pedal_switch_on(image) : hr_pedal_start(image, start_mode))) {
            snprintf(copies_says, sizeof copies_says, "copy %d does not start: %s", c, hr_pedal_fault() ? hr_pedal_fault() : "-");
            failed = 1;
        }
        if (!failed) {
            hr_pedal_library(l->pedal[0]);
            if (fresh)
                hr_pedal_line("AMPX 0", 0, 0);
        }
        hr_pedal_use(was);
        if (failed)
            break;
        l->pedal[c] = next_pedal++;
        l->voice[c].lane = l;
        l->voice[c].copy = c;
        l->voice[c].fresh = 1;
        l->made = c + 1;
        if (playing())
            sound_apply();                              /* a copy's start held the card up: it is begun again behind it */
    }
    l->copies = wanted <= l->made ? wanted : l->made;
    copy_places(l);
    return copies_says[0] ? -1 : 0;
}

/* --- MIDI of a line whose chain is copies ---
 * MIDI's settings (MIDI =, 30 bytes: the channels, the controllers of the scene, bypass, tuner, tap, amp, volume, the first of the
 * blocks' sixteen, and four knobs with the place of their block) and its map (MAP, 24 entries of 8 bytes) name blocks by their
 * place in the chain, or by their type and which of that type they are. A copy knows only its own blocks. So the line's own
 * forms are kept here as the editor writes them (HRPI cmidi, HRPI cmap; kept in the settings), and each copy is given its share
 * for the preset that plays: the blocks' controllers begin at the copy's first place in the whole chain, a knob and a map's block
 * go to the copy that has that block, to no other. Made again when a preset is loaded (looked at between lines), when the editor
 * says that the chain changed (HRPI remap), and when the forms change. What a copy other than the first sends of MIDI is its
 * blocks' states alone: the rest the first copy says.
 *     HRPI cmidi [=HEX]        the settings: "HRPI cmidi HEX" (60 digits)
 *     HRPI cmap [K =HEX]       the map: "HRPI cmap HEX" (24 entries of 16 digits)
 *     HRPI remap               each copy's share made again: "HRPI remap ok" */
static const long long MIDI_NS = 200000000;
static char type_name[TYPES_MOST][24];                  /* the application's numbers of its effects (FXT), for the map's blocks */
enum { KNOB_ROWS = 7 };                                /* FXS and each effect of a preset store seven 16-bit values */
static struct range { int valid, low, high; } knob_range[TYPES_MOST][KNOB_ROWS];

static int hex_bytes(const char *text, uint8_t *to, size_t count)
{
    return strlen(text) >= 2 * count && !hr_key_unhex(text, to, count) ? 0 : -1;
}

/* A line of copy C of lane K, its answer into H. */
static void copy_ask(int k, int c, const char *line, struct heard *h)
{
    int was = hr_pedal_use(lanes[k].pedal[c]);
    h->n = 0;
    h->text[0] = 0;
    hr_pedal_line(line, heard_into, h);
    hr_pedal_use(was);
}

static void describe_types(void)
{
    if (!type_name[1][0]) {                             /* asked once: FXT of the first line */
        struct heard h;
        const char *p;
        int type = 0;
        lane_ask(0, "FXT", &h);
        for (p = h.text; (p = strstr(p, "FXT ")) != 0; p += 4) {     /* "FXT N NAME cost=...": an effect; its rows have a space more */
            int n, low, high;
            char word[24];
            if (p[4] != ' ' && sscanf(p + 4, "%d %23s", &n, word) == 2 && n > 0 && n < TYPES_MOST && word[0] >= 'a') {
                type = n;
                strcpy(type_name[type], word);
            } else if (p[4] == ' ' && type && sscanf(p + 4, "%d %23s %d..%d", &n, word, &low, &high) == 4 &&
                       n >= 0 && n < KNOB_ROWS && strcmp(word, "ir_slot") && strcmp(word, "nam_slot"))
                knob_range[type][n] = (struct range){ 1, low, high };
        }
    }
}

static int type_number(const char *name, size_t length)
{
    describe_types();
    for (int t = 1; t < TYPES_MOST; ++t)
        if (strlen(type_name[t]) == length && !strncmp(type_name[t], name, length))
            return t;
    return 0;
}

/* The line's own forms, as the first copy has them: when the line had one copy, they are its. */
static void midi_known(int k)
{
    struct line_midi *m = &lmidi[k];
    struct heard h;
    const char *p;
    if (m->known)
        return;
    lane_ask(k, "MIDI", &h);
    p = strstr(h.text, "MIDI ");
    if (!p || strlen(p) < 9 || hex_bytes(p + 9, m->set, MIDI_BYTES))
        return;
    lane_ask(k, "MAP", &h);
    memset(m->map, 0, sizeof m->map);
    for (p = h.text; (p = strstr(p, "MAP ")) != 0; p += 4) {
        int e;
        char hex[2 * MAP_BYTES + 1];
        if (sscanf(p + 4, "%d %16[0-9a-f]", &e, hex) == 2 && e >= 0 && e < MAP_ENTRIES)
            hex_bytes(hex, m->map[e], MAP_BYTES);
    }
    m->known = 1;
}

/* Each copy's share, for the chain as the copies hold it now. The places are the page's: the series' copies in their order, the
 * blocks of a branch that copies of their own play (nested, core/hrpedal.c) where the EQ block that stands for it is, which has
 * no place itself; AMP blocks have none either (the page's AMP is the settings' amp, the others type 98 and their order). The
 * blocks' controllers go on one a place in each copy whose places follow one another; a copy that has a split played by nested
 * copies has none (its knobs and the map still reach its blocks). */
enum { STAND_LOW = -15, STAND_HZ = 4300, STAND_MOST = 23, ORDER_MOST = COPIES_MOST * (CHAIN_MOST + 1) };
/* A line's chain as the page has it (app/mini/product-copies.js, merged): each copy's blocks as its FXS says them, the EQ blocks
 * that stand for a branch played by nested copies, and the page's order: a series copy's first bank, its AMP block, its second
 * bank; in the place of a block that stands for a branch, the branch's nested copies (each its first bank, its AMP block, its
 * second bank), the block itself having none. In the order, j -1 is copy c's AMP block. */
struct walk {
    int count[COPIES_MOST], amps[COPIES_MOST], amp_on[COPIES_MOST], nested[COPIES_MOST], stand_j[COPIES_MOST], first, n;
    char name[COPIES_MOST][CHAIN_MOST][24], bank[COPIES_MOST][CHAIN_MOST];
    int id[COPIES_MOST][CHAIN_MOST], on[COPIES_MOST][CHAIN_MOST], lane[COPIES_MOST][CHAIN_MOST], group[COPIES_MOST][CHAIN_MOST];
    int first_of[COPIES_MOST][CHAIN_MOST], count_of[COPIES_MOST][CHAIN_MOST];
    int rows[COPIES_MOST][CHAIN_MOST][KNOB_ROWS];
    struct { int c, j; } at[ORDER_MOST];
};

static void walk_put(struct walk *w, int c, int j)
{
    if (w->n < ORDER_MOST) {
        w->at[w->n].c = c;
        w->at[w->n++].j = j;
    }
}

static void walk_order(int k, struct walk *w);

static void chain_walk(int k, struct walk *w)
{
    struct lane *l = &lanes[k];
    struct heard h;
    int c, j;
    for (c = 0; c < l->copies; ++c) {                   /* each copy's blocks: their types, banks, and the ones that stand for branches */
        const char *p;
        w->count[c] = 0;
        copy_ask(k, c, "FXS", &h);
        w->amps[c] = strstr(h.text, "FXS amp=1") != 0;
        w->amp_on[c] = !strstr(h.text, "FXS amp=1 on=0");
        for (p = h.text; (p = strstr(p, "FX ")) != 0 && w->count[c] < CHAIN_MOST; p += 3) {
            const char *id = strstr(p, " id="), *name = id ? strchr(id + 4, ' ') : 0, *rows = strstr(p, " p="), *end = strchr(p, '\n'), *at;
            size_t length;
            int *r;
            j = w->count[c];
            if (!name || (p[3] != 'P' && p[3] != 'Q'))
                continue;
            if (!end)
                end = p + strlen(p);
            length = strcspn(name + 1, " \r\n");
            if (length >= sizeof w->name[c][j])
                length = sizeof w->name[c][j] - 1;
            memcpy(w->name[c][j], name + 1, length);
            w->name[c][j][length] = 0;
            w->bank[c][j] = p[3];
            w->id[c][j] = atoi(id + 4);
            w->on[c][j] = !((at = strstr(name, " on=")) && at < end && at[4] == '0');
            w->lane[c][j] = (at = strstr(name, " l=")) && at < end ? atoi(at + 3) : 0;
            w->group[c][j] = (at = strstr(name, " g=")) && at < end ? atoi(at + 3) : -1;
            r = w->rows[c][j];
            memset(r, 0, sizeof w->rows[c][j]);
            if (rows && rows < end)
                sscanf(rows + 3, "%d,%d,%d,%d,%d,%d,%d", r, r + 1, r + 2, r + 3, r + 4, r + 5, r + 6);
            w->count[c]++;
        }
    }
    walk_order(k, w);
}

/* The same ordering for blocks queried live and those read without loading a preset. */
static void walk_order(int k, struct walk *w)
{
    const struct lane *l = &lanes[k];
    int c, j, x, pass;
    w->first = -1;
    w->n = 0;
    for (c = 0; c < l->copies; ++c) {
        w->nested[c] = w->stand_j[c] = -1;
        for (j = 0; j < w->count[c]; ++j) {
            const int *r = w->rows[c][j];
            w->first_of[c][j] = w->count_of[c][j] = 0;
            if (!strcmp(w->name[c][j], "eq")
                && r[0] == STAND_LOW && r[3] == STAND_LOW && r[2] > STAND_HZ && r[2] <= STAND_HZ + STAND_MOST && r[1] + 16 >= 1
                && c + r[1] + 16 + r[2] - STAND_HZ <= l->copies) {
                w->first_of[c][j] = c + r[1] + 16;
                w->count_of[c][j] = r[2] - STAND_HZ;
            }
        }
    }
    for (c = 0; c < l->copies; ++c)
        for (j = 0; j < w->count[c]; ++j)
            for (x = w->first_of[c][j]; x < w->first_of[c][j] + w->count_of[c][j]; ++x) {
                w->nested[x] = c;
                w->stand_j[x] = j;
            }
    for (c = 0; c < l->copies && w->first < 0; ++c)     /* the page's AMP block: the first of the series' */
        if (w->amps[c] && w->nested[c] < 0)
            w->first = c;
    for (c = 0; c < l->copies; ++c) {                   /* the page's order: a copy's first bank, its AMP, its second bank */
        if (w->nested[c] >= 0)
            continue;
        for (pass = 0; pass < 3; ++pass) {
            if (pass == 1) {
                if (w->amps[c])
                    walk_put(w, c, -1);
                continue;
            }
            for (j = 0; j < w->count[c]; ++j) {
                if (w->bank[c][j] != (pass ? 'Q' : 'P'))
                    continue;
                if (!w->count_of[c][j]) {
                    walk_put(w, c, j);
                    continue;
                }
                for (x = w->first_of[c][j]; x < w->first_of[c][j] + w->count_of[c][j]; ++x) {     /* the branch, in its place */
                    int pass2, i;
                    for (pass2 = 0; pass2 < 3; ++pass2) {
                        if (pass2 == 1) {
                            if (w->amps[x])
                                walk_put(w, x, -1);
                            continue;
                        }
                        for (i = 0; i < w->count[x]; ++i)
                            if (w->bank[x][i] == (pass2 ? 'Q' : 'P') && !w->count_of[x][i])
                                walk_put(w, x, i);
                    }
                }
            }
        }
    }
}

static void midi_remap(int k)
{
    struct lane *l = &lanes[k];
    struct line_midi *m = &lmidi[k];
    static struct walk w;
    static int types[COPIES_MOST][CHAIN_MOST], global[COPIES_MOST][CHAIN_MOST], at_c[ORDER_MOST], at_j[ORDER_MOST];
    struct heard h;
    int c, e, j, o, amp_order[COPIES_MOST], n_amps = 0, places = 0, first;
    midi_known(k);
    if (!m->known)
        return;
    chain_walk(k, &w);
    first = w.first;
    for (c = 0; c < l->copies; ++c) {
        m->count[c] = w.count[c];
        for (j = 0; j < w.count[c]; ++j) {
            types[c][j] = type_number(w.name[c][j], strlen(w.name[c][j]));
            global[c][j] = -1;
        }
    }
    for (o = 0; o < w.n; ++o) {                         /* the places: the blocks in the page's order; the AMP blocks behind the page's */
        c = w.at[o].c;
        j = w.at[o].j;
        if (j < 0) {
            if (c != first && n_amps < COPIES_MOST)
                amp_order[n_amps++] = c;
            continue;
        }
        global[c][j] = places;
        at_c[places] = c;
        at_j[places++] = j;
    }
    for (c = 0; c < l->copies; ++c) {
        uint8_t set[MIDI_BYTES];
        char line[16 + 2 * MIDI_BYTES];
        int i, follows = m->count[c] > 0;
        for (j = 0; j < m->count[c]; ++j)               /* its places follow one another in the page's order */
            follows = follows && global[c][j] >= 0 && global[c][j] == global[c][0] + j;
        m->place[c] = follows ? global[c][0] : 0;
        memcpy(set, m->set, sizeof set);
        if (c != (first >= 0 ? first : 0))              /* the amp's controller: the page's AMP block's, as a pedal's one */
            set[M_AMP] = MIDI_OFF;
        if (set[M_BLOCKS] != MIDI_OFF)
            set[M_BLOCKS] = follows && set[M_BLOCKS] + m->place[c] <= 127 ? (uint8_t)(set[M_BLOCKS] + m->place[c]) : MIDI_OFF;
        for (i = 0; i < MIDI_KNOBS; ++i) {
            uint8_t *knob = set + M_KNOB + 5 * i;
            if (knob[0] == MIDI_OFF)
                continue;
            if (knob[1] < places && at_c[knob[1]] == c)
                knob[1] = (uint8_t)at_j[knob[1]];
            else
                knob[0] = MIDI_OFF;
        }
        memcpy(line, "MIDI =", 6);
        hr_key_hex(set, MIDI_BYTES, line + 6);
        copy_ask(k, c, line, &h);
        for (e = 0; e < MAP_ENTRIES; ++e) {
            uint8_t xs[MAP_BYTES], *a = xs + 4;
            char put[24 + 2 * MAP_BYTES];
            memcpy(xs, m->map[e], sizeof xs);
            if ((a[0] == A_SWITCH_BLOCK || a[0] == A_HELD_BLOCK) && a[2] != BY_PLACE && a[1] == AMP_BLOCK) {
                if (a[2] < n_amps && amp_order[a[2]] == c) {    /* an AMP block behind the page's: "amp on and off" in its copy */
                    a[0] = A_AMP;
                    a[1] = a[2] = a[3] = 0;
                } else
                    memset(a, 0, 4);
            } else if (a[0] == A_AMP) {                 /* "amp on and off": the page's AMP block's too */
                if (c != (first >= 0 ? first : 0))
                    memset(a, 0, 4);
            } else if ((a[0] == A_SWITCH_BLOCK || a[0] == A_HELD_BLOCK) && a[2] == BY_PLACE) {
                if (a[1] < places && at_c[a[1]] == c)
                    a[1] = (uint8_t)at_j[a[1]];
                else
                    memset(a, 0, 4);
            } else if (a[0] == A_SWITCH_BLOCK || a[0] == A_HELD_BLOCK || a[0] == A_KNOB_OF) {
                int n = a[0] == A_KNOB_OF ? 0 : a[2], g, seen = 0, tc = -1, tj = -1;
                for (g = 0; g < places && tc < 0; ++g)  /* the Nth of the type in the page's order, and its copy */
                    if (types[at_c[g]][at_j[g]] == a[1] && seen++ == n) {
                        tc = at_c[g];
                        tj = at_j[g];
                    }
                if (tc == c) {
                    int before = 0;
                    for (j = 0; j < tj; ++j)            /* which of its type it is in its copy, as the copy counts */
                        before += types[c][j] == a[1];
                    if (a[0] != A_KNOB_OF)
                        a[2] = (uint8_t)before;
                } else
                    memset(a, 0, 4);
            }
            snprintf(put, sizeof put, "MAP %d =", e);
            hr_key_hex(xs, MAP_BYTES, put + strlen(put));
            copy_ask(k, c, put, &h);
        }
    }
}

/* Between lines: a line with copies whose preset changed has its MIDI made again. */
static void midi_turn_copies(void)
{
    int k;
    for (k = 0; k < lanes_on; ++k) {
        struct line_midi *m = &lmidi[k];
        struct heard h;
        const char *p;
        if (lanes[k].copies < 2 || now_ns() < m->due)
            continue;
        m->due = now_ns() + MIDI_NS;
        lane_ask(k, "LVL", &h);
        p = strstr(h.text, " p=");
        if (p && atoi(p + 3) != m->preset) {
            m->preset = atoi(p + 3);
            doing = "MIDI for the copies";
            midi_remap(k);
            doing = "";
        }
    }
}

#ifdef HR_ALSA
/* What a copy other than the first sends of MIDI: the controllers of its own blocks' places, nothing else. */
static unsigned midi_kept(const uint8_t *bytes, unsigned count, uint8_t *out)
{
    int pedal = hr_pedal_in_use(), k, c;
    unsigned i = 0, n = 0;
    if (!both_active())
        for (k = 0; k < LANES; ++k)
            if (!active(k))
                for (c = 0; c < lanes[k].copies; ++c)
                    if (lanes[k].pedal[c] == pedal)
                        return 0;
    for (k = 0; k < LANES; ++k)
        for (c = 1; c < lanes[k].copies; ++c)
            if (lanes[k].pedal[c] == pedal) {
                const struct line_midi *m = &lmidi[k];
                const int first = m->set[M_BLOCKS] == MIDI_OFF ? -1 : m->set[M_BLOCKS] + m->place[c];
                while (i < count) {
                    const uint8_t s = bytes[i];
                    const unsigned length = s < 0x80 ? 1 : (s & 0xF0) == 0xC0 || (s & 0xF0) == 0xD0 ? 2 : s >= 0xF0 ? 1 : 3;
                    if ((s & 0xF0) == 0xB0 && i + 2 < count && first >= 0 && bytes[i + 1] >= first && bytes[i + 1] < first + m->count[c]) {
                        memcpy(out + n, bytes + i, 3);
                        n += 3;
                    }
                    i += length;
                }
                return n;
            }
    memcpy(out, bytes, count);
    return count;
}
#endif

/* The cards with an input and an output of sound (or, for MIDI, with a MIDI input) behind `to`: " DEVICE|NAME;DEVICE|NAME". */
static void devices(char *to, size_t room, int midi)
{
#ifdef HR_ALSA
    int card = -1, first = 1;
    while (!snd_card_next(&card) && card >= 0) {
        char name[32], shown[64];
        snd_ctl_t *control;
        snd_ctl_card_info_t *about;
        int has = 0;
        size_t at = strlen(to), k;
        snprintf(name, sizeof name, "hw:%d", card);
        if (snd_ctl_open(&control, name, 0) < 0)
            continue;
        snd_ctl_card_info_alloca(&about);
        if (!snd_ctl_card_info(control, about)) {
            if (midi) {
                snd_rawmidi_info_t *one;
                snd_rawmidi_info_alloca(&one);
                snd_rawmidi_info_set_device(one, 0);
                snd_rawmidi_info_set_subdevice(one, 0);
                snd_rawmidi_info_set_stream(one, SND_RAWMIDI_STREAM_INPUT);
                has = !snd_ctl_rawmidi_info(control, one);
            } else {
                snd_pcm_info_t *one;
                snd_pcm_info_alloca(&one);
                snd_pcm_info_set_device(one, 0);
                snd_pcm_info_set_subdevice(one, 0);
                snd_pcm_info_set_stream(one, SND_PCM_STREAM_CAPTURE);
                has = !snd_ctl_pcm_info(control, one);
                snd_pcm_info_set_stream(one, SND_PCM_STREAM_PLAYBACK);
                has = has && !snd_ctl_pcm_info(control, one);
            }
            snprintf(name, sizeof name, "hw:%s", snd_ctl_card_info_get_id(about));
            snprintf(shown, sizeof shown, "%s", snd_ctl_card_info_get_name(about));
            for (k = 0; shown[k]; ++k)
                if (!strchr("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ ._()+-", shown[k]))
                    shown[k] = '_';
            if (has && device_named(name) && at + strlen(name) + strlen(shown) + 4 < room) {
                snprintf(to + at, room - at, "%s%s|%s", first ? " " : ";", name, shown);
                first = 0;
            }
        }
        snd_ctl_close(control);
    }
#else
    (void)to;
    (void)room;
    (void)midi;
#endif
}

/* Errands: what takes long and is not the sound's is done by a thread of its own, one at a time, while the blocks go on: the
 * lists of devices, the opening of a MIDI input, the writing of the settings' file. The sound's thread asks (errand_ask), and
 * looks between two blocks whether it is done (errands): then it answers the visitor that asked, and takes what was opened. */
enum { E_CARDS = 1, E_MIDIS, E_MIDI, E_KEEP };
static struct {
    sem_t asked;
    atomic_int state;                                   /* 0: free, 1: asked, 2: done */
    int kind;
    struct visitor *who;
    unsigned long visit;
    char word[NAME], text[4096 + LANES * PRESETS * (SCENES + 1) * ACTION_ROOM], answer[900], says[160];
#ifdef HR_ALSA
    snd_rawmidi_t *opened, *opened_out;
#endif
} errand;
static int keep_wanted;                                 /* the settings changed and are not in their file yet */

static void *errand_body(void *to)
{
    (void)to;
    for (;;) {
        while (sem_wait(&errand.asked))
            ;
        if (errand.kind == E_CARDS || errand.kind == E_MIDIS) {
            snprintf(errand.answer, sizeof errand.answer, "HRPI %s", errand.kind == E_CARDS ? "cards" : "midis");
            devices(errand.answer, sizeof errand.answer - 2, errand.kind == E_MIDIS);
            strcat(errand.answer, "\n");
        } else if (errand.kind == E_MIDI) {
            errand.says[0] = 0;
#ifdef HR_ALSA
            errand.opened = errand.opened_out = 0;
            if (strcmp(errand.word, "off")) {
                int said = midi_device(errand.word, &errand.opened, &errand.opened_out);
                if (said < 0)
                    snprintf(errand.says, sizeof errand.says, "%s: %s", errand.word, snd_strerror(said));
            }
#else
            if (strcmp(errand.word, "off"))
                snprintf(errand.says, sizeof errand.says, "this build has no MIDI in it (make ... ALSA=1)");
#endif
        } else if (errand.kind == E_KEEP)
            settings_write(errand.text);
        atomic_store(&errand.state, 2);
    }
    return 0;
}

/* The errands' thread has no place before others: it may wait. */
static void errand_begin(void)
{
    pthread_t thread;
    pthread_attr_t how;
    struct sched_param place = { .sched_priority = 0 };
    sem_init(&errand.asked, 0, 0);
    pthread_attr_init(&how);
    pthread_attr_setinheritsched(&how, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&how, SCHED_OTHER);
    pthread_attr_setschedparam(&how, &place);
    if (pthread_create(&thread, &how, errand_body, 0))
        fprintf(stderr, "no thread for the service's errands: its lists and its settings' file are not there\n");
}

/* 1 when the errand was taken; 0 when another is on its way. */
static int errand_ask(int kind, struct visitor *who, const char *word)
{
    if (atomic_load(&errand.state))
        return 0;
    errand.kind = kind;
    errand.who = who;
    errand.visit = who ? who->visit : 0;
    snprintf(errand.word, sizeof errand.word, "%s", word ? word : "");
    if (kind == E_KEEP)
        settings_text(errand.text, sizeof errand.text);
    atomic_store(&errand.state, 1);
    sem_post(&errand.asked);
    return 1;
}

/* Between two blocks: an errand that is done is answered, and the settings that changed are sent on their way to their file. */
static void errands(void)
{
    if (atomic_load(&errand.state) == 2) {
        if (errand.kind == E_MIDI) {
#ifdef HR_ALSA
            midi_close();
            midi_take(errand.opened, errand.opened_out);
#endif
            strcpy(midi_name, errand.word);
            snprintf(midi_says, sizeof midi_says, "%s", errand.says);
            midi_answer(errand.answer, sizeof errand.answer);
            keep_wanted = 1;
        }
        if (errand.kind != E_KEEP && errand.who && errand.who->state != GONE && errand.who->visit == errand.visit)
            say(errand.who, errand.answer);
        atomic_store(&errand.state, 0);
    }
    if (keep_wanted && errand_ask(E_KEEP, 0, 0))
        keep_wanted = 0;
}

/* --- a line's chain at a glance, for the editor of the other line (app/mini/product-lines.js) ---
 *     HRPI look K      line K's chain in the page's order (struct walk), its preset and that preset's name:
 *                      "HRPI look K on=1 p=PRESET b=ITEMS pn='NAME'", or "HRPI look K on=0" for a line that does not run. An item
 *                      is a block, TYPE@ID (TYPE- when it is off; ID the page's: 100 more for each copy behind the first, the
 *                      page's AMP block "amp", another AMP block 99 behind its copy's hundred), or a split, (BRANCH|BRANCH...), a
 *                      branch its blocks joined by "+"; the items joined by ",", and ",~" behind them when not all fit.
 *     HRPI names       the lines' names: "HRPI names 'NAME1' 'NAME2'" ('' for none)
 *     HRPI name K NAME|-   line K's name, or none: kept in the settings (name1=, name2=); answered as "HRPI names".
 * Read with the copies' own lines, as MIDI's walk is: the line's console stays with its editor. */
enum { LOOK_ROOM = 720 };

/* The split an entry of the order is in, as a number (the copy, bank and split of its own block, or of the block that stands for
 * its branch), and its branch; -1 for none. */
static int look_split(const struct walk *w, int c, int j, int *lane)
{
    int sc = c, sj = j;
    if (w->nested[c] >= 0) {
        sc = w->nested[c];
        sj = w->stand_j[c];
    } else if (j < 0)
        return -1;
    if (w->group[sc][sj] < 0)
        return -1;
    *lane = w->lane[sc][sj];
    return (sc * 2 + (w->bank[sc][sj] == 'Q')) * 1000 + w->group[sc][sj];
}

static void look_put(char *to, size_t room, size_t *at, const char *text)
{
    size_t n = strlen(text);
    if (*at + n >= room)
        n = *at + 1 < room ? room - 1 - *at : 0;
    memcpy(to + *at, text, n);
    *at += n;
    to[*at] = 0;
}

static void look_block(const struct walk *w, int c, int j, char *to, size_t room, size_t *at)
{
    char one[48];
    if (j < 0 && c == w->first)
        snprintf(one, sizeof one, "amp%s@amp", w->amp_on[c] ? "" : "-");
    else if (j < 0)
        snprintf(one, sizeof one, "amp%s@%d", w->amp_on[c] ? "" : "-", 100 * c + 99);
    else
        snprintf(one, sizeof one, "%s%s@%d", w->name[c][j], w->on[c][j] ? "" : "-", 100 * c + w->id[c][j]);
    look_put(to, room, at, one);
}

static void look_text(int k, char *to, size_t room)
{
    static struct walk w;
    struct heard h;
    char items[4096], name[32] = "";
    const char *p;
    size_t at = 0, fits = 0;
    int o = 0, i, preset = -1, more = 0;
    if (k >= lanes_on || !lanes[k].started) {
        snprintf(to, room, "HRPI look %d on=0\n", k + 1);
        return;
    }
    chain_walk(k, &w);
    items[0] = 0;
    while (o < w.n) {
        int lane, key = look_split(&w, w.at[o].c, w.at[o].j, &lane), end = o + 1;
        if (o)
            look_put(items, sizeof items, &at, ",");
        if (key < 0)
            look_block(&w, w.at[o].c, w.at[o].j, items, sizeof items, &at);
        else {                                          /* a split: its branches in their order, each its blocks */
            int low = lane, high = lane, b, l2, branches = 0;
            while (end < w.n && look_split(&w, w.at[end].c, w.at[end].j, &l2) == key)
                ++end;
            for (i = o; i < end; ++i) {
                look_split(&w, w.at[i].c, w.at[i].j, &l2);
                low = l2 < low ? l2 : low;
                high = l2 > high ? l2 : high;
            }
            look_put(items, sizeof items, &at, "(");
            for (b = low; b <= high; ++b) {
                int any = 0;
                for (i = o; i < end; ++i)
                    if (look_split(&w, w.at[i].c, w.at[i].j, &l2) >= 0 && l2 == b) {
                        look_put(items, sizeof items, &at, any ? "+" : branches ? "|" : "");
                        look_block(&w, w.at[i].c, w.at[i].j, items, sizeof items, &at);
                        any = 1;
                    }
                branches += any;
            }
            look_put(items, sizeof items, &at, ")");
        }
        if (at > LOOK_ROOM) {
            more = 1;
            break;
        }
        fits = at;
        o = end;
    }
    if (more) {
        items[fits] = 0;
        at = fits;
        look_put(items, sizeof items, &at, fits ? ",~" : "~");
    }
    copy_ask(k, 0, "PLIST", &h);                        /* the preset that plays, and its name */
    if ((p = strstr(h.text, "current=")) != 0 || (p = strstr(h.text, "actual=")) != 0)
        preset = atoi(strchr(p, '=') + 1);
    for (p = h.text; preset >= 0 && (p = strstr(p, "PRE ")) != 0; p += 4) {
        int slot;
        const char *first = strchr(p, '\''), *end = strchr(p, '\n'), *last;
        if (sscanf(p, "PRE %d ", &slot) != 1 || slot != preset || !first || (end && first > end))
            continue;
        if (!end)
            end = p + strlen(p);
        for (last = end; last > first && *last != '\''; --last)
            ;
        for (i = 0; first + 1 + i < last && i < (int)sizeof name - 1; ++i)     /* what the answer can carry */
            name[i] = first[1 + i] >= 0x20 && first[1 + i] < 0x7f ? first[1 + i] : '?';
        name[i] = 0;
        break;
    }
    snprintf(to, room, "HRPI look %d on=1 p=%d b=%s pn='%s'\n", k + 1, preset, items, name);
}

/* One input on each of two independent libraries, or both inputs to one rig. Leave an already opened
 * second console in place so changing the setup doesn't lose its editor or its unsaved changes. */
static void setup_answer(char *answer, size_t room, int set_trim)
{
    char *arg = strtok(NULL, " ");
    const char *why = NULL;
    if (set_trim) {
        int k, db, mute;
        char *value = strtok(NULL, " "), *flag = strtok(NULL, " ");
        if (strtok(NULL, " ") || number_of(arg, 1, LANES, &k) || number_of(value, -30, 0, &db) || number_of(flag, 0, 1, &mute))
            why = "level LINE DB MUTE";
        else
            set_level(k - 1, db, mute);
    } else if (arg) {
        if (strtok(NULL, " "))
            why = "setup takes one option";
        else if (!strcmp(arg, "out=mix") || !strcmp(arg, "out=split"))
            split = arg[4] == 's';
        else if (!strcmp(arg, "shared")) {
            if (!hr_pedal_has_split_input())
                why = "stereo input unavailable";
            else {
                solo = 1;
                input_mode = INPUT_STEREO;
            }
        } else if (!strcmp(arg, "guitar") || !strcmp(arg, "voice") || !strcmp(arg, "both")) {
            if (arg[0] != 'g' && lanes_on < 2)
                lanes_apply(2);
            if (arg[0] != 'g' && lanes_on < 2)
                why = lanes_says[0] ? lanes_says : "voice unavailable";
            else {
                if (input_mode == INPUT_STEREO)
                    input_mode = INPUT_LEFT;
                solo = arg[0] == 'g' ? 1 : arg[0] == 'v' ? 2 : 0;
            }
        } else
            why = "unknown setup";
    }
    if (why)
        snprintf(answer, room, "HRPI ERR %s\n", why);
    else {
        if (arg)
            keep_wanted = 1;
        const char *mode = input_mode == INPUT_STEREO ? "shared" : both_active() ? "both" : solo == 2 ? "voice" : "guitar";
        snprintf(answer, room, "HRPI setup %s out=%s input=%s lines=%d g=%d,%d v=%d,%d\n", mode, split ? "split" : "mix",
                 INPUT_WORD[input_mode], lanes_on, trim_db[0], muted[0], trim_db[1], muted[1]);
    }
}

#include "hr_actions.h"

/* A line of the service's own: "HRPI " and what is asked. One line answers: at once, or when its errand is done. */
static void service_line(struct visitor *v, char *text)
{
    char answer[900], *word = strtok(text + 5, " ");
    if (!word)
        snprintf(answer, sizeof answer, "HRPI ERR nothing asked\n");
    else if (!strcmp(word, "setup") || !strcmp(word, "level"))
        setup_answer(answer, sizeof answer, word[0] == 'l');
    else if (!strcmp(word, "inputtrim")) {
        const char *value = strtok(NULL, " ");
        int db;
        if (value && (strtok(NULL, " ") || number_of(value, HR_INPUT_MIN, HR_INPUT_MAX, &db)))
            snprintf(answer, sizeof answer, "HRPI ERR inputtrim [-30..12]\n");
        else {
            if (value && db != inputs[v->at].db) {
                set_input_trim(v->at, db);
                keep_wanted = 1;
            }
            snprintf(answer, sizeof answer, "HRPI inputtrim %d\n", inputs[v->at].db);
        }
    } else if (!strcmp(word, "inputpeak")) {
        struct input_stage *s = &inputs[v->at];
        if (strtok(NULL, " "))
            snprintf(answer, sizeof answer, "HRPI ERR inputpeak takes no arguments\n");
        else {
            snprintf(answer, sizeof answer, "HRPI inputpeak %d %d\n", s->raw_peak, s->trimmed_peak);
            s->raw_peak = s->trimmed_peak = 0;
        }
    } else if (!strcmp(word, "sound")) {
        int side = input_mode, changed = 0, bad = 0;
        char card[NAME];
        strcpy(card, card_name);
        while ((word = strtok(0, " ")) != 0) {
            changed = 1;
            if (!strncmp(word, "card=", 5) && device_named(word + 5))
                strcpy(card, word + 5);
            else if (!strncmp(word, "input=", 6) && input_of(word + 6) >= 0)
                side = input_of(word + 6);
            else
                bad = 1;
        }
        if (bad)
            snprintf(answer, sizeof answer, "HRPI ERR sound [card=hw:NAME] [input=left|right|stereo]: the sound is always on\n");
        else if (side == INPUT_STEREO && (both_active() || solo == 2))
            snprintf(answer, sizeof answer, "HRPI ERR stereo input needs one line\n");
        else {
            if (changed) {
                int again_open = strcmp(card, card_name) || !playing();
                input_mode = side;
                strcpy(card_name, card);
                if (again_open)
                    sound_apply();
                keep_wanted = 1;
            }
            snprintf(answer, sizeof answer, "HRPI sound %s card=%s input=%s playing=%d%s%s\n", SOUND_WORD[sound], card_name, INPUT_WORD[input_mode], playing(),
                     sound_says[0] ? " why=" : "", sound_says);
        }
    } else if (!strcmp(word, "midi")) {
        word = strtok(0, " ");
        if (word && strtok(0, " "))
            word = "";
        if (word && !device_named(word) && strcmp(word, "off"))
            snprintf(answer, sizeof answer, "HRPI ERR midi [hw:NAME|off]\n");
        else if (!word)
            midi_answer(answer, sizeof answer);
        else if (errand_ask(E_MIDI, v, word))
            return;                                     /* the answer comes when the device is opened */
        else
            snprintf(answer, sizeof answer, "HRPI ERR the service is busy: ask again\n");
    } else if (!strcmp(word, "cards") || !strcmp(word, "midis")) {
        if (errand_ask(word[0] == 'm' ? E_MIDIS : E_CARDS, v, 0))
            return;                                     /* the answer comes when the list is made */
        snprintf(answer, sizeof answer, "HRPI ERR the service is busy: ask again\n");
    } else if (!strcmp(word, "pair")) {
        uint8_t random[HR_KEY_NONCE];
        if (!keyed)
            snprintf(answer, sizeof answer, "HRPI ERR this service asks for no key\n");
        else if (hr_key_nonce(random))
            snprintf(answer, sizeof answer, "HRPI ERR no random number\n");
        else {
            uint64_t n = 0;
            int k;
            for (k = 0; k < 8; ++k)
                n = n << 8 | random[k];
            snprintf(pairing.code, sizeof pairing.code, "%06u", (unsigned)(n % 1000000u));
            pairing.until = now_ns() + PAIR_SECONDS * 1000000000LL;
            pairing.wrong = 0;
            char where[160] = "";                       /* the Pi's own addresses, for a phone that does not know its name */
            struct ifaddrs *all = 0, *one;
            if (!getifaddrs(&all))
                for (one = all; one; one = one->ifa_next)
                    if (one->ifa_addr && one->ifa_addr->sa_family == AF_INET && !(one->ifa_flags & IFF_LOOPBACK) && strlen(where) + 20 < sizeof where) {
                        char text[INET_ADDRSTRLEN];
                        inet_ntop(AF_INET, &((struct sockaddr_in *)(void *)one->ifa_addr)->sin_addr, text, sizeof text);
                        snprintf(where + strlen(where), sizeof where - strlen(where), "%s%s", where[0] ? "," : "", text);
                    }
            if (all)
                freeifaddrs(all);
            snprintf(answer, sizeof answer, "HRPI pair %s %d %s\n", pairing.code, PAIR_SECONDS, where[0] ? where : "-");
        }
    } else if (!strcmp(word, "lines")) {
        int want = lanes_on, side = split, bad = 0, explicit_count = 0;
        while ((word = strtok(0, " ")) != 0)
            if (!strcmp(word, "1") || !strcmp(word, "2")) {
                explicit_count = 1;
                want = word[0] - '0';
            } else if (!strcmp(word, "out=mix") || !strcmp(word, "out=split"))
                side = word[4] == 's';
            else
                bad = 1;
        if (bad)
            snprintf(answer, sizeof answer, "HRPI ERR lines [1|2] [out=mix|split]\n");
        else {
            if (want != lanes_on || side != split || (explicit_count && solo)) {
                split = side;
                if (want != lanes_on)
                    lanes_apply(want);
                if (explicit_count)
                    solo = 0;
                if (both_active() && input_mode == INPUT_STEREO)
                    input_mode = INPUT_LEFT;
                keep_wanted = 1;
            }
            snprintf(answer, sizeof answer, "HRPI lines %d out=%s line=%d%s%s\n", lanes_on, split ? "split" : "mix", v->at + 1, lanes_says[0] ? " why=" : "", lanes_says);
        }
    } else if (action_command(word, answer, sizeof answer)) {
        /* Answer prepared by hr_actions.h. */
    } else if (!strcmp(word, "links") && !strtok(0, " ")) {
        char kept[800];
        links_text(kept, sizeof kept);
        snprintf(answer, sizeof answer, "HRPI links %s\n", kept);
    } else if (!strcmp(word, "link")) {
        char *a = strtok(0, " "), *b = strtok(0, " "), *c = strtok(0, " "), kept[800];
        int preset, scene, voice;
        if (strtok(0, " ") || number_of(a, 0, PRESETS - 1, &preset) || number_of(b, -1, SCENES - 1, &scene) || number_of(c, -1, PRESETS - 1, &voice))
            snprintf(answer, sizeof answer, "HRPI ERR link PRESET SCENE|-1 VOICE|-1\n");
        else if (link_set(preset, scene, voice))
            snprintf(answer, sizeof answer, "HRPI ERR no more than %d links\n", LINKS_MOST);
        else {
            action_forget(0, preset, scene);
            keep_wanted = 1;
            links_text(kept, sizeof kept);
            snprintf(answer, sizeof answer, "HRPI links %s\n", kept);
        }
    } else if (!strcmp(word, "voices") && !strtok(0, " ")) {
        char list[860];
        if (lanes_on < 2)
            snprintf(answer, sizeof answer, "HRPI ERR one line: line 2 has no presets\n");
        else {
            slots_text(1, list, sizeof list);
            snprintf(answer, sizeof answer, "HRPI voices %s\n", list);
        }
    } else if (!strcmp(word, "look")) {
        char *a = strtok(0, " ");
        int line;
        if (strtok(0, " ") || number_of(a, 1, LANES, &line))
            snprintf(answer, sizeof answer, "HRPI ERR look 1|2\n");
        else
            look_text(line - 1, answer, sizeof answer);
    } else if (!strcmp(word, "names") || !strcmp(word, "name")) {
        int line = 0, bad = 0;
        if (word[4] == 's')
            bad = strtok(0, " ") != 0;
        else {
            char *a = strtok(0, " "), *name = strtok(0, "");
            if (number_of(a, 1, LANES, &line) || !name || (strcmp(name, "-") && !line_name_ok(name)))
                bad = 1;
            else if (strcmp(line_names[line - 1], strcmp(name, "-") ? name : "")) {
                strcpy(line_names[line - 1], strcmp(name, "-") ? name : "");
                keep_wanted = 1;
            }
        }
        if (bad)
            snprintf(answer, sizeof answer, "HRPI ERR names, name 1|2 NAME|-: a name of 1 to %d letters, digits, spaces and . _ -\n", LINE_NAME - 1);
        else
            snprintf(answer, sizeof answer, "HRPI names '%s' '%s'\n", line_names[0], line_names[1]);
    } else if (!strcmp(word, "copies")) {
        char *a = strtok(0, " ");
        int want = lanes[v->at].copies;
        if (strtok(0, " ") || (a && number_of(a, 1, COPIES_MOST, &want)))
            snprintf(answer, sizeof answer, "HRPI ERR copies [1..%d]\n", COPIES_MOST);
        else {
            if (want != lanes[v->at].copies) {
                copies_apply(v->at, want);
                keep_wanted = 1;
            }
            snprintf(answer, sizeof answer, "HRPI copies %d most=%d ticks=%u amp=%u%s%s\n", lanes[v->at].copies, COPIES_MOST, HR_PEDAL_LINE_TICKS, HR_PEDAL_AMP_TICKS,
                     copies_says[0] ? " why=" : "", copies_says);
        }
    } else if (!strcmp(word, "cmidi") || !strcmp(word, "cmap") || !strcmp(word, "remap")) {
        struct line_midi *m = &lmidi[v->at];
        char *a = strtok(0, " "), *b = strtok(0, " ");
        int bad = 0, e = -1;
        midi_known(v->at);
        if (!strcmp(word, "cmidi") && a)
            bad = b || a[0] != '=' || strlen(a + 1) != 2 * MIDI_BYTES || hex_bytes(a + 1, m->set, MIDI_BYTES);
        else if (!strcmp(word, "cmap") && a)
            bad = !b || b[0] != '=' || strlen(b + 1) != 2 * MAP_BYTES || number_of(a, 0, MAP_ENTRIES - 1, &e) || hex_bytes(b + 1, m->map[e], MAP_BYTES);
        else
            bad = !!a;
        if (bad || !m->known)
            snprintf(answer, sizeof answer, "HRPI ERR %s\n", m->known ? "cmidi [=HEX], cmap [K =HEX], remap" : "MIDI's settings are not known");
        else {
            if (a || !strcmp(word, "remap")) {         /* the forms changed, or the chain: each copy's share again */
                midi_remap(v->at);
                if (a)
                    keep_wanted = 1;
            }
            if (!strcmp(word, "cmidi")) {
                strcpy(answer, "HRPI cmidi ");
                hr_key_hex(m->set, MIDI_BYTES, answer + strlen(answer));
            } else if (!strcmp(word, "cmap")) {
                strcpy(answer, "HRPI cmap ");
                hr_key_hex(&m->map[0][0], MAP_ENTRIES * MAP_BYTES, answer + strlen(answer));
            } else
                strcpy(answer, "HRPI remap ok");
            strcat(answer, "\n");
        }
    } else if (!strcmp(word, "cbegin") || !strcmp(word, "cb") || !strcmp(word, "cend"))
        upload_line(v->at, word, answer, sizeof answer);
    else if (!strcmp(word, "about"))
        snprintf(answer, sizeof answer, "HRPI about version=%s blocks=%lu late=%lu again=%lu longest=%.0f lines=%lu%s setup=1 actions=1 inputtrim=1\n", version, blocks, late, again, longest_us, lines,
                 hr_pedal_has_split_input() ? " splitinput=1" : "");
    else
        snprintf(answer, sizeof answer, "HRPI ERR no such line\n");
    say(v, answer);
}

static void copy_line(struct visitor *v, int copy, const char *text);

static void a_line(struct visitor *v)
{
    char *text = v->line;
    if (v->state == GREETED && !strncmp(text, "HRPC ", 5)) {     /* a new device with the code of the minute, for the key */
        int open = pairing.until && now_ns() < pairing.until, same = open && strlen(text) == 11, k;
        unsigned differs = 0;
        for (k = 0; same && k < 6; ++k)                 /* every digit looked at: the time says nothing of where it differs */
            differs |= (unsigned)(text[5 + k] ^ pairing.code[k]);
        if (same && !differs) {
            char digits[2 * HR_KEY_BYTES + 1], answer[16 + 2 * HR_KEY_BYTES];
            hr_key_hex(key, HR_KEY_BYTES, digits);
            snprintf(answer, sizeof answer, "HRPC %s\n", digits);
            say(v, answer);
            pairing.until = 0;                          /* one device a minute */
        } else {
            say(v, "HRPI no\n");
            ++refused;
            quiet_until = now_ns() + 1000000000LL;
            if (open && ++pairing.wrong >= PAIR_TRIES)
                pairing.until = 0;
        }
        let_go(v);
        return;
    }
    if (v->state == GREETED) {                          /* before anything else: the mark of the nonce under the key, and what is asked for */
        uint8_t said[HR_KEY_MARK], wanted[HR_KEY_MARK];
        int side = !strncmp(text, "HRPS ", 5);
        hr_key_mark(key, v->nonce, wanted);
        if (strlen(text) != 5 + 2 * HR_KEY_MARK || (!side && strncmp(text, "HRPI ", 5)) || hr_key_unhex(text + 5, said, HR_KEY_MARK) || !hr_key_same(said, wanted, HR_KEY_MARK)) {
            say(v, "HRPI no\n");
            ++refused;
            quiet_until = now_ns() + 1000000000LL;
            let_go(v);
        } else if (side) {
            v->state = SIDE;
            say(v, "HRPS ok\n");
        } else if (lanes[v->at].editor) {
            say(v, "ERR busy\n");
            let_go(v);
        } else {
            v->state = CONSOLE;
            lanes[v->at].editor = v;
            say(v, "HRPI ok\n");
        }
        return;
    }
    if (v->state == UNDECIDED && !strcmp(text, "HRPS")) {
        v->state = SIDE;
        say(v, "HRPS ok\n");
        return;
    }
    if (!strncmp(text, "HRPI ", 5)) {
        service_line(v, text);
        return;
    }
    if (v->state == UNDECIDED) {                        /* no key: the first line of the pedal's says that this is an editor */
        if (lanes[v->at].editor) {
            say(v, "ERR busy\n");
            let_go(v);
            return;
        }
        v->state = CONSOLE;
        lanes[v->at].editor = v;
    }
    if (v->state != CONSOLE) {
        say(v, "HRPI ERR not a line for the service\n");
        return;
    }
    {                                                   /* "@N " a copy of the line's chain, "@* " each of them */
        struct lane *l = &lanes[v->at];
        int first = 0, last = 0, c;
        if (text[0] == '@') {
            char *end = text + 1;
            long n = 0;
            if (text[1] == '*' && text[2] == ' ') {
                last = l->copies - 1;
                end = text + 2;
            } else {
                n = strtol(text + 1, &end, 10);
                if (end == text + 1 || *end != ' ' || n < 0 || n >= l->copies) {
                    say(v, "ERR @ no such copy\n");
                    return;
                }
                first = last = (int)n;
            }
            text = end + 1;
            for (c = first; c <= last; ++c)
                copy_line(v, c, text);
            return;
        }
    }
    copy_line(v, -1, text);
}

/* A line of the console to a copy of the visitor's line: COPY -1 is copy 0 with its answers as they are, another its answers
 * with "@N " in front. */
static void copy_line(struct visitor *v, int copy, const char *text)
{
    struct lane *l = &lanes[v->at];
    if (!hr_pedal_has_transform() && !strncmp(text, "FX", 2)) {
        /* Two effects of the pedal's application do their work with a transform of the pedal's chip, which a build without
         * hrfft.c's stand-in does not have: what they would give is not their sound. A line that asks for one is answered as
         * the pedal answers what it cannot do. */
        static const char *const chips[] = { "pitchpro", "spectral" };
        size_t k, word = strcspn(text, " ");
        for (k = 0; k < sizeof chips / sizeof *chips; ++k) {
            const char *at = strstr(text + word, chips[k]);
            if (at && at[-1] == ' ' && (!at[strlen(chips[k])] || at[strlen(chips[k])] == ' ')) {
                char answer[160], head[16] = "";
                if (copy >= 0)
                    snprintf(head, sizeof head, "@%d ", copy);
                snprintf(answer, sizeof answer, "%sERR %.*s %s needs the pedal's own chip: it is not on a Raspberry Pi\n", head, (int)word, text, chips[k]);
                say(v, answer);
                return;
            }
        }
    }
    {
        long long from = now_ns();
        unsigned long began = again;
        double took;
        int was = hr_pedal_use(l->pedal[copy < 0 ? 0 : copy]);
        between_us = 0;
        doing = text;
        if (copy < 0) {
            if (!editing_command(v->at, copy, 1, text, to_editor, l))
                hr_pedal_line(text, to_editor, l);
        } else {
            l->voice[copy].fresh = 1;
            if (!editing_command(v->at, copy, v->line[1] == '*', text, copy_said, &l->voice[copy]))
                hr_pedal_line(text, copy_said, &l->voice[copy]);
        }
        doing = "";
        hr_pedal_use(was);
        took = (double)(now_ns() - from) / 1e3 - between_us;
        if (took > longest_line_us) {
            longest_line_us = took;
            snprintf(longest_line, sizeof longest_line, "%.*s", (int)strcspn(text, " "), text);
        }
        if (again != began && strlen(broke_in) + 20 < sizeof broke_in)
            snprintf(broke_in + strlen(broke_in), 20, " %.*s", (int)strcspn(text, " ") > 16 ? 16 : (int)strcspn(text, " "), text);
        ++lines;
    }
}

/* An editor that looks for a HyperRig on its network sends "HRPI?" to every machine of it (UDP, the console's port). The answer
 * goes to the one that asked: whether a key is asked for, the console's port, the version of the HyperRig that runs here and
 * the machine's name. No more than ten answers in a second. */
static int finder = -1;

static void found(void)
{
    static long long from;
    static int answered;
    int k;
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
    for (k = 0; k < lanes_on; ++k)                      /* each line, as a HyperRig of its own on its own port */
        if (lanes[k].listener >= 0) {
            snprintf(answer, sizeof answer, "HRPI! %d %d %s %s\n", keyed, lanes[k].port, version, machine);
            sendto(finder, answer, strlen(answer), MSG_NOSIGNAL, (struct sockaddr *)&who, size);
        }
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

/* The greeting, behind which the visitor is GREETED (it shows the mark) or UNDECIDED (there is no key to show). */
static void greet(struct visitor *v)
{
    if (keyed) {
        char digits[2 * HR_KEY_NONCE + 1], greeting[16 + 2 * HR_KEY_NONCE];
        if (hr_key_nonce(v->nonce)) {
            let_go(v);
            return;
        }
        hr_key_hex(v->nonce, HR_KEY_NONCE, digits);
        snprintf(greeting, sizeof greeting, "HRPI 1 %s\n", digits);
        v->state = GREETED;
        v->answer_by = now_ns() + 5000000000LL;
        say(v, greeting);
    } else {
        v->state = UNDECIDED;
        say(v, "HRPI 0\n");
    }
}

static void welcome(int from, int at)
{
    static const char busy[] = "ERR busy\n";
    struct visitor *v = 0;
    int come = accept(from, 0, 0), one = 1, k;
    if (come < 0)
        return;
    for (k = 0; k < VISITORS && !v; ++k)
        if (visitors[k].state == GONE)
            v = &visitors[k];
    if (!v || now_ns() < quiet_until) {
        if (from == lanes[at].listener)                 /* a WebSocket's request has not been read: it is only closed */
            send(come, busy, sizeof busy - 1, MSG_NOSIGNAL);
        close(come);
        return;
    }
    v->fd = come;
    v->have = 0;
    v->framed = 0;
    v->web = from == lanes[at].web_listener;
    v->at = at;
    ++v->visit;
    setsockopt(come, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    fcntl(come, F_SETFL, fcntl(come, F_GETFL) | O_NONBLOCK);
    if (v->web) {                                       /* first the request, then the greeting in a frame */
        v->state = SHAKING;
        v->answer_by = now_ns() + 5000000000LL;
        return;
    }
    greet(v);
}

/* Bytes of the lines of a visitor, as they came. */
static void heard(struct visitor *v, const uint8_t *got, size_t n)
{
    size_t i;
    for (i = 0; i < n && v->state != GONE; ++i)
        if (got[i] == '\n') {
            if (v->have && v->line[v->have - 1] == '\r')
                --v->have;
            v->line[v->have] = 0;
            if (v->have < LINE - 1 && v->have)          /* a line that was too long was cut off and is not given */
                a_line(v);
            v->have = 0;
        } else if (v->have < LINE - 1)
            v->line[v->have++] = (char)got[i];
        else
            v->have = LINE - 1;
}

/* Bytes of a WebSocket: first its request, then frames, whose payloads are the lines. */
static void heard_web(struct visitor *v, const uint8_t *got, size_t n)
{
    static uint8_t payload[FRAMES_ROOM];
    if (n > FRAMES_ROOM - v->framed) {
        let_go(v);
        return;
    }
    memcpy(v->frames + v->framed, got, n);
    v->framed += n;
    if (v->state == SHAKING) {
        char request[FRAMES_ROOM + 1], answer[512], *end;
        memcpy(request, v->frames, v->framed);
        request[v->framed] = 0;
        if (!(end = strstr(request, "\r\n\r\n")))
            return;
        end[2] = 0;
        if (hr_ws_handshake(request, "/hyperrig", ORIGINS, answer)) {
            say(v, answer);
            let_go(v);
            return;
        }
        say(v, answer);
        v->framed = 0;
        greet(v);
        return;
    }
    while (v->state != GONE && v->framed) {
        size_t size = 0, k;
        int opcode = 0;
        long took = hr_ws_frame(v->frames, v->framed, payload, sizeof payload, &size, &opcode);
        if (took == 0)
            return;
        if (took < 0) {
            let_go(v);
            return;
        }
        k = (size_t)took;
        memmove(v->frames, v->frames + k, v->framed - k);
        v->framed -= k;
        if (opcode == HR_WS_CLOSE) {
            say_bytes(v, payload, size < 2 ? size : 2, HR_WS_CLOSE);
            let_go(v);
        } else if (opcode == HR_WS_PING)
            say_bytes(v, payload, size, HR_WS_PONG);
        else if (opcode <= HR_WS_BINARY)
            heard(v, payload, size);
    }
}

/* What came on the network, for up to `wait` nanoseconds. */
static void serve(long long wait)
{
    enum { FIRST = 1 + 2 * LANES };                     /* the finder, each lane's two listeners, then the visitors */
    struct pollfd p[FIRST + VISITORS];
    struct timespec t = { (time_t)(wait / 1000000000LL), (long)(wait % 1000000000LL) };
    int k;
    memset(p, 0, sizeof p);
    p[0].fd = finder;                                   /* one that is not there (-1) is passed over */
    p[0].events = POLLIN;
    for (k = 0; k < LANES; ++k) {
        p[1 + 2 * k].fd = k < lanes_on ? lanes[k].listener : -1;
        p[2 + 2 * k].fd = k < lanes_on ? lanes[k].web_listener : -1;
        p[1 + 2 * k].events = p[2 + 2 * k].events = POLLIN;
    }
    for (k = 0; k < VISITORS; ++k) {
        struct visitor *v = &visitors[k];
        if ((v->state == GREETED || v->state == SHAKING) && now_ns() > v->answer_by)
            let_go(v);
        p[FIRST + k].fd = v->state == GONE ? -1 : v->fd;
        p[FIRST + k].events = (short)(POLLIN | (v == lanes[v->at].editor && lanes[v->at].waiting_count ? POLLOUT : 0));
    }
    if (ppoll(p, FIRST + VISITORS, &t, 0) <= 0)
        return;
    if (p[0].revents & POLLIN)
        found();
    for (k = 0; k < LANES; ++k) {
        if (p[1 + 2 * k].revents & POLLIN)
            welcome(p[1 + 2 * k].fd, k);
        if (p[2 + 2 * k].revents & POLLIN)
            welcome(p[2 + 2 * k].fd, k);
    }
    for (k = 0; k < VISITORS; ++k) {
        struct visitor *v = &visitors[k];
        if (v->state == GONE || p[FIRST + k].fd != v->fd)
            continue;
        if (v == lanes[v->at].editor && (p[FIRST + k].revents & POLLOUT))
            pass_on(&lanes[v->at]);
        if (v->state != GONE && (p[FIRST + k].revents & (POLLIN | POLLHUP | POLLERR))) {
            uint8_t got[2048];
            ssize_t n = recv(v->fd, got, sizeof got, 0);
            if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR))
                let_go(v);
            else if (n > 0 && v->web)
                heard_web(v, got, (size_t)n);
            else if (n > 0)
                heard(v, got, (size_t)n);
        }
    }
}

int main(int argc, char **argv)
{
    struct sockaddr_in where;
    int port = 5155, web_port = -1, mode = -1, k, open_to_all = 0, skipping = 0, real_time_place = 0, mute = 0;
    const char *bind_to = 0, *flash = 0, *key_file = 0, *card = 0, *input = 0, *midi = 0;
    long long due, turn_due = 0, card_due;
    if (argc < 2)
        return fprintf(stderr, "usage: hr_service IMAGE (--key FILE | --open) [--port N] [--web-port N] [--bind ADDRESS] [--mode M] [--flash FILE] [--settings FILE] "
                               "[--card DEVICE [--input left|right|stereo] [--mute]] [--midi DEVICE]\n"), 2;
    for (k = 2; k < argc; ++k)
        if (!strcmp(argv[k], "--open"))
            open_to_all = 1;
        else if (!strcmp(argv[k], "--mute"))
            mute = 1;
        else if (k + 1 >= argc)
            return fprintf(stderr, "%s wants a word behind it, or is no option\n", argv[k]), 2;
        else if (!strcmp(argv[k], "--port"))
            port = atoi(argv[++k]);
        else if (!strcmp(argv[k], "--web-port"))
            web_port = atoi(argv[++k]);
        else if (!strcmp(argv[k], "--bind"))
            bind_to = argv[++k];
        else if (!strcmp(argv[k], "--mode"))
            mode = atoi(argv[++k]);
        else if (!strcmp(argv[k], "--flash"))
            flash = argv[++k];
        else if (!strcmp(argv[k], "--settings"))
            settings_file = argv[++k];
        else if (!strcmp(argv[k], "--key"))
            key_file = argv[++k];
        else if (!strcmp(argv[k], "--card"))
            card = argv[++k];
        else if (!strcmp(argv[k], "--input"))
            input = argv[++k];
        else if (!strcmp(argv[k], "--midi"))
            midi = argv[++k];
        else
            return fprintf(stderr, "%s is no option\n", argv[k]), 2;
    if (!key_file == !open_to_all)
        return fprintf(stderr, "say --key FILE, or --open for a trial on a network that is one's own\n"), 2;
    if (input && input_of(input) < 0)
        return fprintf(stderr, "unsupported input: %s\n", input), 2;
    if ((card && !device_named(card)) || (midi && !device_named(midi)))
        return fprintf(stderr, "a card or a MIDI device is named as ALSA names it: hw:NAME\n"), 2;
    if (key_file && hr_key_read(key_file, key))
        return fprintf(stderr, "%s is no key: 64 hexadecimal digits\n", key_file), 1;
    keyed = !!key_file;
    if (flash && hr_pedal_flash(flash))
        return fprintf(stderr, "%s cannot be the pedal's flash: %s\n", flash, strerror(errno)), 1;
    if (mode < 0 ? hr_pedal_switch_on(argv[1]) : hr_pedal_start(argv[1], mode))
        return fprintf(stderr, "the pedal does not start: %s\n", hr_pedal_fault()), 1;
    image = argv[1];
    start_mode = mode;
    if (flash) {                                        /* line 2's flash beside line 1's: "-2" before ".bin", or behind the name */
        size_t length = strlen(flash), stem = length > 4 && !strcmp(flash + length - 4, ".bin") ? length - 4 : length;
        if (snprintf(flash_1, sizeof flash_1, "%s", flash) >= (int)sizeof flash_1)
            flash_1[0] = 0;
        if (snprintf(flash_2, sizeof flash_2, "%.*s-2%s", (int)stem, flash, flash + stem) >= (int)sizeof flash_2)
            flash_2[0] = 0;
    }
    for (k = 0; k < VISITORS; ++k)
        visitors[k].fd = -1;
    memset(&where, 0, sizeof where);
    where.sin_family = AF_INET;
    where.sin_port = htons((uint16_t)port);
    where.sin_addr.s_addr = htonl(INADDR_ANY);
    if (bind_to && inet_pton(AF_INET, bind_to, &where.sin_addr) != 1)
        return fprintf(stderr, "%s is no address\n", bind_to), 2;
    bound = where;
    if (web_port < 0)
        web_port = port + 1;
    for (k = 0; k < LANES; ++k) {                       /* line 2's ports behind line 1's two; without a web port none for either */
        lanes[k].listener = lanes[k].web_listener = -1;
        lanes[k].port = port + 2 * k;
        lanes[k].web_port = web_port > 0 ? web_port + 2 * k : 0;
        lanes[k].pedal[0] = k;                          /* copy 0 is the line's own pedal */
        lanes[k].copies = lanes[k].made = 1;
        lanes[k].voice[0].lane = &lanes[k];
        lanes[k].voice[0].fresh = 1;
    }
    lanes[0].started = 1;
    if (lane_listen(0))
        return fprintf(stderr, "port %d cannot be listened on: %s\n", port, strerror(errno)), 1;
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
    links_clear();
    settings_read();                                    /* what was kept, then what this run is told */
    if (card)
        strcpy(card_name, card);
    if (mute)
        sound = SOUND_MUTE;
    if (input)
        input_mode = input_of(input);
    if (input_mode == INPUT_STEREO)
        solo = 1;
    if (solo == 2)
        lanes_on = 2;
    if (midi)
        strcpy(midi_name, midi);
    if (lanes_on > 1) {                                 /* line 2 as it was kept: its pedal starts before the card does */
        lanes_on = 1;
        lanes_apply(2);
        if (lanes_says[0])
            fprintf(stderr, "hr_service: %s\n", lanes_says);
    }
    if (copies_kept[0] > 1 && copies_apply(0, copies_kept[0]))   /* line 1's chain as long as it was kept */
        fprintf(stderr, "hr_service: %s\n", copies_says);
    for (k = 0; k < LANES; ++k)                         /* MIDI's settings given to the copies of a line that has more than one */
        if (lanes[k].copies > 1 && (k == 0 || lanes_on > 1))
            midi_remap(k);
#ifdef HR_ALSA
    {                                                   /* a place before other programs, and the memory held: asked for once, for any card that comes */
        struct sched_param real_time = { .sched_priority = 70 };
        int held = !mlockall(MCL_CURRENT | MCL_FUTURE);
        real_time_place = !sched_setscheduler(0, SCHED_FIFO, &real_time);
        if (!held)
            fprintf(stderr, "the memory is not held in place (no right to): a block may come late when it is fetched\n");
        if (!real_time_place)
            fprintf(stderr, "no real-time scheduler (no right to): other programs can hold a block up\n");
    }
#endif
    hr_pedal_between(block_between, 0);
    errand_begin();
    clock_begin(real_time_place);
    hr_pedal_slice(slice, 0);
#ifdef HR_ALSA
    snd_lib_error_set_handler(alsa_quiet);
#endif
    sound_apply();                                      /* the card starts when everything else is ready: its first blocks are not kept waiting */
    card_due = now_ns() + CARD_AGAIN_NS;
#ifndef HR_ALSA
    (void)card_due;                                     /* without ALSA there is no card to try again */
#endif
    midi_apply();
    printf("hr_service: the pedal's console on port %d (%s), %s%.0d; sound %s%s%s%s%s; MIDI in %s%s%s; %s\n", port, keyed ? "with its key" : "open to all",
           mode < 0 ? "switched on as a pedal is" : "mode ", mode < 0 ? 0 : mode, SOUND_WORD[sound], playing() ? " with " : "", playing() ? card_name : "",
           !playing() ? ", but no card yet: " : "", !playing() ? sound_says : "",
           midi_name, midi_says[0] ? ", but: " : "", midi_says,
           lanes_on > 1 ? (split ? "two lines, line 2 on the next port, line 1 to the left output and line 2 to the right" : "two lines, line 2 on the next port, added") : "one line");
    fflush(stdout);
    due = now_ns();
    while (!stop && !lanes_fault()) {
        if (playing()) {
            a_block();                                  /* waits for the card's next block */
            serve(0);
            due = now_ns();
        } else {                                        /* no card: blocks of silence at the pace of real ones */
            long long wait = due - now_ns();
            if (wait <= 0) {
                if (wait < -(long long)FAR_BEHIND * BLOCK_NS) {
                    due = now_ns();                     /* a long line was done: the blocks it took are not made up for */
                    ++skipping;
                }
                a_block();
                due += BLOCK_NS;
            } else
                serve(wait);
        }
        midi_turn();
        if (now_ns() >= turn_due) {                     /* each pedal's control, every 10 ms: what it says goes to its editor */
            turn_due = now_ns() + TURN_NS;
            doing = "the control's turn";
            for (k = 0; k < lanes_on; ++k) {
                int c;
                for (c = 0; c < lanes[k].copies; ++c) {
                    int was = hr_pedal_use(lanes[k].pedal[c]);
                    if (c)
                        hr_pedal_turn(lanes[k].editor ? copy_said : 0, &lanes[k].voice[c]);
                    else
                        hr_pedal_turn(lanes[k].editor ? to_editor : 0, &lanes[k]);
                    hr_pedal_use(was);
                }
            }
            doing = "";
        }
        voice_turn();
        midi_turn_copies();
        errands();
#ifdef HR_ALSA
        if (!playing() && now_ns() >= card_due) {      /* no card in use: tried again, so that one that comes or comes back plays */
            card_due = now_ns() + CARD_AGAIN_NS;
            sound_apply();
            if (playing()) {
                printf("hr_service: the sound card %s is in use\n", card_name);
                fflush(stdout);
            }
        }
#endif
    }
    if (lanes_fault())
        fprintf(stderr, "the pedal's code stopped: %s\n", lanes_fault());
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
           "%lu longer than a block lasts; the card began again %lu times (in the lines:%s); %d times far behind the blocks' pace; %lu bytes of MIDI came in\n", lines,
           longest_line[0] ? longest_line : "none", longest_line_us, refused, blocks, longest_us, late, again, broke_in[0] ? broke_in : " none", skipping, midi_bytes);
#ifdef HR_ALSA
    card_end();
#endif
    return lanes_fault() ? 1 : 0;
}
