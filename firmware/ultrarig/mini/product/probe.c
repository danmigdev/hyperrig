/* A trial build that measures, for the memory map of 1.3.0 (HYPERRIG_PROBE, tools/build_hyperrig_mini_image.py and
 * tools/build_mini_bt_image.py with HYPERRIG_PROBE=1 in the environment). Never in a release: without the define this file
 * holds nothing. The console word PROBE:
 * - PROBE A5: the runs of 0xA5 words, 64 bytes or longer, from the start of the BSS to the end of the heap. The base fills
 *   the stack of each task it creates with 0xA5, and a stack grows down, so the run at the bottom of a task's stack is what
 *   it has never used; tools/check_mini_task_heap.py says which task's stack starts where.
 * - PROBE CRAM LOOK: the words of the upper part of the data cache that the start-up frees as RAM, 0x01F2E000-0x01F2EFFF,
 *   that are not zero, read only.
 * - PROBE CRAM FILL: a pattern written over those words and read back.
 * - PROBE CRAM CHECK: the pattern read again (after sound, flash reads, a flash write).
 * - PROBE CRAM OTHER (after PROBE LOAD, with a preset that has no capture): the first core writes the pattern, the second
 *   core's counting task reads it and writes it inverted, the first core reads that.
 * - PROBE POOL: what the application sized the effects' pool from when it made it (main_task: the free heap, its largest
 *   block, the reserve it kept, the pool's size, the 16 KB it holds meanwhile).
 * - PROBE RESTART: the pedal restarts into the application, as after the power was off (no update request).
 * - PROBE LOAD: starts, once, a task on each core at the idle tasks' priority that only counts, and says the
 *   two counts: how fast they rise against a quiet pedal's is the share of each core that nothing else takes. They run
 *   until the pedal restarts.
 * - PROBE SPEED (after PROBE LOAD, with a preset that has no capture): the ticks each core takes to read 1,024 words of
 *   the cache RAM, of the BSS and of the flash, twice each.
 * - PROBE MUSIC [CLEAR] (the firmware with Bluetooth audio): how long a frame's decoding and a half block's mixing take
 *   (firmware/mini_bt_audio/audio_owner.c), the decodings by how long they took (one frame in sixteen with the core's
 *   interrupts off), the decoding's steps (firmware/ultrarig/bt/music_core.c), the last jobs' rhythm and the mixer's
 *   underruns and queue; with CLEAR the times start again.
 * - PROBE WORKER: puts a timing watch in the second-core worker's idle hook, once, and says its counts: calls, the sum of
 *   the times between them, the shortest and the longest.
 * For the changes of preset, scene, capture and cab, and for the saves (the firmware with Bluetooth audio, whose tree has
 * the hooks: firmware/ultrarig/bt/ram, under HYPERRIG_PROBE). Times are ticks of the counter at 0x10704, a sixth of the
 * clock; a block is 128 samples.
 * - PROBE GAP ARM | STOP | DUMP <from>, and PROBE GAP: a record for each block of sound, 512 of them round and round in the
 *   upper part of the cache RAM: the peak of the block that leaves the output stage, the peak of the block the input gave,
 *   what was asked of the sound task then (pause, the output's gate, the hold, the capture's own gate), how late the block
 *   was, the frames of underrun and what waited in the output ring. Armed, it stops by itself 448 blocks after the first
 *   block with one of those asked, or one that came more than two periods late.
 * - PROBE IRQ [CLEAR]: the times between two entries of the sound's interrupt, by length, and the longest.
 * - PROBE FLASH [CLEAR]: the flash transactions by length (interrupts are masked on both cores and the other core is
 *   stopped for as long), the longest, and what the storage was doing in the last long ones.
 * - PROBE RING [CLEAR]: the frames that wait in the output ring when a block is made, the time from the input's block to
 *   that moment, and from both the latency between the two DMA lanes.
 * - PROBE LAT [rounds]: with a cable from the output to the input, a pulse in a silent output and the place where the
 *   input gives it back: the latency in samples. PROBE LAT INT [rounds]: the pulse in place of the input, found where the
 *   output stage writes: what the chain adds. Both take the sound away for half a second, and INT is heard.
 * HyperRig code. Nothing here is a hardware test by itself: it reports what the pedal holds. */
#include <stdint.h>

typedef int hyperrig_probe_file;                     /* a translation unit is never empty */

#ifdef HYPERRIG_PROBE
extern void bond_records_and_prints_print_b(const char *format, ...);
extern uint8_t ultrarig_bss_start[], ultrarig_heap_end[];
extern void L0203feb8(unsigned turns);                    /* waits, ten milliseconds a turn */
void hyperrig_restart_with(const uint32_t *request);      /* restart.S; does not come back */

uint32_t hyperrig_probe_pool[5];                          /* main_task writes them: free, largest, reserve, pool, the 16 KB */
/* The application's task creation (the task's parameter is 0): a name that begins "#C0" or "#C1" keeps the task on that core. */
extern int L0203fd12(void (*entry)(void *), unsigned priority, unsigned stack_words, int queue_bytes, const char *name);
static volatile uint32_t spins[2];
static int spinning, spin_made[2];

static void spin0(void *unused)
{
    (void)unused;
    for (;;)
        ++spins[0];
}

/* PROBE CRAM OTHER: the counting task of the second core reads the pattern that the first core wrote over the upper part
 * of the cache RAM, then writes the pattern inverted for the first core to read: whether the two cores see the same
 * memory there. */
static volatile uint32_t other_ask, other_bad, other_core;
static uint32_t pattern(uint32_t address);
enum { OTHER_FROM = 0x01F2E000u, OTHER_TO = 0x01F2F000u };

/* PROBE SPEED: the ticks each core takes to add up 1,024 words of the cache RAM, of the BSS and of the flash, twice each
 * (the second time the flash's words may be in the data cache), with the loop itself in RAM. */
static volatile uint32_t speed_ask, speed_took[2][6];

__attribute__((section(".ram_text"), noinline)) static uint32_t add_up(const volatile uint32_t *from, unsigned words)
{
    uint32_t sum = 0;
    for (unsigned i = 0; i < words; ++i)
        sum += from[i];
    return sum;
}

__attribute__((section(".ram_text"), noinline)) static void speeds(volatile uint32_t *took)
{
    for (unsigned i = 0; i < 3; ++i) {
        const volatile uint32_t *from = (const volatile uint32_t *)(i == 0 ? (uintptr_t)0x01F2E000u : i == 1 ?
                                                                    ((uintptr_t)ultrarig_bss_start + 3u) & ~(uintptr_t)3u :
                                                                    (uintptr_t)0x02001000u);
        for (unsigned pass = 0; pass < 2; ++pass) {
            uint32_t at = *(volatile uint32_t *)0x10704u;
            (void)add_up(from, 1024);
            took[2u * i + pass] = *(volatile uint32_t *)0x10704u - at;
        }
    }
}

static void spin1(void *unused)
{
    (void)unused;
    for (;;) {
        ++spins[1];
        if (speed_ask == 1) {
            void (*volatile run)(volatile uint32_t *) = speeds;      /* in RAM: out of a direct call's reach */
            run(speed_took[1]);
            speed_ask = 2;
        }
        if (other_ask == 1) {
            volatile uint32_t *word = (volatile uint32_t *)OTHER_FROM;
            uint32_t bad = 0, core;
            __asm__ volatile("%0 = cnum" : "=r"(core) :: "memory");
            for (unsigned i = 0; i < (OTHER_TO - OTHER_FROM) / 4u; ++i) {
                if (word[i] != pattern(OTHER_FROM + 4u * i))
                    ++bad;
                word[i] = ~pattern(OTHER_FROM + 4u * i);
            }
            other_bad = bad;
            other_core = core;
            other_ask = 2;
        }
    }
}

/* The capture engine's worker on the second core polls for its jobs, and calls the function at L01c340c0 every 1,024 turns
 * in which it found none. With this in its place, which goes on to the one that was there, the time between
 * two calls is known: the shortest is 1,024 idle turns, and what a stretch takes beyond that is the worker's work. The
 * counter at 0x10704 is the one the engine times itself with (a sixth of the clock). */
#ifdef HYPERRIG_BT_AUDIO
uint32_t hr_audio_probe_time[8];                          /* firmware/mini_bt_audio/audio_owner.c and audio_handoff.c write them */
uint32_t hr_audio_probe_hist[12];                         /* audio_owner.c: the decodings by how long they took */
uint32_t hr_audio_probe_pcm[4];                           /* audio_handoff.c: the mixer's counts at the last half block */
uint32_t hr_audio_probe_gap[3];                           /* audio_owner.c: the longest time between two packets, and how many were long */
/* The fewest frames the mixer had queued while it played, and 1 (0: none yet); the half blocks mixed while a stream was on
 * and the mixer did not play; the longest time between two runs of the owner's timer work; how often the output's hook
 * had to be put back (audio_handoff.c, audio_owner.c, audio_output_hook.c); when the timer work last ran. */
uint32_t hr_audio_probe_more[5];
#endif
extern void (*L01c340c0)(void);
static void (*watch_next)(void);
static volatile uint32_t watch_calls, watch_least, watch_most, watch_sum, watch_last;

__attribute__((section(".ram_text"))) static void watch(void)
{
    uint32_t now = *(volatile uint32_t *)0x10704u, took = now - watch_last;
    watch_last = now;
    if (watch_calls++) {
        if (took < watch_least)
            watch_least = took;
        if (took > watch_most)
            watch_most = took;
        watch_sum += took;
    }
    watch_next();
}

/* The pattern goes over the upper part only: the firmware with Bluetooth audio keeps its music buffers in the lower part
 * (firmware/ultrarig/bt/app.ld, .cram, which ends below 0x01F2E000). */
enum { CRAM_FROM = 0x01F2E000u, CRAM_TO = 0x01F2F000u, RUN_WORDS = 16, MOST_LINES = 64 };

static int same_word(const char *a, const char *b)
{
    while (*b && *a == *b)
        ++a, ++b;
    return !*b && (*a == 0 || *a == ' ');
}

static const char *after(const char *rest)
{
    while (*rest && *rest != ' ')
        ++rest;
    while (*rest == ' ')
        ++rest;
    return rest;
}

static uint32_t pattern(uint32_t address)
{
    return (address * 2654435761u) ^ 0x5A5AC3C3u;
}

#ifdef HYPERRIG_BT_AUDIO
/* A change as the sound task, the interrupt and the flash layer see it. The hooks are in RAM, as the code that calls them
 * is (firmware/ultrarig/bt/ram: the audio task at the start and at the end of a block, the sound's interrupt at its entry,
 * the flash layer where a transaction begins and ends). They call nothing outside the RAM, divide nothing and read no
 * constant, because two of them run while the flash cannot be read. What they need of the clock, the console word works
 * out before they count (edges). */
#define RAMCODE __attribute__((section(".ram_text"), noinline))
#define NOW() (*(volatile uint32_t *)0x10704u)
#define STATE(at) (*(volatile uint32_t *)(void *)(L01c26890 + (at)))
enum { STROKE = 18, ASKED = 20, PAUSED = 21, DOING = 22, GATE_ASKED = 34, GATE_APPLIED = 35, ACTIVITIES = 391 };  /* bytes of the application's state */
enum { MODE = 280, HOLD = 328, IN_READ = 384, STARTED = 524, OUT_PLACE = 532, OUT_READ = 536, OUT_WRITE = 540, STAMPS = 1764,
       BLOCKS = 4084, OVERRUN = 4088, UNDERRUN = 4092, FULL = 4096 };                                           /* words of it */
enum { SETTING_MHZ = 44 };
enum { BLOCK = 128, RECORDS = 512, AFTER = 448, LATE_SHIFT = 13, LEAST = 0x7fffffff };
enum { G_OFF, G_ARMED, G_TRIGGERED, G_STOPPED };          /* the trace */
enum { F_ASKED = 1, F_PAUSED = 2, F_GATE_ASKED = 4, F_GATE = 8, F_HOLD = 16, F_SWAP = 32, F_ENGINE = 64, F_STARTED = 128,
       F_TRIGGER = F_ASKED | F_GATE_ASKED | F_HOLD | F_SWAP };
enum { L_OFF, L_CABLE, L_INTERNAL };                      /* the latency's rounds */
enum { ROUND_BLOCKS = 13, ROUNDS = 16, ROUNDS_MOST = 32, PULSE_OUT = 1 << 22, PULSE_IN = 1 << 28, FOUND_IN = 1 << 24, FOUND_OUT = 1 << 15 };

extern uint8_t L01c26890[], L01c1f180[];                  /* the application's state and its settings */
extern int32_t L01c224a8[], L01c22ca8[];                  /* the output ring, left and right: four blocks of 128, 24 bits in 32 */
extern volatile uint8_t hyperrig_gate;                    /* swap.c: the capture's own gate */

/* A block in the trace. out: the peak of what the output stage wrote, by 256; in: the peak of what the input gave, by 32,768;
 * late: the time since the block before, by 8,192 ticks; under: frames the output wrote as zeros since the block before;
 * waiting: frames in the output ring before this block, by 2. */
struct record {
    uint16_t out, in;
    uint8_t flags, late, under, waiting;
};
#define TRACE ((struct record *)CRAM_FROM)
_Static_assert(sizeof(struct record) == 8 && RECORDS * sizeof(struct record) == CRAM_TO - CRAM_FROM, "the trace is the upper part of the cache RAM");

static struct {
    volatile uint8_t gap, counting;                       /* G_*; the edges below are set: the hooks count */
    uint8_t late_edge, was_started;                       /* two periods in a record's units; the output had started at the block before */
    uint16_t head, count, left;                           /* where the next record goes; how many there are; blocks to go after the trigger */
    uint32_t total, trigger;                              /* records since it was armed; that count at the trigger, and 1 */
    uint32_t block_at, under_at, blocks, in_peak;         /* when the block before ended, the underruns then; blocks since the start; this block's input */
    uint32_t ring_n, ring_starts, fill_least, fill_most, fill_sum, made_least, made_most, made_sum;   /* fill: frames and 128; made_sum: by 64 ticks */
    uint32_t under_from, full_from, over_from;
    uint32_t irq_last, irq_n, irq_most, irq_at, irq_edge[6], irq_class[7];
    uint32_t flash_from, flash_n, flash_sum, flash_most, flash_edge[10], flash_class[11], flash_long[16];
    uint8_t flash_doing[16], flash_at;
    uint32_t mhz, period, per_ms;                         /* the clock the edges were set for */
} pv;

static struct {
    volatile uint8_t mode;
    uint8_t rounds, round, found, place, left;            /* left: blocks of this round to go, 0 before its pulse */
    uint16_t best_place, best_block;
    uint32_t best, pulse_block, level;
    int16_t delay[ROUNDS_MOST];                           /* samples; -1 when the pulse was not found */
} lat;

RAMCODE static uint32_t peak_of(const int32_t *x, unsigned *where)
{
    uint32_t most = 0;
    unsigned at = 0;
    for (unsigned i = 0; i < BLOCK; ++i) {
        int32_t v = x[i];
        uint32_t a = v < 0 ? 0u - (uint32_t)v : (uint32_t)v;
        if (a > most)
            most = a, at = i;
    }
    *where = at;
    return most;
}

RAMCODE static void round_done(unsigned mode)
{
    int found = lat.best >= (mode == L_CABLE ? (uint32_t)FOUND_IN : (uint32_t)FOUND_OUT);
    lat.delay[lat.round] = found ? (int16_t)(lat.best_block * BLOCK + lat.best_place - lat.place) : -1;
    if (found) {
        ++lat.found;
        if (lat.best > lat.level)
            lat.level = lat.best;
    }
    if (++lat.round >= lat.rounds)
        lat.mode = L_OFF;
}

/* The start of a block, before a stroke of INJ takes the input's place: in is the block of the input ring. */
RAMCODE void hyperrig_probe_input(int32_t *in)
{
    unsigned mode = lat.mode, where = 0;
    uint32_t peak;
    if (!mode && pv.gap != G_ARMED && pv.gap != G_TRIGGERED)
        return;
    peak = peak_of(in, &where);
    pv.in_peak = peak;
    if (mode == L_CABLE && lat.left && peak > lat.best) {
        lat.best = peak;
        lat.best_block = (uint16_t)(pv.blocks - lat.pulse_block);
        lat.best_place = (uint16_t)where;
    }
    if (mode == L_INTERNAL) {                             /* silence in place of the input, and the pulse in it */
        for (unsigned i = 0; i < BLOCK; ++i)
            in[i] = 0;
        if (!lat.left) {
            lat.place = (uint8_t)(lat.round * 37u & (BLOCK - 1u));
            in[lat.place] = PULSE_IN;
            lat.pulse_block = pv.blocks;
            lat.best = 0;
            lat.left = ROUND_BLOCKS;
        }
    }
}

/* The end of a block: it is in the output ring, the gate and every fade applied, and the ring's write place has not moved yet. */
RAMCODE void hyperrig_probe_block(void)
{
    uint32_t now = NOW(), write = STATE(OUT_WRITE), read, place, waiting;
    int32_t *out = L01c224a8 + BLOCK * (write & 3u);
    unsigned mode = lat.mode, where = 0, started = STATE(STARTED) != 0;
    do {
        read = STATE(OUT_READ);
        place = STATE(OUT_PLACE);
    } while (read != STATE(OUT_READ));
    waiting = (write - read) * BLOCK - place + BLOCK;     /* frames before this block, and 128: never below zero */
    if (pv.counting) {
        if (started && !pv.was_started)
            ++pv.ring_starts;
        if (started) {
            uint32_t made = now - STATE(STAMPS + 4u * (STATE(IN_READ) & 3u));
            ++pv.ring_n;
            pv.fill_sum += waiting;
            if (waiting < pv.fill_least)
                pv.fill_least = waiting;
            if (waiting > pv.fill_most)
                pv.fill_most = waiting;
            pv.made_sum += made >> 6;
            if (made < pv.made_least)
                pv.made_least = made;
            if (made > pv.made_most)
                pv.made_most = made;
        }
    }
    pv.was_started = (uint8_t)started;
    if (mode == L_CABLE) {                                /* silence at the output, and the pulse in it */
        int32_t *right = L01c22ca8 + BLOCK * (write & 3u);
        for (unsigned i = 0; i < BLOCK; ++i)
            out[i] = right[i] = 0;
        if (!lat.left) {
            lat.place = (uint8_t)(lat.round * 37u & (BLOCK - 1u));
            out[lat.place] = right[lat.place] = PULSE_OUT;
            lat.pulse_block = pv.blocks;
            lat.best = 0;
            lat.left = ROUND_BLOCKS;
        } else if (!--lat.left)
            round_done(mode);
    } else if (mode == L_INTERNAL && lat.left) {
        uint32_t peak = peak_of(out, &where);
        if (peak > lat.best) {
            lat.best = peak;
            lat.best_block = (uint16_t)(pv.blocks - lat.pulse_block);
            lat.best_place = (uint16_t)where;
        }
        if (!--lat.left)
            round_done(mode);
    }
    if (pv.gap == G_ARMED || pv.gap == G_TRIGGERED) {
        struct record *r = TRACE + pv.head;
        uint32_t peak = peak_of(out, &where) >> 8, in = pv.in_peak >> 15, late = (now - pv.block_at) >> LATE_SHIFT;
        uint32_t under = STATE(UNDERRUN), lost = under - pv.under_at, before = (waiting - BLOCK) >> 1;
        unsigned flags = (L01c26890[ASKED] ? F_ASKED : 0) | (L01c26890[PAUSED] ? F_PAUSED : 0) | (L01c26890[GATE_ASKED] ? F_GATE_ASKED : 0)
            | (L01c26890[GATE_APPLIED] ? F_GATE : 0) | (STATE(HOLD) ? F_HOLD : 0) | (hyperrig_gate ? F_SWAP : 0)
            | (STATE(MODE) == 2 ? F_ENGINE : 0) | (started ? F_STARTED : 0);
        r->out = (uint16_t)(peak > 0xffffu ? 0xffffu : peak);
        r->in = (uint16_t)(in > 0xffffu ? 0xffffu : in);
        r->flags = (uint8_t)flags;
        r->late = (uint8_t)(late > 255u ? 255u : late);
        r->under = (uint8_t)(lost > 255u ? 255u : lost);
        r->waiting = (uint8_t)(waiting < BLOCK ? 0u : before > 255u ? 255u : before);
        pv.under_at = under;
        pv.head = (uint16_t)((pv.head + 1u) & (RECORDS - 1u));
        if (pv.count < RECORDS)
            ++pv.count;
        if (pv.gap == G_ARMED && ((flags & F_TRIGGER) || late > pv.late_edge)) {
            pv.trigger = pv.total + 1u;
            pv.left = AFTER;
            pv.gap = G_TRIGGERED;
        }
        ++pv.total;
        if (pv.gap == G_TRIGGERED && !--pv.left)
            pv.gap = G_STOPPED;
    }
    pv.block_at = now;
    ++pv.blocks;
}

/* The entry of the sound's interrupt, which comes every 64 frames: now is the clock it has just read. */
RAMCODE void hyperrig_probe_irq(uint32_t now)
{
    uint32_t took = now - pv.irq_last;
    unsigned k = 0;
    pv.irq_last = now;
    if (!pv.counting || !pv.irq_n++)                      /* the first one has nothing before it */
        return;
    while (k < 6 && took > pv.irq_edge[k])
        ++k;
    ++pv.irq_class[k];
    if (took > pv.irq_most) {
        pv.irq_most = took;
        pv.irq_at = STATE(BLOCKS);
    }
}

/* A flash transaction: from where interrupts are masked and the other core is stopped, to just before both come back. */
RAMCODE void hyperrig_probe_flash_in(void)
{
    pv.flash_from = NOW();
}

RAMCODE void hyperrig_probe_flash_out(void)
{
    uint32_t took = NOW() - pv.flash_from;
    unsigned k = 0;
    if (!pv.counting)
        return;
    while (k < 10 && took >= pv.flash_edge[k])
        ++k;
    ++pv.flash_class[k];
    ++pv.flash_n;
    pv.flash_sum += took;
    if (took > pv.flash_most)
        pv.flash_most = took;
    if (k >= 3) {                                         /* 1.5 ms or more: longer than the time between two interrupts of the sound */
        unsigned at = pv.flash_at++ & 15u, depth = L01c26890[DOING];
        pv.flash_long[at] = took;
        pv.flash_doing[at] = (uint8_t)(depth && depth <= 4u ? L01c26890[ACTIVITIES + depth] : 0u);
    }
}

static void ring_clear(void)
{
    pv.ring_n = pv.ring_starts = pv.fill_most = pv.fill_sum = pv.made_most = pv.made_sum = 0;
    pv.fill_least = pv.made_least = LEAST;
    pv.under_from = STATE(UNDERRUN);
    pv.full_from = STATE(FULL);
    pv.over_from = STATE(OVERRUN);
}

/* The lengths the hooks compare with, for the clock the pedal runs at. The first time, and after the clock has changed, the
 * counts start anew. */
static void edges(void)
{
    uint32_t mhz = *(volatile uint32_t *)(void *)(L01c1f180 + SETTING_MHZ), second = mhz * 1000000u / 6u, half;
    static const uint8_t halves[9] = { 1, 2, 3, 4, 8, 16, 32, 64, 128 };
    if (pv.counting && mhz == pv.mhz)
        return;
    pv.counting = 0;
    pv.mhz = mhz;
    pv.per_ms = second / 1000u;
    pv.period = second * 4u / 48077u * 32u;               /* a block: 128 samples at 48,077 Hz */
    half = pv.period / 2u;
    pv.irq_edge[0] = half + half / 4u;
    for (unsigned k = 1; k < 6; ++k)
        pv.irq_edge[k] = half << k;
    for (unsigned k = 0; k < 9; ++k)                      /* 0.5, 1, 1.5, 2, 4 ... 64 ms */
        pv.flash_edge[k] = pv.per_ms * halves[k] / 2u;
    pv.flash_edge[9] = pv.per_ms * 128u;
    pv.late_edge = (uint8_t)(2u * pv.period >> LATE_SHIFT);
    pv.irq_n = pv.irq_most = pv.irq_at = pv.flash_n = pv.flash_sum = pv.flash_most = pv.flash_at = 0;
    for (unsigned k = 0; k < 7; ++k)
        pv.irq_class[k] = 0;
    for (unsigned k = 0; k < 11; ++k)
        pv.flash_class[k] = 0;
    for (unsigned k = 0; k < 16; ++k)
        pv.flash_long[k] = pv.flash_doing[k] = 0;
    ring_clear();
    pv.counting = 1;
}

static const char *number(const char *p, unsigned *n)
{
    *n = 0;
    while (*p >= '0' && *p <= '9')
        *n = *n * 10u + (unsigned)(*p++ - '0');
    return p;
}

/* The records from the oldest: where the trigger is among them (-1: none), and what they add up to. */
static void gap_say(void)
{
    unsigned count = pv.count, first = (pv.head - count) & (RECORDS - 1u), before, i;
    unsigned gate = 0, zero = 0, low = 0, paused = 0, held = 0, swapped = 0, late = 0, under = 0, in_low = 0;
    int trigger = pv.trigger ? (int)(pv.trigger - 1u - (pv.total - count)) : -1, low_first = -1, low_last = -1;
    uint32_t out_sum = 0, in_sum = 0, out_edge, in_edge;
    before = trigger > 0 ? (unsigned)trigger : count;
    for (i = 0; i < before; ++i) {
        const struct record *r = TRACE + ((first + i) & (RECORDS - 1u));
        out_sum += r->out;
        in_sum += r->in;
    }
    out_edge = before ? out_sum / before / 32u : 0;
    in_edge = before ? in_sum / before / 32u : 0;
    for (i = 0; i < count; ++i) {
        const struct record *r = TRACE + ((first + i) & (RECORDS - 1u));
        gate += (r->flags & F_GATE) != 0;
        zero += !r->out && (r->flags & F_STARTED);
        paused += (r->flags & F_PAUSED) != 0;
        held += (r->flags & F_HOLD) != 0;
        swapped += (r->flags & F_SWAP) != 0;
        under += r->under;
        in_low += (uint32_t)r->in < in_edge;
        if (r->late > late)
            late = r->late;
        if ((uint32_t)r->out < out_edge) {
            ++low;
            if (low_first < 0)
                low_first = (int)i;
            low_last = (int)i;
        }
    }
    bond_records_and_prints_print_b("GAP state=%u blocks=%u trig=%d gate=%u zero=%u low=%u first=%d last=%d\n", (unsigned)pv.gap, count,
                                    trigger, gate, zero, low, low_first, low_last);
    bond_records_and_prints_print_b("GAP pause=%u hold=%u swap=%u late=%u under=%u in_low=%u mean=%u/%u\n", paused, held, swapped, late,
                                    under, in_low, before ? (unsigned)(out_sum / before) : 0u, before ? (unsigned)(in_sum / before) : 0u);
    bond_records_and_prints_print_b("GAP unit=%u period=%u mhz=%u\n", 1u << LATE_SHIFT, (unsigned)pv.period, (unsigned)pv.mhz);
}

static int tracing(void)
{
    return pv.gap == G_ARMED || pv.gap == G_TRIGGERED;
}

static int gap_word(const char *how)
{
    edges();
    if (same_word(how, "ARM")) {
        pv.gap = G_OFF;
        pv.head = pv.count = pv.left = 0;
        pv.total = pv.trigger = 0;
        pv.under_at = STATE(UNDERRUN);
        pv.gap = G_ARMED;
        bond_records_and_prints_print_b("GAP armed\n");
        return 1;
    }
    if (same_word(how, "STOP")) {
        if (tracing())
            pv.gap = G_STOPPED;
    } else if (same_word(how, "DUMP")) {
        unsigned from, count = pv.count, first = (pv.head - count) & (RECORDS - 1u), line;
        char text[129];
        number(after(how), &from);
        if (tracing()) {
            bond_records_and_prints_print_b("ERR PROBE GAP STOP first\n");
            return 1;
        }
        for (line = 0; line < 16u && from < count; ++line) {
            unsigned n = 0, at = from;
            for (; from < count && from < at + 8u; ++from) {
                const uint8_t *b = (const uint8_t *)(const void *)(TRACE + ((first + from) & (RECORDS - 1u)));
                for (unsigned k = 0; k < sizeof(struct record); ++k) {
                    text[n++] = "0123456789abcdef"[b[k] >> 4];
                    text[n++] = "0123456789abcdef"[b[k] & 15];
                }
            }
            text[n] = 0;
            bond_records_and_prints_print_b("GAP + %u %s\n", at, text);
        }
        bond_records_and_prints_print_b("GAP end blocks=%u trig=%d\n", count, pv.trigger ? (int)(pv.trigger - 1u - (pv.total - count)) : -1);
        return 1;
    } else if (*how)
        return 0;
    gap_say();
    return 1;
}

static void irq_word(int clear)
{
    const uint32_t *c = pv.irq_class;
    edges();
    if (clear) {
        pv.counting = 0;
        pv.irq_n = pv.irq_most = pv.irq_at = 0;
        for (unsigned k = 0; k < 7; ++k)
            pv.irq_class[k] = 0;
        pv.counting = 1;
    }
    bond_records_and_prints_print_b("IRQ n=%u le125=%u le2=%u le4=%u le8=%u le16=%u le32=%u more=%u\n", pv.irq_n ? (unsigned)pv.irq_n - 1u : 0u,
                                    (unsigned)c[0], (unsigned)c[1], (unsigned)c[2], (unsigned)c[3], (unsigned)c[4], (unsigned)c[5], (unsigned)c[6]);
    bond_records_and_prints_print_b("IRQ most=%u at=%u half=%u mhz=%u\n", (unsigned)pv.irq_most, (unsigned)pv.irq_at, (unsigned)pv.period / 2u,
                                    (unsigned)pv.mhz);
}

static void flash_word(int clear)
{
    const uint32_t *c = pv.flash_class;
    edges();
    if (clear) {
        pv.counting = 0;
        pv.flash_n = pv.flash_sum = pv.flash_most = pv.flash_at = 0;
        for (unsigned k = 0; k < 11; ++k)
            pv.flash_class[k] = 0;
        for (unsigned k = 0; k < 16; ++k)
            pv.flash_long[k] = pv.flash_doing[k] = 0;
        pv.counting = 1;
    }
    bond_records_and_prints_print_b("FLASH n=%u sum=%u most=%u ms=%u mhz=%u\n", (unsigned)pv.flash_n, (unsigned)pv.flash_sum, (unsigned)pv.flash_most,
                                    (unsigned)pv.per_ms, (unsigned)pv.mhz);
    bond_records_and_prints_print_b("FLASH c05=%u c1=%u c15=%u c2=%u c4=%u c8=%u\n", (unsigned)c[0], (unsigned)c[1], (unsigned)c[2], (unsigned)c[3],
                                    (unsigned)c[4], (unsigned)c[5]);
    bond_records_and_prints_print_b("FLASH c16=%u c32=%u c64=%u c128=%u more=%u\n", (unsigned)c[6], (unsigned)c[7], (unsigned)c[8], (unsigned)c[9],
                                    (unsigned)c[10]);
    for (unsigned k = 0, n = pv.flash_at < 16u ? pv.flash_at : 16u; k < n; ++k) {        /* the long ones, the oldest first */
        unsigned at = (pv.flash_at - n + k) & 15u;
        bond_records_and_prints_print_b("FLASH long %u doing=%u\n", (unsigned)pv.flash_long[at], (unsigned)pv.flash_doing[at]);
    }
}

static void ring_word(int clear)
{
    uint32_t n, fill, made;
    edges();
    if (clear) {
        pv.counting = 0;
        ring_clear();
        pv.counting = 1;
    }
    n = pv.ring_n;
    fill = n ? pv.fill_sum / n : BLOCK;
    made = n ? (pv.made_sum / n) << 6 : 0;
    bond_records_and_prints_print_b("RING n=%u fill=%d/%d/%d made=%u/%u/%u starts=%u\n", (unsigned)n, n ? (int)pv.fill_least - BLOCK : 0, (int)fill - BLOCK,
                                    (int)pv.fill_most - (n ? BLOCK : 0), n ? (unsigned)pv.made_least : 0u, (unsigned)made, (unsigned)pv.made_most,
                                    (unsigned)pv.ring_starts);
    /* from one DMA lane to the other: the block fills, is made, waits in the ring, and its half plays after the other one */
    bond_records_and_prints_print_b("RING und=%u full=%u ovr=%u period=%u latency=%d mhz=%u\n", (unsigned)(STATE(UNDERRUN) - pv.under_from),
                                    (unsigned)(STATE(FULL) - pv.full_from), (unsigned)(STATE(OVERRUN) - pv.over_from), (unsigned)pv.period,
                                    n && pv.period ? (int)(made * BLOCK / pv.period + fill + BLOCK / 2) : -1, (unsigned)pv.mhz);
}

static void lat_word(const char *how)
{
    unsigned internal = same_word(how, "INT"), rounds, turns = 0, i, n = 0;
    int16_t sorted[ROUNDS_MOST];
    number(internal ? after(how) : how, &rounds);
    if (!rounds)
        rounds = ROUNDS;
    if (rounds > ROUNDS_MOST)
        rounds = ROUNDS_MOST;
    if (internal && L01c26890[STROKE]) {
        bond_records_and_prints_print_b("ERR PROBE LAT INT while INJ plays\n");
        return;
    }
    edges();
    lat.mode = L_OFF;
    lat.rounds = (uint8_t)rounds;
    lat.round = lat.found = lat.left = 0;
    lat.level = 0;
    for (i = 0; i < ROUNDS_MOST; ++i)
        lat.delay[i] = -1;
    lat.mode = internal ? L_INTERNAL : L_CABLE;
    while (lat.mode && turns++ < 300u)                    /* a round is the pulse's block and 13 after it: 16 rounds are over in 0.6 s */
        L0203feb8(1);
    if (lat.mode) {                                       /* no blocks are made: the engine is not running */
        lat.mode = L_OFF;
        bond_records_and_prints_print_b("LAT none rounds=%u done=%u\n", rounds, (unsigned)lat.round);
        return;
    }
    for (i = 0; i < rounds; ++i) {                        /* those that were found, in order of length */
        int16_t v = lat.delay[i];
        unsigned k = n;
        if (v < 0)
            continue;
        for (; k && sorted[k - 1u] > v; --k)
            sorted[k] = sorted[k - 1u];
        sorted[k] = v;
        ++n;
    }
    bond_records_and_prints_print_b("LAT mode=%s rounds=%u found=%u least=%d most=%d median=%d level=%u\n", internal ? "int" : "cable", rounds, n,
                                    n ? sorted[0] : -1, n ? sorted[n - 1u] : -1, n ? sorted[n / 2u] : -1, (unsigned)lat.level);
    for (i = 0; i < rounds; i += 8u) {
        const int16_t *d = lat.delay + i;
        bond_records_and_prints_print_b("LAT + %u %d %d %d %d %d %d %d %d\n", i, d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7]);
    }
}
#endif

static void runs_of_a5(void)
{
    const volatile uint32_t *at = (const volatile uint32_t *)(((uintptr_t)ultrarig_bss_start + 3u) & ~3u);
    const volatile uint32_t *end = (const volatile uint32_t *)((uintptr_t)ultrarig_heap_end & ~3u);
    const volatile uint32_t *start = 0;
    unsigned lines = 0, runs = 0, words = 0;
    for (; at <= end; ++at) {
        int a5 = at < end && *at == 0xA5A5A5A5u;
        if (a5 && !start)
            start = at;
        if (!a5 && start) {
            unsigned n = (unsigned)(at - start);
            if (n >= RUN_WORDS) {
                ++runs;
                words += n;
                if (lines++ < MOST_LINES)
                    bond_records_and_prints_print_b("A5 %08x %u\n", (unsigned)(uintptr_t)start, n * 4u);
            }
            start = 0;
        }
    }
    bond_records_and_prints_print_b("A5 end runs=%u bytes=%u from=%08x to=%08x\n", runs, words * 4u,
                                    (unsigned)(uintptr_t)ultrarig_bss_start, (unsigned)(uintptr_t)ultrarig_heap_end);
}

static void cache_ram(const char *how)
{
    volatile uint32_t *word = (volatile uint32_t *)CRAM_FROM;
    unsigned total = (CRAM_TO - CRAM_FROM) / 4u, nonzero = 0, bad = 0;
    uint32_t first = 0, last = 0, first_bad = 0;
    if (same_word(how, "FILL"))
        for (unsigned i = 0; i < total; ++i)
            word[i] = pattern(CRAM_FROM + 4u * i);
    for (unsigned i = 0; i < total; ++i) {
        uint32_t v = word[i], a = CRAM_FROM + 4u * i;
        if (same_word(how, "LOOK")) {
            if (v) {
                if (!nonzero++)
                    first = a;
                last = a;
            }
        } else if (v != pattern(a)) {
            if (!bad++)
                first_bad = a;
        }
    }
    if (same_word(how, "LOOK"))
        bond_records_and_prints_print_b("CRAM look words=%u nonzero=%u first=%08x last=%08x\n", total, nonzero, first, last);
    else
        bond_records_and_prints_print_b("CRAM %s words=%u bad=%u first_bad=%08x\n", same_word(how, "FILL") ? "fill" : "check",
                                        total, bad, first_bad);
}

int hyperrig_probe_console(const char *rest)
{
    if (same_word(rest, "A5")) {
        runs_of_a5();
        return 1;
    }
    if (same_word(rest, "CRAM")) {
        const char *how = after(rest);
#ifdef HYPERRIG_BT_AUDIO                              /* the pattern and the trace of PROBE GAP are in the same memory */
        if (same_word(how, "FILL") || same_word(how, "OTHER")) {
            if (tracing()) {
                bond_records_and_prints_print_b("ERR PROBE GAP STOP first\n");
                return 1;
            }
            pv.gap = G_OFF;
            pv.count = 0;
        }
#endif
        if (same_word(how, "LOOK") || same_word(how, "FILL") || same_word(how, "CHECK")) {
            cache_ram(how);
            return 1;
        }
        if (same_word(how, "OTHER")) {
            volatile uint32_t *word = (volatile uint32_t *)OTHER_FROM;
            unsigned total = (OTHER_TO - OTHER_FROM) / 4u, bad = 0, turns = 0;
            if (!spinning) {
                bond_records_and_prints_print_b("ERR PROBE LOAD first, and a preset without a capture\n");
                return 1;
            }
            for (unsigned i = 0; i < total; ++i)
                word[i] = pattern(OTHER_FROM + 4u * i);
            other_ask = 1;
            while (other_ask != 2 && turns++ < 200)
                L0203feb8(1);
            for (unsigned i = 0; i < total; ++i)
                if (word[i] != ~pattern(OTHER_FROM + 4u * i))
                    ++bad;
            bond_records_and_prints_print_b("CRAM other done=%u core=%u words=%u its_bad=%u back_bad=%u\n",
                                            (unsigned)(other_ask == 2), (unsigned)other_core, total, (unsigned)other_bad, bad);
            other_ask = 0;
            return 1;
        }
    }
    if (same_word(rest, "POOL")) {
        bond_records_and_prints_print_b("POOL free=%u largest=%u reserve=%u pool=%u held=%08x\n", (unsigned)hyperrig_probe_pool[0],
                                        (unsigned)hyperrig_probe_pool[1], (unsigned)hyperrig_probe_pool[2],
                                        (unsigned)hyperrig_probe_pool[3], (unsigned)hyperrig_probe_pool[4]);
        return 1;
    }
    if (same_word(rest, "LOAD")) {
        if (!spinning) {
            spinning = 1;
            /* at the idle tasks' own priority, so that those still run (whatever they keep alive) and the counts share
             * the free time with them the same way in every state that is compared */
            spin_made[0] = L0203fd12(spin0, 0, 256, 0, "#C0hrspin0");
            spin_made[1] = L0203fd12(spin1, 0, 256, 0, "#C1hrspin1");
        }
        bond_records_and_prints_print_b("LOAD c0=%u c1=%u made=%d,%d\n", (unsigned)spins[0], (unsigned)spins[1], spin_made[0],
                                        spin_made[1]);
        return 1;
    }
    if (same_word(rest, "SPEED")) {
        unsigned turns = 0;
        if (!spinning) {
            bond_records_and_prints_print_b("ERR PROBE LOAD first, and a preset without a capture\n");
            return 1;
        }
        {
            void (*volatile run)(volatile uint32_t *) = speeds;
            run(speed_took[0]);
        }
        speed_ask = 1;
        while (speed_ask != 2 && turns++ < 200)
            L0203feb8(1);
        for (unsigned core = 0; core < 2; ++core)
            bond_records_and_prints_print_b("SPEED core=%u cram=%u/%u ram=%u/%u flash=%u/%u\n", core, (unsigned)speed_took[core][0],
                                            (unsigned)speed_took[core][1], (unsigned)speed_took[core][2],
                                            (unsigned)speed_took[core][3], (unsigned)speed_took[core][4],
                                            (unsigned)speed_took[core][5]);
        speed_ask = 0;
        return 1;
    }
    if (same_word(rest, "WORKER")) {
        if (L01c340c0 != watch) {
            watch_calls = watch_most = watch_sum = 0;
            watch_least = 0xFFFFFFFFu;
            watch_next = L01c340c0;
            L01c340c0 = watch;
        }
        bond_records_and_prints_print_b("WORKER calls=%u sum=%u least=%u most=%u\n", (unsigned)watch_calls, (unsigned)watch_sum,
                                        (unsigned)watch_least, (unsigned)watch_most);
        return 1;
    }
#ifdef HYPERRIG_BT_AUDIO
    if (same_word(rest, "GAP") && gap_word(after(rest)))
        return 1;
    if (same_word(rest, "IRQ") || same_word(rest, "FLASH") || same_word(rest, "RING")) {
        int clear = same_word(after(rest), "CLEAR");
        if (rest[0] == 'I')
            irq_word(clear);
        else if (rest[0] == 'F')
            flash_word(clear);
        else
            ring_word(clear);
        return 1;
    }
    if (same_word(rest, "LAT")) {
        lat_word(after(rest));
        return 1;
    }
    if (same_word(rest, "MUSIC")) {
        uint32_t *t = hr_audio_probe_time;
        bond_records_and_prints_print_b("MUSIC decode n=%u sum=%u least=%u most=%u mix n=%u sum=%u least=%u most=%u\n",
                                        (unsigned)t[0], (unsigned)t[1], (unsigned)t[2], (unsigned)t[3], (unsigned)t[4],
                                        (unsigned)t[5], (unsigned)t[6], (unsigned)t[7]);
        {
            extern unsigned hyperrig_music_counts[7];     /* firmware/ultrarig/bt/music_core.c */
            const unsigned *c = hyperrig_music_counts;
            bond_records_and_prints_print_b("MUSIC steps between=%u free=%u asleep=%u longest=%u held=%u sleeps=%u polls=%u\n", c[0], c[1],
                                            c[2], c[3], c[4], c[5], c[6]);
        }
        {
            extern unsigned hyperrig_music_times[5];      /* music_core.c: when the worker took its last jobs */
            const volatile unsigned *j = hyperrig_music_times;
            unsigned slot = j[4] & 1u, last = j[slot];
            bond_records_and_prints_print_b("MUSIC jobs gap=%u block=%u quiet=%u\n", last - j[slot ^ 1u], last - j[2u + slot],
                                            *(volatile unsigned *)0x10704u - last);
        }
        {
            const uint32_t *h = hr_audio_probe_hist;
            bond_records_and_prints_print_b("MUSIC took <12k=%u <16k=%u <24k=%u <48k=%u <96k=%u <192k=%u <384k=%u more=%u\n", (unsigned)h[0],
                                            (unsigned)h[1], (unsigned)h[2], (unsigned)h[3], (unsigned)h[4], (unsigned)h[5],
                                            (unsigned)h[6], (unsigned)h[7]);
            bond_records_and_prints_print_b("MUSIC irqoff <12k=%u <24k=%u <96k=%u more=%u\n", (unsigned)h[8], (unsigned)h[9],
                                            (unsigned)h[10], (unsigned)h[11]);
        }
        {
            extern const volatile unsigned hr_audio_owner_probe[];        /* the owner's words, by index (audio_owner.h) */
            const volatile unsigned *o = hr_audio_owner_probe;
            bond_records_and_prints_print_b("MUSIC out underruns=%u starts=%u queued=%u refused=%u full=%u dropped=%u ring=%u\n",
                                            (unsigned)hr_audio_probe_pcm[0], (unsigned)hr_audio_probe_pcm[1],
                                            (unsigned)hr_audio_probe_pcm[2], (unsigned)hr_audio_probe_pcm[3], o[9], o[6],
                                            o[14] - o[15]);
            bond_records_and_prints_print_b("MUSIC link gap_most=%u long_gaps=%u\n", (unsigned)hr_audio_probe_gap[0],
                                            (unsigned)hr_audio_probe_gap[1]);
        }
        bond_records_and_prints_print_b("MUSIC more least=%d dry=%u work_most=%u hook=%u\n", (int)hr_audio_probe_more[0] - 1,
                                        (unsigned)hr_audio_probe_more[1], (unsigned)hr_audio_probe_more[2], (unsigned)hr_audio_probe_more[3]);
        if (same_word(after(rest), "CLEAR")) {
            for (unsigned i = 0; i < 12; ++i)
                hr_audio_probe_hist[i] = 0;
            for (unsigned i = 0; i < 4; ++i)
                hr_audio_probe_more[i] = 0;
            hr_audio_probe_gap[0] = hr_audio_probe_gap[1] = 0;
            for (unsigned i = 0; i < 8; ++i)
                t[i] = 0;
        }
        return 1;
    }
#endif
    if (same_word(rest, "RESTART")) {
        static const uint32_t none[20];
        bond_records_and_prints_print_b("PROBE RESTART\n");
        L0203feb8(10);                                    /* the answer leaves before the port closes */
        hyperrig_restart_with(none);
    }
    bond_records_and_prints_print_b("ERR PROBE A5 | CRAM LOOK | CRAM FILL | CRAM CHECK | CRAM OTHER | POOL | LOAD | SPEED | WORKER | MUSIC | RESTART\n");
#ifdef HYPERRIG_BT_AUDIO
    bond_records_and_prints_print_b("ERR PROBE GAP [ARM | STOP | DUMP n] | IRQ [CLEAR] | FLASH [CLEAR] | RING [CLEAR] | LAT [INT] [rounds]\n");
#endif
    return 1;
}
#endif
