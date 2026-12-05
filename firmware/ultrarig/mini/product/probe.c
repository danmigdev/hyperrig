/* A trial build that measures, for the memory map of 1.3.0 (HYPERRIG_PROBE, tools/build_hyperrig_mini_image.py and
 * tools/build_mini_bt_image.py with HYPERRIG_PROBE=1 in the environment). Never in a release: without the define this file
 * holds nothing. The console word PROBE:
 * - PROBE A5: the runs of 0xA5 words, 64 bytes or longer, from the start of the BSS to the end of the heap. The base fills
 *   the stack of each task it creates with 0xA5, and a stack grows down, so the run at the bottom of a task's stack is what
 *   it has never used; tools/check_mini_task_heap.py says which task's stack starts where.
 * - PROBE CRAM LOOK: the words of the upper part of the data cache that the start-up frees as RAM, 0x01F2C000-0x01F2EFFF,
 *   that are not zero, read only.
 * - PROBE CRAM FILL: a pattern written over those words and read back.
 * - PROBE CRAM CHECK: the pattern read again (after sound, flash reads, a flash write).
 * - PROBE POOL: what the application sized the effects' pool from when it made it (main_task: the free heap, its largest
 *   block, the reserve it kept, the pool's size, the 16 KB it holds meanwhile).
 * - PROBE RESTART: the pedal restarts into the application, as after the power was off (no update request).
 * HyperRig code. Nothing here is a hardware test by itself: it reports what the pedal holds. */
#include <stdint.h>

typedef int hyperrig_probe_file;                     /* a translation unit is never empty */

#ifdef HYPERRIG_PROBE
extern void bond_records_and_prints_print_b(const char *format, ...);
extern uint8_t ultrarig_bss_start[], ultrarig_heap_end[];
extern void L0203feb8(unsigned turns);                    /* waits, ten milliseconds a turn */
void hyperrig_restart_with(const uint32_t *request);      /* restart.S; does not come back */

uint32_t hyperrig_probe_pool[5];                          /* main_task writes them: free, largest, reserve, pool, the 16 KB */

/* The pattern goes over the upper part only: the firmware with Bluetooth audio keeps its music buffers in the lower part
 * (firmware/ultrarig/bt/app.ld, .cram, which ends below 0x01F2C000). */
enum { CRAM_FROM = 0x01F2C000u, CRAM_TO = 0x01F2F000u, RUN_WORDS = 16, MOST_LINES = 64 };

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
    }
    if (same_word(rest, "POOL")) {
        bond_records_and_prints_print_b("POOL free=%u largest=%u reserve=%u pool=%u held=%08x\n", (unsigned)hyperrig_probe_pool[0],
                                        (unsigned)hyperrig_probe_pool[1], (unsigned)hyperrig_probe_pool[2],
                                        (unsigned)hyperrig_probe_pool[3], (unsigned)hyperrig_probe_pool[4]);
        return 1;
    }
    if (same_word(rest, "RESTART")) {
        static const uint32_t none[20];
        bond_records_and_prints_print_b("PROBE RESTART\n");
        L0203feb8(10);                                    /* the answer leaves before the port closes */
        hyperrig_restart_with(none);
    }
    bond_records_and_prints_print_b("ERR PROBE A5 | CRAM LOOK | CRAM FILL | CRAM CHECK | POOL | RESTART\n");
    return 1;
}
#endif
