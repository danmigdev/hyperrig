/* See hrpedal.h. The pedal's memory is one array from address 0 to behind the flash, so that an address of the pedal is an index
 * (hr_lift.h with HR_MEMORY_DIRECT and HR_MEMORY_BASE 0): the chip's registers, which lie low, are memory too, and the timer
 * among them never moves, so that no block is ever late in the task's own reckoning.
 *
 * On the pedal a block is three things: the converter's interrupt hands frames to the input callback, which wakes the sound
 * task; the task, a function that never returns, makes the block and waits at the system's wait; the other direction takes
 * frames from the output callback. In the playing mode the capture is computed by two: the sound task leaves a word of work
 * for a helper, which a second task runs, does its own half and spins until the helper has set the word to 0.
 *
 * Here the two tasks are contexts of their own (ucontext.h), each with its own registers and its own stack in the pedal's
 * memory. One thing runs at a time. Who runs is decided at four places, the same as in the check that compares this with the
 * simulator (tools/lift_check_sound.py, tools/lift/hr_script.c):
 *   - the system's wait: the task gives way to whoever let it go on;
 *   - the system's post of the second task's semaphore: that task, if it waits, goes on at once, until it gives way;
 *   - the place where the sound task spins for the helper: if the word of work is not 0 and the helper idles, the helper goes on;
 *   - the place where the helper looks for work: if there is none, it gives way.
 *
 * The application's main task (where the table has it) is a context of its own too, from the switch-on: it does the pedal's
 * start and then its loop, a turn at a time, resting at the system's delay until its ticks have gone by. Its stack is in the
 * pedal's memory below the one where the program's calls and the console's lines begin. A pedal's timer counts the ticks;
 * here the blocks do. What it reaches of the pedal's hardware is answered as a pedal nobody touches answers it: the switches
 * released, the converter of the wheel and the battery reading nothing, no USB, no Bluetooth; the processor's clock is not
 * set, and what the application keeps of setting it is kept (f_cpu_clock_set_clock_rate). */
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ucontext.h>
#include <unistd.h>
#include "hr_lift.h"
#include "lifted.h"
#include "hr_pedal_table.h"
#include "hrpedal.h"
#include "hrfft.h"
#include "hrtune.h"

/* The sides that take turns: the two tasks, a line of the console, the application's main task, and the program that calls
 * this. */
enum { TASKS = 2, LINE = 2, MAIN = 3, SIDES = 4, CALLER = SIDES, OWN_STACK = 16 << 20, PLACES = 16 };

uint8_t *hr_memory;
static struct hr_cpu cpu, task_cpu[TASKS];
static ucontext_t side[SIDES + 1];
static int let_by[SIDES], waits[SIDES], idles[SIDES], running = CALLER;
/* A line of the console is done on a side of its own, so that the sound can come before it: where a translated function
 * begins it looks at hr_due, and gives way to the caller when it is set; the caller lets a block go by and lets the line go
 * on. The same when the line itself waits for the sound task. (The look is not where a loop goes round: the sound's inner
 * loops would pay for it in every block; the loops of a line that call nothing are copies and sums of a few thousand bytes.) */
volatile int hr_due;
static int line_done;
static void (*slice)(int on, void *to);                 /* the program's own clock for hr_due: on before a line goes on, off behind it */
static void *slice_to;
static const char *fault;
static struct hr_tune tune;                             /* a tuner of this program's own (hrtune.c) */
static int type_at[PLACES];
static void (*said)(const uint8_t *bytes, unsigned count, void *to);    /* who hears what the console answers to the line it has now */
static void *said_to;
/* The application's main task, where the table has it (HR_PEDAL_MAIN): its registers, whether it runs (from the switch-on), whether
 * it rests at the system's delay, the tick it rests until, and the frames that went by towards the next tick. */
enum { START_BLOCKS = 15000 };                         /* forty seconds: the main task has started its sound by then (it decides by 30) */
static struct hr_cpu main_cpu;
static int main_on, main_resting;
static uint32_t main_until;
static unsigned tick_frames;

void hr_fault(struct hr_cpu *c, const char *why)
{
    (void)c;
    if (!fault)
        fault = why;
}

void hr_trace(struct hr_cpu *c, uint32_t address, int out)
{
    (void)c;
    (void)address;
    (void)out;
}

void hr_watch(struct hr_cpu *c, uint32_t at)
{
    (void)c;
    (void)at;
}

/* Where the application keeps the sound out of what a line is doing, no block is let go by inside the line (hr_yield): between
 * the processor's lock being set and cleared, while its interrupts are off (cli, until sti or until the interrupts' word is
 * put back), while the sound is paused or the second processor held, and while the system's lock around the flash is taken.
 * On a pedal the sound waits there too. Counted for the line that is being done, and from nothing at each line. */
static struct { int locked, masked, paused, held, taken; } out;
static int running_line(void);

/* The processor's own instructions: one core, whose number is 0, and no interrupts. */
void hr_system(struct hr_cpu *c, const char *what)
{
    unsigned n;
    if (sscanf(what, "r%u = cnum", &n) == 1 && n < 16)
        c->r[n] = 0;
    if (!running_line())
        return;
    if (!strcmp(what, "lockset"))
        out.locked = 1;
    else if (!strcmp(what, "lockclr"))
        out.locked = 0;
    else if (!strcmp(what, "cli"))
        out.masked += out.masked < 8;
    else if (!strcmp(what, "sti"))
        out.masked = 0;
    else if (!strncmp(what, "icfg = ", 7))
        out.masked -= out.masked > 0;
}

/* A side that the sound comes before: a line of the console, or the main task. */
static int running_line(void)
{
    return running == LINE || running == MAIN;
}

static void go_on(int n)
{
    int from = running;
    let_by[n] = from;
    waits[n] = idles[n] = 0;
    running = n;
    swapcontext(&side[from], &side[n]);
    running = from;
}

static void give_way(void)
{
    int me = running;
    swapcontext(&side[me], &side[let_by[me]]);
}

/* The pedal's flash chip: a megabyte, every bit 1 where nothing was written; a file when the program names one. Of the
 * application's own driver five doings are done here instead of on a chip's bus, as in the checks (tools/lift_check_sound.py,
 * Flash): the driver's start (what the chip says it is, and its size, into the driver's state), a read, a program (a bit that
 * is 0 stays 0), an erase (200: a sector of 4,096, 201: a block of 65,536, 202: the chip, 204: a page of 256; none at the chip's
 * end), and the driver's control call, which is an erase when its kind is one and is acknowledged otherwise. */
enum { FLASH = 0x100000u, FLASH_SAYS = 0xEB6014u };
static uint8_t *flash;
static int flash_file = -1;

/* The library's stretches of the flash: the capture slots 8 to 14, then the capture slots 0 to 7 and the eight IR slots (between
 * them two sectors of the presets). The copies of one line share one library, the first copy's (hr_pedal_library): for them
 * these stretches are that copy's flash and its file. library_of is the pedal whose library this one has, -1 for its own. */
/* The last IR has only one sector. The next sector (0xFE000) holds the pedal's
 * own global settings. Sharing it lets two GSAVE cursors program the same page. */
enum { LIBRARY_A = 0xCF000u, LIBRARY_A_END = 0xDD000u, LIBRARY_B = 0xDF000u, LIBRARY_B_END = 0xFE000u };
static int library_of = -1;
static struct { uint8_t *flash; int file; } owners[HR_PEDAL_PEDALS];
static int in_use;

static int library_at(uint32_t at)
{
    return (at >= LIBRARY_A && at < LIBRARY_A_END) || (at >= LIBRARY_B && at < LIBRARY_B_END);
}

static int shared(uint32_t at)
{
    return library_of >= 0 && library_of != in_use && owners[library_of].flash && library_at(at);
}

/* The byte of the flash at AT (below FLASH), the library's from its owner. */
static uint8_t *chip(uint32_t at)
{
    return (shared(at) ? owners[library_of].flash : flash) + at;
}

static void flash_kept(uint32_t from, uint32_t count)
{
    static const uint32_t edges[] = { LIBRARY_A, LIBRARY_A_END, LIBRARY_B, LIBRARY_B_END, FLASH };
    while (count) {                                     /* in stretches that are all the library's or all not */
        uint32_t piece = count, k;
        int file;
        for (k = 0; k < sizeof edges / sizeof *edges; ++k)
            if (edges[k] > from && edges[k] - from < piece)
                piece = edges[k] - from;
        file = shared(from) ? owners[library_of].file : flash_file;
        if (file >= 0 && pwrite(file, chip(from), piece, (off_t)from) != (ssize_t)piece)
            hr_fault(0, "the flash's file cannot be written");
        from += piece;
        count -= piece;
    }
}

static int flash_does(struct hr_cpu *c, uint32_t address)
{
    uint32_t k;
    if (address == HR_PEDAL_FLASH_START) {
        ST32(HR_PEDAL_FLASH_STATE + 28u, FLASH_SAYS);
        ST32(HR_PEDAL_FLASH_STATE + 24u, FLASH);
        ST16(HR_PEDAL_FLASH_STATE + 16u, 1u);
        c->r[0] = 0;
    } else if (address == HR_PEDAL_FLASH_READ) {        /* r0: where to, r1: the place in the chip, r2: how many */
        for (k = 0; k < c->r[2]; ++k)
            ST8(c->r[0] + k, c->r[1] + k < FLASH ? *chip(c->r[1] + k) : 0xFFu);
        c->r[0] = c->r[2];
    } else if (address == HR_PEDAL_FLASH_PROGRAM) {     /* r0: the bytes, r1: the place, r2: how many */
        uint32_t place = c->r[1], count = place < FLASH ? (c->r[2] < FLASH - place ? c->r[2] : FLASH - place) : 0u;
        for (k = 0; k < count; ++k)
            *chip(place + k) &= (uint8_t)LD8U(c->r[0] + k);
        if (count)
            flash_kept(place, count);
        c->r[0] = 0;
    } else if (address == HR_PEDAL_FLASH_ERASE || address == HR_PEDAL_FLASH_CONTROL) {
        int control = address == HR_PEDAL_FLASH_CONTROL;
        uint32_t kind = control ? c->r[1] : c->r[0], place = control ? c->r[2] : c->r[1];
        uint32_t size = kind == 200u ? 4096u : kind == 201u ? 65536u : kind == 202u ? FLASH : kind == 204u ? 256u : 0u;
        uint32_t from = size ? place & ~(size - 1u) : 0u;
        c->r[0] = control && (kind < 200u || kind > 204u) ? 0u : 0xFFFFFFFFu;
        if (size && from != (LD32(HR_PEDAL_FLASH_STATE + 24u) & ~(size - 1u))) {
            if (from < FLASH) {
                for (k = 0; k < size; ++k)
                    *chip(from + k) = 0xFFu;
                flash_kept(from, size);
            }
            c->r[0] = 0;
        }
    } else
        return 0;
    return 1;
}

/* A block's two callbacks run as the converter's interrupt runs them: with registers of their own and on a stack of their
 * own, so that a block can go by while a line of the console is in the middle of its doing. */
static void between_call(void (*function)(struct hr_cpu *), uint32_t frames)
{
    struct hr_cpu own;
    memset(&own, 0, sizeof own);
    own.r[1] = frames;
    own.r[2] = 8 * HR_PEDAL_FRAMES;
    own.sp = HR_PEDAL_BETWEEN_STACK;
    own.rets = HR_PEDAL_BETWEEN_RETURN;
    function(&own);
}

static void silence_between(void *to)
{
    static const int32_t silence[HR_PEDAL_FRAMES];
    int32_t left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES];
    (void)to;
    hr_pedal_block(silence, left, right);
}

static void (*between)(void *to) = silence_between;     /* what makes a block go by while the console waits for the sound task */
static void *between_to;
static int in_line;

/* --- what the Pi has more of than the pedal ---
 *
 * Memory. The pedal's effects take their memory from its pool (pool_callbacks_pool_take and _give), in the pedal's half a
 * megabyte of RAM, which is full after two reverbs. The Pi's copy of the pedal's memory has three and a half megabytes above
 * that (HR_PEDAL_HEAP to HR_PEDAL_HEAP_END) that the pedal's application never touches: the pool is there, with this
 * allocator, which keeps its lists outside the pedal's memory. A piece that is given back and was not taken here (one of
 * before the switch-on) goes to the application's own give. The console's line MEM then says the Pi's figures.
 *
 * Time. The application admits an effect when the estimate of the chain's cost fits the ticks of a block (the word
 * HR_PEDAL_BUDGET). Its estimates are the pedal's; on the Pi a block of the whole pedal costs a seventh of the time it lasts.
 * The application gives the budget as what is left of a block beside its capture engine (the AMP), by the time it measured
 * the engine take; off the pedal its clock goes on only between blocks, so that measure says nothing here. In a build with the
 * main task (its settings at hand) the budget is the Pi's own capacity, whatever the pedal's clock: the pedal's without the AMP
 * (SHARE, at its 396 MHz) BUDGET_TIMES over (HR_PEDAL_LINE_TICKS), less a capture (HR_PEDAL_AMP_TICKS) while the AMP plays. The
 * copies of one chain each have that budget; what they take together is the editor's to keep within one (product-copies.js). */
enum { EXTENTS = 512, BUDGET_TIMES = 4, SHARE = HR_PEDAL_LINE_TICKS / BUDGET_TIMES };
static struct extent { uint32_t at, size; } free_room[EXTENTS], taken[EXTENTS];
static unsigned frees, takens;
static uint32_t budget_set;                             /* the budget as this program last wrote it */

static void pool_begin(void)
{
    free_room[0].at = HR_PEDAL_HEAP;
    free_room[0].size = HR_PEDAL_HEAP_END - HR_PEDAL_HEAP;
    frees = 1;
    takens = 0;
}

static uint32_t pool_take(uint32_t size)
{
    unsigned i;
    size = size ? (size + 15u) & ~15u : 16u;
    if (takens == EXTENTS)
        return 0;
    for (i = 0; i < frees; ++i)
        if (free_room[i].size >= size) {
            uint32_t at = free_room[i].at;
            free_room[i].at += size;
            free_room[i].size -= size;
            if (!free_room[i].size) {
                memmove(free_room + i, free_room + i + 1, (frees - i - 1) * sizeof *free_room);
                --frees;
            }
            taken[takens].at = at;
            taken[takens++].size = size;
            memset(HR_AT(at), 0, size);
            return at;
        }
    return 0;
}

/* 1 when the piece was taken here, and is free again. */
static int pool_give(uint32_t at)
{
    unsigned i, k;
    struct extent piece;
    for (i = 0; i < takens && taken[i].at != at; ++i)
        ;
    if (i == takens)
        return 0;
    piece = taken[i];
    taken[i] = taken[--takens];
    for (k = 0; k < frees && free_room[k].at < piece.at; ++k)       /* the free pieces stay in the order of their places */
        ;
    if (k > 0 && free_room[k - 1].at + free_room[k - 1].size == piece.at) {
        free_room[k - 1].size += piece.size;
        if (k < frees && free_room[k - 1].at + free_room[k - 1].size == free_room[k].at) {
            free_room[k - 1].size += free_room[k].size;
            memmove(free_room + k, free_room + k + 1, (frees - k - 1) * sizeof *free_room);
            --frees;
        }
    } else if (k < frees && piece.at + piece.size == free_room[k].at) {
        free_room[k].at = piece.at;
        free_room[k].size += piece.size;
    } else if (frees < EXTENTS) {
        memmove(free_room + k + 1, free_room + k, (frees - k) * sizeof *free_room);
        free_room[k] = piece;
        ++frees;
    }
    return 1;
}

static void pool_figures(uint32_t *total, uint32_t *largest)
{
    unsigned i;
    *total = *largest = 0;
    for (i = 0; i < frees; ++i) {
        *total += free_room[i].size;
        if (free_room[i].size > *largest)
            *largest = free_room[i].size;
    }
}

void f_pool_callbacks_pool_take(struct hr_cpu *c)
{
    uint32_t size = c->r[0], at = pool_take(size);
    ST32(HR_PEDAL_NEED, at ? 0u : size);                 /* what the console says an effect lacked */
    c->r[0] = at;
}

void f_pool_callbacks_pool_give(struct hr_cpu *c)
{
    if (c->r[0] && !pool_give(c->r[0]))
        f_pool_callbacks_pool_give_translated(c);
}

static uint32_t budget_of(uint32_t pedal)
{
#ifdef HR_PEDAL_SETTINGS
    const int amp = LD8U(HR_PEDAL_SETTINGS + 2u) && LD8U(HR_PEDAL_SETTINGS + 3u);   /* the settings' 2: the AMP on, 3: there */
    (void)pedal;
    return (uint32_t)SHARE * BUDGET_TIMES - (amp ? HR_PEDAL_AMP_TICKS : 0u);
#else
    uint64_t times = (uint64_t)pedal * BUDGET_TIMES;
    return times > 0xFFFFFFFFu ? 0xFFFFFFFFu : (uint32_t)times;
#endif
}

void f_audio_task_set_input(struct hr_cpu *c)
{
    budget_set = budget_of(c->r[0]);
    ST32(HR_PEDAL_BUDGET, budget_set);
}

/* The budget that the application wrote by itself (at the start of its sound), made the Pi's too. */
static void budget_kept(void)
{
    uint32_t now = LD32(HR_PEDAL_BUDGET);
    if (now != budget_set) {
        budget_set = budget_of(now);
        ST32(HR_PEDAL_BUDGET, budget_set);
    }
}

/* The console's line MEM with the Pi's figures for the effects' memory: what is free, the largest piece, the effects'
 * capacity, and which of the large effects fit. The rest as the application says it. */
static unsigned mem_line(const char *in, unsigned count, char *out, unsigned room)
{
    uint32_t total, largest, effects = 0;
    unsigned i = 0, n = 0;
    const char *e = strstr(in, " effects=");
    pool_figures(&total, &largest);
    if (e && e < in + count)
        effects = (uint32_t)strtoul(e + 9, 0, 10);
    while (i < count && n + 64 < room) {
        unsigned start = i, end;
        while (i < count && in[i] != ' ' && in[i] != '\n')
            ++i;
        end = i;
#define WORD(key) (end - start > sizeof key - 1 && !memcmp(in + start, key, sizeof key - 1))
        if (WORD("free="))
            n += (unsigned)snprintf(out + n, room - n, "free=%u", total);
        else if (WORD("largest="))
            n += (unsigned)snprintf(out + n, room - n, "largest=%u", largest);
        else if (WORD("fxcap="))
            n += (unsigned)snprintf(out + n, room - n, "fxcap=%u", effects + total);
        else if (WORD("fit="))
            n += (unsigned)snprintf(out + n, room - n, "fit=%u", largest);
        else if (WORD("fitsum="))
            n += (unsigned)snprintf(out + n, room - n, "fitsum=%u", total);
        else if (WORD("fits=")) {                       /* each large effect fits when the largest piece holds the largest of them */
            unsigned k;
            for (k = start; k < end && n + 2 < room; ++k)
                out[n++] = in[k] == '0' && k > start && in[k - 1] == ':' && largest >= 65536 ? '1' : in[k];
        }
#undef WORD
        else {
            if (end - start > room - n - 2)
                break;
            memcpy(out + n, in + start, end - start);
            n += end - start;
        }
        if (i < count && n + 1 < room)
            out[n++] = in[i++];
    }
    return n;
}

static void hook(struct hr_cpu *c, uint32_t address);

/* What the translated code leaves to this program. A line that was asked to give way does so behind any of them, too. */
void hr_hook(struct hr_cpu *c, uint32_t address)
{
    hook(c, address);
    if (hr_due)
        hr_yield(c);
}

/* The places where the tasks take turns, the flash, the console's send and its "let others run", and where the application
 * keeps the sound out. */
static void hook(struct hr_cpu *c, uint32_t address)
{
    if (flash_does(c, address))
        return;
    if (address == HR_PEDAL_PAUSE || address == HR_PEDAL_HOLD || address == HR_PEDAL_LOCK_TAKE || address == HR_PEDAL_LOCK_GIVE) {
        if (running_line()) {
            if (address == HR_PEDAL_PAUSE)
                out.paused = 1;
            else if (address == HR_PEDAL_HOLD)
                out.held = c->r[0] != 0;
            else if (address == HR_PEDAL_LOCK_TAKE)
                out.taken += out.taken < 8;
            else
                out.taken -= out.taken > 0;
        }
        c->r[0] = 0;                                    /* as the checks answer them: done, and the lock is free */
    } else if (address == HR_PEDAL_SUBMIT) {
        /* The last stage of the capture's network. The pedal hands it to an accelerator of its chip (r0: where the 64 results
         * go), goes on, and finds the results there at its next half block. Here the stage is done at once by the
         * application's own software form of it (capture_live_head), which the application keeps to compare the accelerator
         * with and calls on the same numbers: the other half's place of work, its 192 values and its position. The
         * accelerator's results are without the stage's last number, which the application adds itself behind it: for the
         * call that number is taken out of the record, and put back. */
        const uint32_t record = HR_PEDAL_RUNNER + 76u, place = HR_PEDAL_SLOTS + 1284u * (LD32(HR_PEDAL_RUNNER + 52u) ^ 1u);
        const uint32_t low = LD32(record + 72u), high = LD32(record + 76u);
        struct hr_cpu own = *c;
        ST32(record + 72u, 0);
        ST32(record + 76u, 0);
        own.r[0] = record;
        own.r[1] = place + 256u;
        own.r[2] = LD32(place + 1280u);
        own.r[3] = c->r[0];
        own.sp = c->sp - 256u;                          /* below what the caller has on the pedal's stack */
        own.rets = HR_PEDAL_RETURN;
        f_capture_live_head(&own);
        ST32(record + 72u, low);
        ST32(record + 76u, high);
        c->r[0] = 0;
#ifdef HR_PEDAL_TRANSFORM
    } else if (address == HR_PEDAL_TRANSFORM) {
        /* The chip's transform (ir_processing_start: r0 the size, r1 not 0 for the way back, r2 where the numbers are, r3 where
         * the results go), which two of the application's effects have no other form of: done here at once by hrfft.c, so the
         * application's wait for it (ir_processing_wait) finds nothing running. 0 when it was made, as the pedal's start says
         * when the accelerator took it; all ones for a size it does not take. */
        const uint32_t n = c->r[0], back = c->r[1] != 0, from = c->r[2], to = c->r[3];
        const uint32_t ins = 4u * (back ? n + 2u : n), outs = 4u * (back ? n : n + 2u);
        c->r[0] = 0xFFFFFFFFu;
        if (n <= 2048u && from <= HR_PEDAL_END - ins && to <= HR_PEDAL_END - outs && !hr_fft((const int32_t *)HR_AT(from), (int32_t *)HR_AT(to), n, (int)back))
            c->r[0] = 0;
#endif
    } else if (address == HR_PEDAL_RESUME) {            /* the pause's end runs: this is before its first instruction */
        if (running_line())
            out.paused = 0;
    } else if (address == HR_PEDAL_POLL) {
        c->r[0] = 0;
        if (running_line())                             /* the console waits for the sound task: a block goes by before it goes on */
            give_way();
#ifdef HR_PEDAL_MAIN
    } else if (address == HR_PEDAL_DELAY) {
        /* The system's delay, r0 ticks of ten milliseconds: the main task rests there at the end of each of its turns, and goes
         * on when the ticks have gone by (hr_pedal_turn). Anyone else goes on at once, as the checks answer it. */
        const uint32_t ticks = c->r[0] ? c->r[0] : 1u;
        c->r[0] = 0;
        if (running == MAIN) {
            main_until = LD32(HR_PEDAL_TICKS) + ticks;
            main_resting = 1;
            give_way();
        }
    } else if (address == HR_PEDAL_NOW) {               /* the application's milliseconds: its tick word, ten each */
        c->r[0] = main_on ? LD32(HR_PEDAL_TICKS) * 10u : 10000u;
#endif
    } else if (address == HR_PEDAL_WAIT) {
        if (running != CALLER) {
            waits[running] = 1;
            give_way();
        }
        c->r[0] = 0;
    } else if (address == HR_PEDAL_POST) {
        uint32_t semaphore = c->r[0];
        c->r[0] = 0;
        if (semaphore == HR_PEDAL_SEMAPHORE && waits[1] && running != 1)
            go_on(1);
    } else if (address == HR_PEDAL_SPIN) {
        if (LD32(HR_PEDAL_WORK) && idles[1] && running != 1)
            go_on(1);
    } else if (address == HR_PEDAL_IDLE) {
        if (running == 1 && !LD32(HR_PEDAL_WORK) && LD32(HR_PEDAL_FIRST) == LD32(HR_PEDAL_SECOND)) {
            idles[1] = 1;
            give_way();
        }
    } else if (address == HR_PEDAL_SEND) {              /* the console sends r1 bytes at r0: to whoever gave the line */
        uint32_t at = c->r[0], count = c->r[1];
        if (said && count <= HR_PEDAL_END && at <= HR_PEDAL_END - count) {
            static char own[1024];
            if (count > 9 && count < 900 && !memcmp(HR_AT(at), "MEM heap=", 9))
                said((const uint8_t *)own, mem_line((const char *)HR_AT(at), count, own, sizeof own), said_to);
            else
                said(HR_AT(at), count, said_to);
        }
        c->r[0] = 0;
    } else
        hr_fault(c, "a service of the pedal's system that this program does not do");
}

void hr_call(struct hr_cpu *c, uint32_t address)
{
    unsigned lo = 0, hi = hr_function_count;
    if (address == HR_PEDAL_ALLOCATOR) {                /* r0: the bytes that are asked for; the answer: where they are, or 0 */
        c->r[0] = pool_take(c->r[0]);
        return;
    }
    address &= ~1u;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (hr_functions[mid].address < address)
            lo = mid + 1;
        else
            hi = mid;
    }
    if (lo < hr_function_count && hr_functions[lo].address == address)
        hr_functions[lo].function(c);
    else
        hr_fault(c, "a call through a register to an address that is no translated function");
}

static uint32_t call(void (*function)(struct hr_cpu *), uint32_t a, uint32_t b, uint32_t c)
{
    cpu.r[0] = a;
    cpu.r[1] = b;
    cpu.r[2] = c;
    cpu.sp = HR_PEDAL_STACK;
    cpu.rets = HR_PEDAL_RETURN;
    function(&cpu);
    return cpu.r[0];
}

static unsigned long gave_way[HR_PEDAL_WAYS];

void hr_yield(struct hr_cpu *c)
{
    (void)c;
    if (!running_line()) {
        if (!in_line)
            hr_due = 0;                                 /* word that came when the line was already done: not for the sound */
        return;
    }
    /* something more urgent is due: the line goes on behind it, unless the application keeps the sound out here */
    if (out.locked)
        ++gave_way[1];
    else if (out.masked)
        ++gave_way[2];
    else if (out.paused)
        ++gave_way[3];
    else if (out.held)
        ++gave_way[4];
    else if (out.taken)
        ++gave_way[5];
    else {
        ++gave_way[0];
        give_way();
    }
}

void hr_pedal_ways(unsigned long counts[HR_PEDAL_WAYS])
{
    memcpy(counts, gave_way, sizeof gave_way);
}

void hr_pedal_due(void)
{
    hr_due = 1;
}

void hr_pedal_slice(void (*clock)(int on, void *to), void *to)
{
    slice = clock;
    slice_to = to;
}

static uint32_t call(void (*function)(struct hr_cpu *), uint32_t a, uint32_t b, uint32_t c);

/* The console's side: its work (a line of the console, or a turn of the control), then word that it is done, again and again. */
static void (*line_work)(void);

static void line_body(void)
{
    for (;;) {
        line_work();
        line_done = 1;
        give_way();
    }
}

static void console_work(void)
{
    call(f_tuner_and_control_records_console_line, HR_PEDAL_TEXT, 0, 0);
}

/* --- the control's turn ---
 *
 * On a pedal the application's control scan runs HyperRig's turn (hyperrig_panel_turn) every 10 ms or more, in the main task,
 * where the console's lines run too. Where the table has the main task (HR_PEDAL_MAIN) it runs here as on a pedal, and a turn
 * is its next turn (hr_pedal_turn). With a table of before that, the console's side runs the parts of HyperRig's turn that
 * need none of the pedal's hardware (HR_PEDAL_TURN): the switches' ramps, HyperRig's settings read the first time, the
 * input's low-pass and the tone's changes as they glide, MIDI in and out, the level's end, the cab's cuts as they glide, the
 * volume. Its milliseconds are those of the blocks that went by. */
static uint64_t frames_gone;

#ifdef HR_PEDAL_TURN
static uint32_t turn_ms;

static void turn_work(void)
{
    HR_PEDAL_TURN(call, turn_ms)
#ifdef HR_PEDAL_TUNER_ASKED
    if (!*HR_AT(HR_PEDAL_STATE + 52u))                  /* the tuner is off: the editor's ask of it is over */
        *HR_AT(HR_PEDAL_TUNER_ASKED) = 0;
#endif
}
#endif

/* --- MIDI out ---
 *
 * midi.c tells what changes (the preset, the scene, the bypass, the blocks, the tuner, the player's map) to its cable and to a
 * Bluetooth MIDI link that listens (ble_midi.c), as events of USB-MIDI. The Pi has neither: its MIDI output is that link
 * here. It listens while the program has given it a way out (hr_pedal_midi_out), and the first time it says so as a link
 * that has just come, for which midi.c tells the whole state. */
static int midi_fresh;                                  /* the way out is new: the pedal's link says so, once */
#ifdef HR_PEDAL_MIDI_LINK
enum { EVENT_BYTES = 0x7affe7e0 };                       /* the bytes of each code of USB-MIDI 1.0's events, two bits each, as midi.c has it */
static void (*midi_send)(const uint8_t *bytes, unsigned count, void *to);
static void *midi_send_to;

void f_hyperrig_ble_midi_listening(struct hr_cpu *c)
{
    c->r[0] = !midi_send ? 0u : midi_fresh ? 2u : 1u;
    midi_fresh = 0;
}

void f_hyperrig_ble_midi_room(struct hr_cpu *c)
{
    c->r[0] = 1;
}

void f_hyperrig_ble_midi_send(struct hr_cpu *c)
{
    uint8_t bytes[192];
    uint32_t at = c->r[0], count = c->r[1], k;
    unsigned n = 0;
    for (k = 0; k + 4u <= count && at <= HR_PEDAL_END - 4u - k && n + 3u <= sizeof bytes; k += 4) {
        const uint8_t *event = HR_AT(at + k);
        unsigned size = (unsigned)EVENT_BYTES >> 2 * (event[0] & 15) & 3;
        memcpy(bytes + n, event + 1, size);
        n += size;
    }
    if (midi_send && n)
        midi_send(bytes, n, midi_send_to);
    c->r[0] = count;
}
#endif

/* --- pedals in one program ---
 *
 * A program may run several pedals, each with its own memory, flash and chain: a line each, or the copies of a line that are
 * one chain (below, "copies in series"). The translated code keeps all of a
 * pedal's state in the pedal's memory, which is one pointer (hr_memory); this file keeps the rest in the variables below.
 * Each pedal has a copy of them, and the one in use has them in place: hr_pedal_use puts them away and takes the other's.
 * A pedal's contexts are put away with the rest, and are always taken up again at the addresses they were saved at. What
 * the program shares stays as it is: hr_due, the program's clock and its block between lines, the way out of MIDI, the
 * counts of where lines gave way. */
#define PEDAL_STATE(x) x(hr_memory) x(cpu) x(task_cpu) x(side) x(let_by) x(waits) x(idles) x(running) x(line_done) x(fault) \
    x(type_at) x(said) x(said_to) x(out) x(flash) x(flash_file) x(in_line) x(free_room) x(taken) x(frees) x(takens) \
    x(budget_set) x(frames_gone) x(line_work) x(midi_fresh) x(tune) x(main_cpu) x(main_on) x(main_resting) x(main_until) x(tick_frames) \
    x(library_of)
#define KEPT(name) __typeof__(name) name;
static struct { PEDAL_STATE(KEPT) } kept[HR_PEDAL_PEDALS];
#undef KEPT
static int kept_ready;                                 /* in_use: with the flash, above */

/* The pedal in use put away, and pedal TO taken: also from inside a pedal that runs (nested copies, below), whose state is put
 * away as it stands and taken again as it was. */
static void swap_pedals(int to)
{
    int k;
    if (!kept_ready) {                                  /* a pedal that was not used yet is as this file is when the program begins */
        for (k = 0; k < HR_PEDAL_PEDALS; ++k) {
            kept[k].running = CALLER;
            kept[k].flash_file = -1;
        }
        kept_ready = 1;
    }
#define PUT(name) memcpy(&kept[in_use].name, &name, sizeof name);
#define TAKE(name) memcpy(&name, &kept[to].name, sizeof name);
    PEDAL_STATE(PUT)
    PEDAL_STATE(TAKE)
#undef PUT
#undef TAKE
    in_use = to;
}

int hr_pedal_use(int pedal)
{
    int was = in_use;
    if (!kept_ready)
        swap_pedals(in_use);
    if (pedal < 0 || pedal >= HR_PEDAL_PEDALS || pedal == in_use || running != CALLER)
        return was;
    swap_pedals(pedal);
    return was;
}

/* --- copies in series ---
 *
 * One chain longer than a pedal's is made of copies of the application one behind the other (tools/lift_base_pedal.py, CHAIN):
 * each copy is fed by the one before it as the application holds the sound inside, at its scale and with its headroom (no 24-bit
 * step), and gives what it holds behind its second bank (hr_pedal_held). A copy fed so has the sound where its first bank
 * begins, in place of what its input stages made of its card's input: the first copy's input stages are the chain's. Fed in
 * stereo (HR_PEDAL_FED_STEREO, or HR_PEDAL_FED_LINE while its first bank did nothing in the block before and its AMP is off)
 * it has the left side there, which goes through to its second bank as it is, and the right side as the second bank's right,
 * put where that bank's first block begins, once the stage has said that no right side is there yet; fed mono (or by
 * HR_PEDAL_FED_LINE otherwise) the mean of the two sides, as a pedal's mono path takes one sound. A copy that is not the last
 * of its chain (hr_pedal_inner) leaves the global EQ to the last: what it holds is taken in front of it; its output stages are
 * not heard either. */
static struct chain {
    int how, inner, right_due, held, held_stereo, stage, first_ran, first_ran_now;
    int input_bank;                                     /* 1 = P, 2 = Q, 0 = ordinary input */
    uint32_t previous_gain;
    int32_t left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES], held_left[HR_PEDAL_FRAMES], held_right[HR_PEDAL_FRAMES];
} chains[HR_PEDAL_PEDALS];

/* --- nested copies ---
 *
 * A branch of a split that copies of its own play (one that holds an AMP block, which is a stage of a copy and not a block of a
 * bank): in the copy that has the split, one block of the branch stands for it. When the application comes to that block the
 * copies are played there and then, one behind the other as copies in series are, fed what the block has (the application's
 * scale), and what the last of them holds is put in the block's place; the block's own work is not done. The split mixes it
 * with its own levels, crossover and even gain, in the same block. The copy that runs is put away while they play, in the middle
 * of its sound task (their tasks run on stacks of their own and come back to it), and taken again.
 *
 * The block says so itself, in what a preset keeps of it, so that the chain is right in the block a preset comes in, whoever
 * loads it: an EQ (type 4) whose bass and treble are both -15 dB and whose mid's frequency is 4,301 to 4,323 Hz. The mid's
 * frequency less 4,300 is how many copies play the branch; its level plus 16 is how far behind this copy the first of them is in
 * the line (hr_pedal_lane). A block's object is 480 bytes at STAND_TABLE + 480 its id: its type at 0, its rows from 70, two bytes
 * each. A copy that played nested is not played in the line's series (hr_pedal_nested) until a block in which the copy that
 * owns it ran its banks without coming to it. */
#ifdef HR_PEDAL_CHAIN_TABLE
enum { STAND_TABLE = HR_PEDAL_CHAIN_TABLE, STAND_STATE = HR_PEDAL_CHAIN_STAGE, STAND_RIGHT_AT = HR_PEDAL_CHAIN_RIGHT_AT };
#define STAND_IMAGE 1
#define HR_SPLIT_INPUT 1
enum { CUT = HR_PEDAL_CHAIN_CUT, PROFILE_RUN = HR_PEDAL_CHAIN_PROFILE_RUN, PROFILE_HOLD = HR_PEDAL_CHAIN_PROFILE_HOLD };
#else
/* Older translations had no routing symbols. Keep their fixed addresses only for the known image. */
enum { STAND_TABLE = 0x1C31140u, STAND_STATE = 0x1C37CD0u, STAND_RIGHT_AT = 0x1C1F078u };
#define STAND_IMAGE (HR_PEDAL_CHAIN_RIGHT == 0x1C390E4u)
#if STAND_IMAGE && HR_PEDAL_SETTINGS == 0x1C1E9E0u && HR_PEDAL_HIGH_PASS == 0x1C26BD8u && HR_PEDAL_STATE == 0x1C2B7B0u
#define HR_SPLIT_INPUT 1
enum { CUT = 0x1C3E394u, PROFILE_RUN = 0x1C3EBA8u, PROFILE_HOLD = 0x1C3EB94u };
#endif
#endif
enum { STAND_OBJECT = 480u, STAND_ROWS = 70u, STAND_TYPE = 4, STAND_LOW = -15, STAND_HZ = 4300, STAND_MOST = 23 };
static int lane_of[HR_PEDAL_PEDALS], lane_at[HR_PEDAL_PEDALS], lane_pedals[HR_PEDAL_PEDALS][HR_PEDAL_PEDALS], lane_count[HR_PEDAL_PEDALS];
static int nested_by[HR_PEDAL_PEDALS] = { [0 ... HR_PEDAL_PEDALS - 1] = -1 };
static unsigned long nested_when[HR_PEDAL_PEDALS], blocks_of[HR_PEDAL_PEDALS];

void hr_pedal_lane(const int *pedals, int count)
{
    int k, j;
    if (count < 1 || count > HR_PEDAL_PEDALS || pedals[0] < 0 || pedals[0] >= HR_PEDAL_PEDALS)
        return;
    for (k = 0; k < count; ++k) {
        const int p = pedals[k];
        if (p < 0 || p >= HR_PEDAL_PEDALS)
            continue;
        lane_of[p] = pedals[0];
        lane_at[p] = k;
    }
    lane_count[pedals[0]] = count;
    for (j = 0; j < count; ++j)
        lane_pedals[pedals[0]][j] = pedals[j];
}

int hr_pedal_nested(int pedal)
{
    return pedal >= 0 && pedal < HR_PEDAL_PEDALS && nested_by[pedal] >= 0;
}

/* While the application's stage runs, the blocks that stand for branches are IR blocks to it (type 7, and a word at 288 that
 * says so): its splits then take their latency from dsp_stage_ir_delay, which says that of the branch (latency_of, as the
 * copies that play it had it in the block before). Put back as they were behind the stage. */
static struct mark { int pedal; uint32_t object, word; } marks[HR_PEDAL_PEDALS * PLACES];
static int marks_n;
static uint32_t latency_of[HR_PEDAL_PEDALS][PLACES];

static int marked(uint32_t object)
{
    int k;
    for (k = marks_n - 1; k >= 0; --k)
        if (marks[k].pedal == in_use && marks[k].object == object)
            return 1;
    return 0;
}

/* Block OBJECT of the copy in use, if it stands for a branch: the copies that play it into PEDALS, and how many; 0 otherwise. */
static int stand_in(uint32_t object, int *pedals)
{
    const uint32_t at = STAND_TABLE + STAND_OBJECT * object;
    int16_t bass, level, hz, treble;
    int head, first, count, k;
    if (object >= PLACES || (LD8U(at) != STAND_TYPE && !marked(object)))
        return 0;
    bass = (int16_t)LD16U(at + STAND_ROWS);
    level = (int16_t)LD16U(at + STAND_ROWS + 2u);
    hz = (int16_t)LD16U(at + STAND_ROWS + 4u);
    treble = (int16_t)LD16U(at + STAND_ROWS + 6u);
    if (bass != STAND_LOW || treble != STAND_LOW || hz <= STAND_HZ || hz > STAND_HZ + STAND_MOST)
        return 0;
    head = lane_of[in_use];
    first = lane_at[in_use] + level + 16;
    count = hz - STAND_HZ;
    if (first < 0 || first + count > lane_count[head])
        return 0;
    for (k = 0; k < count; ++k)
        if ((pedals[k] = lane_pedals[head][first + k]) == in_use)
            return 0;
    return count;
}

static int nested_play(const int *pedals, int count, uint32_t object, uint32_t samples, uint32_t right_at, int right_in, int stereo_ok);

void hr_pedal_feed(int how, const int32_t *left, const int32_t *right)
{
    struct chain *k = &chains[in_use];
    k->how = how == HR_PEDAL_FED_MONO || how == HR_PEDAL_FED_STEREO || how == HR_PEDAL_FED_LINE ? how : HR_PEDAL_FED_NONE;
    if (k->how != HR_PEDAL_FED_NONE) {
        memcpy(k->left, left, sizeof k->left);
        memcpy(k->right, k->how == HR_PEDAL_FED_MONO ? left : right, sizeof k->right);
    }
}

void hr_pedal_inner(int inner)
{
    chains[in_use].inner = !!inner;
}

int hr_pedal_held(int32_t *left, int32_t *right)
{
    const struct chain *k = &chains[in_use];
    if (!k->held)
        return -1;
    memcpy(left, k->held_left, sizeof k->held_left);
    memcpy(right, k->held_right, sizeof k->held_right);
    return 0;
}

#ifdef HR_PEDAL_CHAIN_RIGHT
/* STAND_STATE holds the stereo flag at byte 9, the block count at 14 + stage and ids from 348 + 10 * stage.
 * STAND_RIGHT_AT points to the word holding the current block's right side. */
enum { STAND_IR = 7, STAND_IR_WORD = 288u, STAND_MARK = 0x4852534Eu };

/* The input split belongs to one preset. Only a split directly at IN takes the two jacks. An AMP (even bypassed)
 * or a serial block before a split means both inputs have already met. The object order is the same one copy_latency
 * reads. Recheck it every block so a recall by MIDI does not need an editor. */
#ifdef HR_SPLIT_INPUT
static int input_bank(void)
{
    const unsigned bank = LD8U(STAND_STATE + 14u) ? 0u : 1u;
    if (bank && LD8U(HR_PEDAL_SETTINGS + 3u))
        return 0;
    if (bank && !LD8U(STAND_STATE + 15u))
        return -1;                                     /* empty copy, possibly followed by the actual first block */
    const unsigned id = LD8U(STAND_STATE + 348u + 10u * bank);
    return id < PLACES && LD8U(STAND_TABLE + STAND_OBJECT * id + 4u) ? (int)bank + 1 : 0;
}

/* The application has a single converter input. Run its input filters for the right jack just before it does the
 * left one. Share the controls and coefficient glides, keeping only the sample histories separate. The state locations
 * below belong to this translation (as do the split's stack slots). See hrfast.c, lowpass.c and profiles.c. */
enum { PATTERN = HR_PEDAL_STATE + 9752u };
struct input_history {
    unsigned long next_block;
    uint8_t high[2][20], pattern[HR_PEDAL_FRAMES * 4], low[20], profile[20], hold;
};
static struct input_history right_history[HR_PEDAL_PEDALS];

static void input_filters(struct chain *k, const int32_t *right)
{
    struct input_history *h = &right_history[in_use];
    struct hr_cpu f = {0};
    uint8_t high[2018], cut[73], profile[20], pattern[HR_PEDAL_FRAMES * 4 + 8];  /* struct cut and lowpass_live */
    const uint32_t setting = LD32(HR_PEDAL_STATE + 660u), hold = LD8U(PROFILE_HOLD);
    const uint32_t at = HR_PEDAL_OUT;                    /* scratch until the output callback */
    if (h->next_block != blocks_of[in_use])             /* coming back from mono or a shared chain */
        memset(h, 0, sizeof *h);
    h->next_block = blocks_of[in_use] + 1;
    k->previous_gain = LD32(HR_PEDAL_SETTINGS + 76u);
    for (unsigned i = 0; i < HR_PEDAL_FRAMES; ++i)
        ST32(at + 4u * i, (uint32_t)right[i] << 7);
    f.sp = HR_PEDAL_BETWEEN_STACK;
    f.rets = HR_PEDAL_BETWEEN_RETURN;
    memcpy(high, HR_AT(HR_PEDAL_HIGH_PASS), sizeof high);
    for (unsigned j = 0; j < 2; ++j)
        memcpy(HR_AT(HR_PEDAL_HIGH_PASS + 12u + j * 32u), h->high[j], sizeof h->high[j]);
    f.r[0] = at;
    f_switched_high_pass_switch(&f);
    for (unsigned j = 0; j < 2; ++j)
        memcpy(h->high[j], HR_AT(HR_PEDAL_HIGH_PASS + 12u + j * 32u), sizeof h->high[j]);
    memcpy(HR_AT(HR_PEDAL_HIGH_PASS), high, sizeof high);
    ST32(HR_PEDAL_STATE + 660u, setting);
    if (LD8U(HR_PEDAL_SETTINGS + 4u)) {
        memcpy(pattern, HR_AT(PATTERN), sizeof pattern);
        memcpy(HR_AT(PATTERN), h->pattern, sizeof h->pattern);
        f.r[0] = at;
        f_pattern_removal_removal(&f);
        memcpy(h->pattern, HR_AT(PATTERN), sizeof h->pattern);
        memcpy(HR_AT(PATTERN), pattern, sizeof pattern);
    }
    memcpy(cut, HR_AT(CUT), sizeof cut);
    memcpy(profile, HR_AT(PROFILE_RUN), sizeof profile);
    memcpy(HR_AT(CUT + 20u), h->low, sizeof h->low);
    memcpy(HR_AT(PROFILE_RUN), h->profile, sizeof h->profile);
    ST8(PROFILE_HOLD, h->hold);
    f.r[0] = at;
    f.r[1] = 65536u;                                    /* the actual gain follows from the left input */
    f_hyperrig_profile_input(&f);
    memcpy(h->low, HR_AT(CUT + 20u), sizeof h->low);
    memcpy(h->profile, HR_AT(PROFILE_RUN), sizeof h->profile);
    h->hold = LD8U(PROFILE_HOLD);
    memcpy(HR_AT(CUT), cut, sizeof cut);
    memcpy(HR_AT(PROFILE_RUN), profile, sizeof profile);
    ST8(PROFILE_HOLD, hold);
    memcpy(k->right, HR_AT(at), sizeof k->right);
}

/* Both branches follow the same input trim (Q16, ramped over one block) and bypass fade. The audio task's
 * stage call has the fade direction at sp + 72. Its converter scale is 16 times the effects' scale. */
static void input_gain(struct chain *k, uint32_t sp)
{
    const int32_t gain = (int32_t)LD32(HR_PEDAL_SETTINGS + 76u), from = (int32_t)k->previous_gain;
    const int fade = (int)LD32(HR_PEDAL_SETTINGS + 148u), out = LD32(sp + 72u) != 0;
    for (int i = 0; i < HR_PEDAL_FRAMES; ++i) {
        const int32_t g = from * HR_PEDAL_FRAMES + (gain - from) * (i + 1);
        const int32_t v = (int32_t)(((int64_t)k->right[i] * g) >> 27);
        const int level = fade + (out ? -i - 1 : i + 1);
        k->right[i] = level >= 1024 ? v : level <= 0 ? 0 : (int32_t)(((int64_t)v * level) >> 10);
    }
}
#endif

static int group_first(unsigned type)
{
    return type == 3 || type == 9 || type == 10 || (type >= 16 && type <= 23);
}

static int group_next(unsigned type, unsigned mode)
{
    return mode == 1 && (type == 9 || type == 10 || (type >= 17 && type <= 20) || type == 22 || type == 23);
}

/* The latency of the blocks of the copy in use, as the application counts a branch's in a split (lifted.c, the stage's latency
 * pass): a block that is on with oversampling 9 samples (its mode 1 to 3) or 12 (4 and up), drives side by side that are worked
 * as one 9 once, an IR block what dsp_stage_ir_delay says of it. */
static uint32_t copy_latency(void)
{
    uint32_t total = 0, stage, i, j, n;
    for (stage = 0; stage < 2; ++stage) {
        n = LD8U(STAND_STATE + 14u + stage);
        if (n > 10)
            n = 10;
        for (i = 0; i < n; i = j) {
            const uint32_t at = STAND_TABLE + STAND_OBJECT * LD8U(STAND_STATE + 348u + 10u * stage + i);
            const unsigned type = LD8U(at), mode = LD8U(at + 6u);
            j = i + 1;
            if (!LD8U(at + 2u) || !LD8U(at + 1u))
                continue;
            if ((mode == 1 || mode == 3) && group_first(type))
                while (j < n && group_next(LD8U(STAND_TABLE + STAND_OBJECT * LD8U(STAND_STATE + 348u + 10u * stage + j)),
                                           LD8U(STAND_TABLE + STAND_OBJECT * LD8U(STAND_STATE + 348u + 10u * stage + j) + 6u)))
                    ++j;
            if (j - i >= 2)
                total += 9;
            else if (type == STAND_IR && LD32(at + STAND_IR_WORD))
                total += LD32(LD32(at + STAND_IR_WORD)) ? 0u : 34u;
            else if (mode)
                total += mode <= 3 ? 9u : 12u;
        }
    }
    return total;
}

/* COUNT copies PEDALS played for block OBJECT of the copy in use on its samples at SAMPLES, as said above; its right side at
 * RIGHT_AT, which comes in when RIGHT_IN and goes out when STEREO_OK (a bank that can be in stereo) and they made two sides.
 * In a bank that cannot, what they made is one side (the mean of two). 1: two sides went out. */
static int nested_play(const int *pedals, int count, uint32_t object, uint32_t samples, uint32_t right_at, int right_in, int stereo_ok)
{
    int32_t left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES], card[HR_PEDAL_FRAMES], out_left[HR_PEDAL_FRAMES], out_right[HR_PEDAL_FRAMES];
    const int me = in_use;
    uint32_t latency = 0;
    int p, i, stereo = 0;
    for (p = 0; p < count; ++p) {
        nested_by[pedals[p]] = me;
        nested_when[pedals[p]] = blocks_of[me];
    }
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
        left[i] = (int32_t)LD32(samples + 4u * (uint32_t)i);
        right[i] = right_in ? (int32_t)LD32(right_at + 4u * (uint32_t)i) : left[i];
    }
    for (p = 0; p < count; ++p) {
        for (i = 0; i < HR_PEDAL_FRAMES; ++i)
            card[i] = left[i] / 8;                      /* what its own input sees (its meters): 24 bits */
        swap_pedals(pedals[p]);
        chains[in_use].inner = 1;                       /* the global EQ is the line's last copy's */
        hr_pedal_feed(stereo_ok ? HR_PEDAL_FED_LINE : HR_PEDAL_FED_MONO, left, right);
        hr_pedal_block(card, out_left, out_right);
        if (hr_pedal_held(left, right)) {               /* its banks did not play: its output goes on */
            for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
                left[i] = out_left[i] * 8;
                right[i] = out_right[i] * 8;
            }
            stereo = 0;
        } else
            stereo = chains[in_use].held_stereo;
        latency += copy_latency();
    }
    swap_pedals(me);
    latency_of[me][object] = latency;
    stereo = stereo && stereo_ok && right_at;
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
        ST32(samples + 4u * (uint32_t)i, (uint32_t)(stereo || stereo_ok ? left[i] : (int32_t)(((int64_t)left[i] + right[i]) >> 1)));
        if (stereo)
            ST32(right_at + 4u * (uint32_t)i, (uint32_t)right[i]);
    }
    return stereo;
}

/* Whether the copy in use is fed in stereo in this block. */
static int fed_stereo(const struct chain *k)
{
    int amp = 0;
    if (k->how != HR_PEDAL_FED_LINE)
        return k->how == HR_PEDAL_FED_STEREO;
#ifdef HR_PEDAL_SETTINGS
    amp = LD8U(HR_PEDAL_SETTINGS + 2u) && LD8U(HR_PEDAL_SETTINGS + 3u);
#endif
    return !amp && !k->first_ran;
}

void f_dsp_stage_stage(struct hr_cpu *c)
{
    struct chain *k = &chains[in_use];
    const uint32_t stage = c->r[0], samples = c->r[1], count = c->r[2];
    const int stereo = fed_stereo(k);
    uint32_t i;
#ifdef HR_SPLIT_INPUT
    if (stage == 0 && k->input_bank)
        input_gain(k, c->sp);
#endif
    if (stage == 0 && k->how != HR_PEDAL_FED_NONE && count == HR_PEDAL_FRAMES)
        for (i = 0; i < HR_PEDAL_FRAMES; ++i)
            ST32(samples + 4u * i, (uint32_t)(stereo ? k->left[i] : (int32_t)(((int64_t)k->left[i] + k->right[i]) >> 1)));
    k->right_due = stage == 1 && k->how != HR_PEDAL_FED_NONE && stereo;
    k->stage = (int)stage;
    k->first_ran_now = 0;
    {
        const int from = marks_n;
        int pedals[HR_PEDAL_PEDALS];
        uint32_t object;
        for (object = 0; STAND_IMAGE && object < PLACES && marks_n < (int)(sizeof marks / sizeof *marks); ++object)
            if (stand_in(object, pedals) > 0) {         /* to the stage an IR block, whose latency is the branch's */
                const uint32_t at = STAND_TABLE + STAND_OBJECT * object;
                marks[marks_n].pedal = in_use;
                marks[marks_n].object = object;
                marks[marks_n++].word = LD32(at + STAND_IR_WORD);
                ST8(at, STAND_IR);
                ST32(at + STAND_IR_WORD, STAND_MARK);
            }
        f_dsp_stage_stage_translated(c);
        while (marks_n > from) {
            const struct mark *m = &marks[--marks_n];
            ST8(STAND_TABLE + STAND_OBJECT * m->object, STAND_TYPE);
            ST32(STAND_TABLE + STAND_OBJECT * m->object + STAND_IR_WORD, m->word);
        }
    }
    if (stage == 0)
        k->first_ran = k->first_ran_now;
    k->stage = -1;
    k->right_due = 0;
}

/* A copy fed in stereo: its second bank's right side, once the stage has said that none is there yet, before what takes it first:
 * the bank's first block, or a split that begins the bank. */
static void right_in(struct chain *k)
{
    uint32_t i;
    if (!k->right_due)
        return;
    k->right_due = 0;
    for (i = 0; i < HR_PEDAL_FRAMES; ++i)
        ST32(HR_PEDAL_CHAIN_RIGHT + 4u * i, (uint32_t)k->right[i]);
    ST8(HR_PEDAL_CHAIN_RIGHT_VALID, 1u);
}

void f_dsp_stage_stereo_prepare(struct hr_cpu *c)
{
    struct chain *k = &chains[in_use];
#ifdef HR_SPLIT_INPUT
    /* At this call the stage has copied the input into A and B. The logical branch pointers at sp + 96 and + 108
     * account for the swap made to compensate latency. Replace only B, before crossover and any branch effects.
     * Each branch starts mono and may generate stereo of its own. */
    if (k->input_bank && k->input_bank == k->stage + 1 && c->r[1] == 0 && c->r[14] == HR_PEDAL_FRAMES) {
        const uint32_t b = LD32(c->sp + 108u), width = LD8U(STAND_STATE + 9u);
        memcpy(HR_AT(b), k->right, sizeof k->right);
        ST8(STAND_STATE + 9u, 0);
        f_dsp_stage_stereo_prepare_translated(c);
        ST8(STAND_STATE + 9u, width);
        return;
    }
#endif
    right_in(k);
    f_dsp_stage_stereo_prepare_translated(c);
}

/* The block is known by its object (r1): the word at 288 is also where the stage keeps a row that moves to its value, and may
 * have moved from the mark by the time it is read. */
void f_dsp_stage_ir_delay(struct hr_cpu *c)
{
    int k;
    for (k = marks_n - 1; k >= 0; --k)
        if (marks[k].pedal == in_use && STAND_TABLE + STAND_OBJECT * marks[k].object == c->r[1]) {
            c->r[0] = latency_of[in_use][marks[k].object];
            return;
        }
    f_dsp_stage_ir_delay_translated(c);
}

void f_effect_processing_individual(struct hr_cpu *c)
{
    struct chain *k = &chains[in_use];
    if (k->stage == 0)
        k->first_ran_now = 1;
    right_in(k);                                        /* the second bank's first block: its right side is the one fed */
    {
        int pedals[HR_PEDAL_PEDALS], count;
        if (STAND_IMAGE && c->r[2] == HR_PEDAL_FRAMES && (count = stand_in(c->r[0], pedals)) > 0) {   /* a block that stands for a branch */
            const int stereo_ok = LD8U(STAND_STATE + 9u) != 0;
            const uint32_t right_at = stereo_ok ? LD32(STAND_RIGHT_AT) : 0u;
            const int two = nested_play(pedals, count, c->r[0], c->r[1], right_at, right_at && LD8U(HR_PEDAL_CHAIN_RIGHT_VALID), stereo_ok);
            if (stereo_ok)
                ST8(HR_PEDAL_CHAIN_RIGHT_VALID, two ? 1u : 0u);
            c->r[0] = 0;                                /* the time it took, as the application's call says it: none of its own */
            return;
        }
    }
    f_effect_processing_individual_translated(c);
}

void f_biquad_chain_process(struct hr_cpu *c)
{
    struct chain *k = &chains[in_use];
    const uint32_t samples = c->r[0];
    uint32_t i;
    int stereo;
    if (!k->inner)
        f_biquad_chain_process_translated(c);
    stereo = LD8U(HR_PEDAL_CHAIN_STEREO) && LD8U(HR_PEDAL_CHAIN_RIGHT_VALID);
    k->held_stereo = stereo;
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
        k->held_left[i] = (int32_t)LD32(samples + 4u * i);
        k->held_right[i] = stereo ? (int32_t)LD32(HR_PEDAL_CHAIN_RIGHT + 4u * i) : k->held_left[i];
    }
    k->held = 1;
}
#endif

int hr_pedal_has_split_input(void)
{
#ifdef HR_SPLIT_INPUT
    return 1;
#else
    return 0;
#endif
}

int hr_pedal_input_block(const int32_t *in, const int32_t *second, int32_t *left, int32_t *right)
{
    int32_t mix[HR_PEDAL_FRAMES];
    int bank = 0;
    hr_pedal_feed(HR_PEDAL_FED_NONE, NULL, NULL);       /* this copy may have followed another one in a previous preset */
#ifdef HR_SPLIT_INPUT
    if (second && hr_memory && !fault && (bank = input_bank()) > 0) {
        struct chain *k = &chains[in_use];
        k->input_bank = bank;
        input_filters(k, second);
        hr_pedal_block(in, left, right);
        k->input_bank = 0;
        return 1;
    }
#endif
    if (second) {                                       /* two empty branches meet at unity, before any shared effects */
        for (int i = 0; i < HR_PEDAL_FRAMES; ++i)
            mix[i] = (in[i] + second[i]) >> 1;
        in = mix;
    }
    hr_pedal_block(in, left, right);
    return bank >= 0;
}

int hr_pedal_in_use(void)
{
    return in_use;
}

void hr_pedal_midi_out(void (*send)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
    int k;
#ifdef HR_PEDAL_MIDI_LINK
    midi_send = send;
    midi_send_to = to;
#else
    (void)to;
#endif
    midi_fresh = send != 0;                             /* every pedal's link is new */
    for (k = 0; k < HR_PEDAL_PEDALS; ++k)
        kept[k].midi_fresh = send != 0;
}

#ifdef HR_PEDAL_MAIN
/* A function of the application called from within the application: on the caller's stack, below what the caller has there. */
static uint32_t inner(struct hr_cpu *c, void (*function)(struct hr_cpu *), uint32_t a)
{
    struct hr_cpu own = *c;
    own.r[0] = a;
    own.sp = c->sp - 256u;
    own.rets = HR_PEDAL_RETURN;
    function(&own);
    return own.r[0];
}

/* The change of the processor's clock (r0: the rate in MHz, r1: not 0 to set it even when it seems set). On a pedal it stops
 * the sound, programs the chip's clock, waits for it, and starts the sound again in its mode. A Pi has no clock of the pedal's
 * to set: what the application keeps of a change that went well is kept, in its order and with its answers (0 done, -1 the
 * sound did not stop, -3 a rate it does not take): the rate and a sixth of it in the settings, the sound's input path and its
 * time budget made for that rate, the mark that the clock was set. Not the record of the clock that a pedal writes into its
 * flash, nor the priorities of its interrupts. */
void f_cpu_clock_set_clock_rate(struct hr_cpu *c)
{
    const uint32_t rate = c->r[0], forced = c->r[1], set = LD8U(HR_PEDAL_STATE + 680u);
    uint32_t mode, answer = 0;
    ST32(HR_PEDAL_SETTINGS + 84u, rate);
    if (set && LD32(HR_PEDAL_SETTINGS + 44u) == rate) {
        c->r[0] = 0;
        return;
    }
    mode = LD32(HR_PEDAL_STATE + 280u);
    if (!forced && !set && !mode) {
        ST32(HR_PEDAL_SETTINGS + 44u, rate);
        ST32(HR_PEDAL_SETTINGS + 68u, rate / 6u);
        inner(c, f_audio_task_set_input, inner(c, f_dsp_audio_path_input, 0));
        c->r[0] = 0;
        return;
    }
    if (mode)
        inner(c, f_mode_and_settings_mode_service, 0);
    if (LD32(HR_PEDAL_STATE + 280u))
        answer = 0xFFFFFFFFu;
    else if (rate - 300u >= 101u)
        answer = 0xFFFFFFFDu;
    else {
        ST32(HR_PEDAL_SETTINGS + 44u, rate);
        ST32(HR_PEDAL_SETTINGS + 68u, rate / 6u);
        inner(c, f_audio_task_set_input, inner(c, f_dsp_audio_path_input, 0));
        ST8(HR_PEDAL_STATE + 680u, 1);
    }
    if (mode)
        inner(c, f_mode_and_settings_mode_service, mode);
    c->r[0] = answer;
}

static void main_body(void)
{
    main_cpu.sp = HR_PEDAL_MAIN_STACK;
    main_cpu.rets = HR_PEDAL_RETURN;
    f_main_task_main_task(&main_cpu);
    hr_fault(&main_cpu, "the application's main task returned");
    main_resting = 1;
    swapcontext(&side[MAIN], &side[let_by[MAIN]]);
}
#endif

static void task_body(int n)
{
    if (n)
        f_flash_helpers_second_task(&task_cpu[1]);
    else
        f_audio_task_task(&task_cpu[0]);
    hr_fault(&task_cpu[n], "a task of the application returned");
    swapcontext(&side[n], &side[let_by[n]]);
}

int hr_pedal_flash(const char *path)
{
    ssize_t have;
    if (hr_memory || flash || !(flash = malloc(FLASH)))
        return -1;
    memset(flash, 0xFF, FLASH);
    flash_file = open(path, O_RDWR | O_CREAT, 0600);
    if (flash_file < 0)
        return -1;
    have = pread(flash_file, flash, FLASH, 0);
    if (have < 0 || (have != (ssize_t)FLASH && (memset(flash + have, 0xFF, FLASH - (size_t)have), pwrite(flash_file, flash, FLASH, 0) != (ssize_t)FLASH))) {
        close(flash_file);
        flash_file = -1;
        return -1;
    }
    owners[in_use].flash = flash;
    owners[in_use].file = flash_file;
    return 0;
}

void hr_pedal_library(int owner)
{
    library_of = owner >= 0 && owner < HR_PEDAL_PEDALS && owner != in_use ? owner : -1;
}

int hr_pedal_flash_read(uint32_t at, void *to, uint32_t count)
{
    uint32_t k;
    if (!flash || at > FLASH || count > FLASH - at)
        return -1;
    for (k = 0; k < count; ++k)
        ((uint8_t *)to)[k] = *chip(at + k);
    return 0;
}

int hr_pedal_flash_put(uint32_t at, const void *from, uint32_t count)
{
    uint32_t k;
    if (!flash || at > FLASH || count > FLASH - at)
        return -1;
    for (k = 0; k < count; ++k)
        *chip(at + k) = ((const uint8_t *)from)[k];
    flash_kept(at, count);
    return 0;
}

void hr_pedal_between(void (*block)(void *to), void *to)
{
    between = block ? block : silence_between;
    between_to = to;
}

static int begin(const char *image, int mode, int switched_on);

int hr_pedal_start(const char *image, int mode)
{
    return begin(image, mode, 0);
}

int hr_pedal_switch_on(const char *image)
{
    return begin(image, 2, 1);
}

static int begin(const char *image, int mode, int switched_on)
{
    static const uint32_t top[TASKS] = { HR_PEDAL_TASK_STACK, HR_PEDAL_SECOND_STACK };
    FILE *f = fopen(image, "rb");
    uint32_t head[2];
    int k;
    if (hr_memory)
        return -1;
    hr_memory = calloc(HR_PEDAL_END, 1);
    if (!flash && (flash = malloc(FLASH))) {
        memset(flash, 0xFF, FLASH);                     /* no file was named: a chip that forgets when the program ends */
        owners[in_use].flash = flash;
        owners[in_use].file = -1;
    }
    if (!f || !hr_memory || !flash) {
        fault = "the pedal's memory is not there (the image, or room for it)";
        return -1;
    }
    while (fread(head, 4, 2, f) == 2)
        if (head[1] > HR_PEDAL_END || head[0] > HR_PEDAL_END - head[1] || fread(hr_memory + head[0], 1, head[1], f) != head[1]) {
            fclose(f);
            fault = "the image is not the translator's";
            return -1;
        }
    fclose(f);
    pool_begin();
    for (k = 0; k < PLACES; ++k)
        type_at[k] = -1;
    for (k = 0; k < TASKS; ++k) {
        char *own = malloc(OWN_STACK);
        if (!own) {
            fault = "no room for a task";
            return -1;
        }
        task_cpu[k].sp = top[k];
        task_cpu[k].rets = HR_PEDAL_RETURN;
        getcontext(&side[k]);
        side[k].uc_stack.ss_sp = own;
        side[k].uc_stack.ss_size = OWN_STACK;
        side[k].uc_link = &side[CALLER];
        makecontext(&side[k], (void (*)(void))task_body, 1, k);
    }
    {
        char *own = malloc(OWN_STACK);
        if (!own) {
            fault = "no room for the console";
            return -1;
        }
        getcontext(&side[LINE]);
        side[LINE].uc_stack.ss_sp = own;
        side[LINE].uc_stack.ss_size = OWN_STACK;
        side[LINE].uc_link = &side[CALLER];
        makecontext(&side[LINE], line_body, 0);
    }
#ifdef HR_PEDAL_ACCELERATED
    /* No accelerator here: the application is told so, and does the capture's last stage itself, which it can; its result
     * is then there 64 frames sooner than the accelerator's would be, and the same. (Were the word left as it is, the stage
     * would be done where the application hands it over: HR_PEDAL_SUBMIT, below.) */
    ST32(HR_PEDAL_ACCELERATED, 0);
#endif
#ifdef HR_PEDAL_CAB_ACCELERATED
    /* The same for the cab block's transforms: the application has them in software too, and takes that way from the
     * cab's first block instead of after waiting in vain for the accelerator. */
    ST32(HR_PEDAL_CAB_ACCELERATED, 0);
#endif
    go_on(0);                                           /* each task to its first wait */
    go_on(1);
#ifdef HR_PEDAL_MAIN
    if (switched_on) {
        /* The application's main task does the start itself, as on a pedal that is switched on, and then its loop, a turn
         * every tick or more (hr_pedal_turn). Blocks of silence go by while it starts, for the time it counts, up to the
         * mode it plays in: then the program's own blocks. The switches' pins read as released, as the pull-ups hold them
         * on a pedal that nobody presses. */
        char *own = malloc(OWN_STACK);
        if (!own) {
            fault = "no room for the main task";
            return -1;
        }
        for (k = 0; k < 3; ++k) {
            const uint32_t port = LD32(HR_PEDAL_SWITCH_PORTS + 4u * (uint32_t)k), pin = LD8U(HR_PEDAL_SWITCH_PINS + (uint32_t)k);
            if (port && port <= HR_PEDAL_END - 8u && pin < 32u)
                ST32(port + 4u, LD32(port + 4u) | 1u << pin);
        }
        getcontext(&side[MAIN]);
        side[MAIN].uc_stack.ss_sp = own;
        side[MAIN].uc_stack.ss_size = OWN_STACK;
        side[MAIN].uc_link = &side[CALLER];
        makecontext(&side[MAIN], main_body, 0);
        /* The image is the memory of the checks' simulated pedal, whose panel check has the sound's mode at 1 (its scan on); a
         * pedal is switched on with 0 there, and its main task sets the mode itself. */
        ST32(HR_PEDAL_STATE + 280u, 0);
        main_on = 1;
        main_until = LD32(HR_PEDAL_TICKS);
        for (k = 0; !fault && !LD32(HR_PEDAL_STATE + 280u); ++k) {
            if (k == START_BLOCKS) {
                fault = "the application's main task did not start its sound";
                break;
            }
            hr_pedal_turn(0, 0);
            silence_between(0);
        }
        for (k = 0; k < 4; ++k)
            call(f_ram_callbacks_output_block, 0, HR_PEDAL_OUT, 8 * HR_PEDAL_FRAMES);
        return fault ? -1 : 0;
    }
#endif
#ifdef HR_PEDAL_SWITCH_ON
    if (switched_on) {                                  /* the main task's start, in its order (hr_pedal_table.h) */
        HR_PEDAL_SWITCH_ON(call)
    }
#else
    (void)switched_on;                                  /* a table of before the start was in it */
#endif
    if (call(f_mode_and_settings_mode_service, (uint32_t)mode, 0, 0) && !fault)
        fault = "the application's mode service refuses the mode";
    /* the output callback gives frames only after it was asked five times: four are asked now, and a block comes out with itself */
    for (k = 0; k < 4; ++k)
        call(f_ram_callbacks_output_block, 0, HR_PEDAL_OUT, 8 * HR_PEDAL_FRAMES);
    return fault ? -1 : 0;
}

void hr_pedal_block(const int32_t *in, int32_t *left, int32_t *right)
{
    int i;
    chains[in_use].held = 0;
    chains[in_use].stage = -1;
    if (fault || !hr_memory) {
        memset(left, 0, HR_PEDAL_FRAMES * sizeof *left);
        memset(right, 0, HR_PEDAL_FRAMES * sizeof *right);
        return;
    }
#ifdef HR_PEDAL_CLOCK
    {
        /* The pedal's clock goes on with the blocks, a sixth of the processor's rate: nothing else counts it here. The rate is
         * the one the main task set where it runs (the settings + 44), the image's otherwise. */
        uint32_t step = HR_PEDAL_CLOCK_STEP;
#ifdef HR_PEDAL_MAIN
        const uint32_t mhz = LD32(HR_PEDAL_SETTINGS + 44u);
        if (main_on && mhz >= 100u && mhz <= 1000u)
            step = (uint32_t)((uint64_t)mhz * 1000000u / 6u * HR_PEDAL_FRAMES / 48000u);
#endif
        ST32(HR_PEDAL_CLOCK, LD32(HR_PEDAL_CLOCK) + step);
    }
#endif
    frames_gone += HR_PEDAL_FRAMES;
#ifdef HR_PEDAL_MAIN
    if (main_on && (tick_frames += HR_PEDAL_FRAMES) >= 480u) {     /* the pedal's timer: a tick every ten milliseconds */
        tick_frames -= 480u;
        ST32(HR_PEDAL_TICKS, LD32(HR_PEDAL_TICKS) + 1u);
    }
    if (!main_on)                                       /* with the main task the application's own tuner listens */
#endif
        hr_tune_feed(&tune, in, HR_PEDAL_FRAMES);
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
        ST32(HR_PEDAL_IN + 8u * (uint32_t)i, (uint32_t)in[i]);
        ST32(HR_PEDAL_IN + 8u * (uint32_t)i + 4u, 0);
    }
    budget_kept();
    between_call(f_ram_callbacks_input_block, HR_PEDAL_IN);
    go_on(0);
    /* On a pedal the second processor does what the sound task left to it while the first goes on. Here it does it behind
     * the sound task's block, so that nothing that asks afterwards finds it still to do (a line that waits for it would
     * count to four million first). */
    if ((LD32(HR_PEDAL_WORK) || LD32(HR_PEDAL_FIRST) != LD32(HR_PEDAL_SECOND)) && idles[1])
        go_on(1);
    memset(HR_AT(HR_PEDAL_OUT), 0, 8 * HR_PEDAL_FRAMES);
    between_call(f_ram_callbacks_output_block, HR_PEDAL_OUT);
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {             /* 24 bits in a word: the sign is brought up */
        left[i] = (int32_t)(LD32(HR_PEDAL_OUT + 8u * (uint32_t)i) << 8) >> 8;
        right[i] = (int32_t)(LD32(HR_PEDAL_OUT + 8u * (uint32_t)i + 4u) << 8) >> 8;
    }
    if (chains[in_use].held)                            /* its banks ran: a copy it did not play nested in this block is free */
        for (i = 0; i < HR_PEDAL_PEDALS; ++i)
            if (nested_by[i] == in_use && nested_when[i] != blocks_of[in_use])
                nested_by[i] = -1;
    ++blocks_of[in_use];
}

static const struct hr_pedal_effect *effect_of(int type)
{
    unsigned k;
    for (k = 0; k < sizeof hr_pedal_effects / sizeof *hr_pedal_effects; ++k)
        if (hr_pedal_effects[k].type == type)
            return &hr_pedal_effects[k];
    return 0;
}

int hr_pedal_type(const char *name)
{
    unsigned k;
    for (k = 0; k < sizeof hr_pedal_effects / sizeof *hr_pedal_effects; ++k)
        if (!strcmp(hr_pedal_effects[k].name, name))
            return hr_pedal_effects[k].type;
    return -1;
}

const char *hr_pedal_name(unsigned index)
{
    return index < sizeof hr_pedal_effects / sizeof *hr_pedal_effects ? hr_pedal_effects[index].name : 0;
}

int hr_pedal_effect(int path, int type)
{
    int place;
    if (!hr_memory || fault || !effect_of(type) || path < 0 || path > 1)
        return -1;
    place = (int)call(f_effect_setup_create, (uint32_t)path, 99, (uint32_t)type);
    if (place >= 0 && place < PLACES)
        type_at[place] = type;
    return fault ? -1 : place;
}

int hr_pedal_set(int place, const char *name, int value)
{
    const struct hr_pedal_effect *e = place >= 0 && place < PLACES ? effect_of(type_at[place]) : 0;
    int k;
    if (!e || fault)
        return -1;
    for (k = 0; k < 7 && e->rows[k].name; ++k)
        if (!strcmp(e->rows[k].name, name)) {
            call(f_effect_parameter_lifecycle_parameter_commit, (uint32_t)place, (uint32_t)e->rows[k].row, (uint32_t)value);
            return fault ? -1 : 0;
        }
    return -1;
}

/* A side that the sound comes before (the console's, or the main task) goes on, between blocks, until DONE is set: the line's
 * end, or the main task's rest at its delay. */
static int on_side(int n, int *done, void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
    said = hear;
    said_to = to;
    in_line = 1;
    *done = 0;
    memset(&out, 0, sizeof out);
    while (!*done && !fault) {
        hr_due = 0;
        if (slice)
            slice(1, slice_to);
        go_on(n);
        if (slice)
            slice(0, slice_to);
        hr_due = 0;                                     /* the block that goes by now is not asked to give way */
        if (!*done)
            between(between_to);                        /* a block was due, or the side waits for one: it goes by, and the side goes on */
    }
    hr_due = 0;
    in_line = 0;
    said = 0;
    return fault ? -1 : 0;
}

/* The console's side does its work, between blocks, up to its end. */
static int on_line(void (*work)(void), void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
    line_work = work;
    return on_side(LINE, &line_done, hear, to);
}

int hr_pedal_line(const char *text, void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
    size_t length = strlen(text);
    if (!hr_memory || fault || length >= HR_PEDAL_TEXT_ROOM)
        return -1;
#if defined(HR_PEDAL_TUNER_OPEN) && defined(HR_PEDAL_TUNER_REF)
    /* The tuner's note: without the main task (a table of before it), the application's own TUNE hears nothing (its tuner
     * works in the main task's loop), so while its tuner is open hrtune.c answers, in its words and with its reference. */
    if (!main_on && !strcmp(text, "TUNE") && LD8U(HR_PEDAL_TUNER_OPEN)) {
        char line[200];
        float reference;
        const uint32_t word = LD32(HR_PEDAL_TUNER_REF);
        size_t n;
        memcpy(&reference, &word, 4);
        n = hr_tune_line(&tune, reference >= 415.0f && reference <= 466.0f ? reference : 440.0, line, sizeof line);
        if (hear)
            hear((const uint8_t *)line, (unsigned)n, to);
        return 0;
    }
#endif
    /* the line in a clean buffer: the application cuts it at its first space, and reads what stands behind its end */
    memset(HR_AT(HR_PEDAL_TEXT), 0, HR_PEDAL_TEXT_ROOM);
    memcpy(HR_AT(HR_PEDAL_TEXT), text, length);
    return on_line(console_work, hear, to);
}

int hr_pedal_turn(void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
#ifdef HR_PEDAL_MAIN
    if (main_on) {                                      /* the main task's next turn, when the ticks it rests for have gone by */
        if (!hr_memory || fault)
            return -1;
        return (int32_t)(LD32(HR_PEDAL_TICKS) - main_until) < 0 ? 0 : on_side(MAIN, &main_resting, hear, to);
    }
#endif
#ifdef HR_PEDAL_TURN
    if (!hr_memory || fault)
        return -1;
    turn_ms = (uint32_t)(frames_gone / 48u);
    return on_line(turn_work, hear, to);
#else
    (void)hear;
    (void)to;
    return 0;
#endif
}

uint32_t hr_pedal_word(uint32_t address)
{
    return hr_memory && address <= HR_PEDAL_END - 4u ? LD32(address) : 0;
}

int hr_pedal_main_rest(uint32_t registers[20])
{
#ifdef HR_PEDAL_MAIN
    if (main_on && main_resting && !fault) {
        memcpy(registers, main_cpu.r, sizeof main_cpu.r);
        registers[16] = main_cpu.sp;
        registers[17] = main_cpu.fc;
        registers[18] = main_cpu.fz;
        registers[19] = main_cpu.rets;
        return (int32_t)(LD32(HR_PEDAL_TICKS) - main_until) >= 0;
    }
#else
    (void)registers;
#endif
    return -1;
}

int hr_pedal_has_transform(void)
{
#ifdef HR_PEDAL_TRANSFORM
    return 1;
#else
    return 0;
#endif
}

const char *hr_pedal_fault(void)
{
    return fault;
}
