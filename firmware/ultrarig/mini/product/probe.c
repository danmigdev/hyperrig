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
        if (same_word(after(rest), "CLEAR")) {
            for (unsigned i = 0; i < 12; ++i)
                hr_audio_probe_hist[i] = 0;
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
    return 1;
}
#endif
