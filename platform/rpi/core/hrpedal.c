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
 *   - the place where the helper looks for work: if there is none, it gives way. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ucontext.h>
#include "hr_lift.h"
#include "lifted.h"
#include "hr_pedal_table.h"
#include "hrpedal.h"

enum { TASKS = 2, CALLER = TASKS, OWN_STACK = 16 << 20, PLACES = 16 };

uint8_t *hr_memory;
static struct hr_cpu cpu, task_cpu[TASKS];
static ucontext_t side[TASKS + 1];
static int let_by[TASKS], waits[TASKS], idles[TASKS], running = CALLER;
static uint32_t heap;
static const char *fault;
static int type_at[PLACES];
static void (*said)(const uint8_t *bytes, unsigned count, void *to);    /* who hears what the console answers to the line it has now */
static void *said_to;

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

/* The processor's own instructions: one core, whose number is 0, and no interrupts. */
void hr_system(struct hr_cpu *c, const char *what)
{
    unsigned n;
    if (sscanf(what, "r%u = cnum", &n) == 1 && n < 16)
        c->r[n] = 0;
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

/* The four places where the tasks take turns. */
void hr_hook(struct hr_cpu *c, uint32_t address)
{
    if (address == HR_PEDAL_WAIT) {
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
        if (said && count <= HR_PEDAL_END && at <= HR_PEDAL_END - count)
            said(HR_AT(at), count, said_to);
        c->r[0] = 0;
    } else
        hr_fault(c, "a service of the pedal's system that this program does not do");
}

void hr_call(struct hr_cpu *c, uint32_t address)
{
    unsigned lo = 0, hi = hr_function_count;
    if (address == HR_PEDAL_ALLOCATOR) {                /* r0: the bytes that are asked for; the answer: where they are, or 0 */
        uint32_t size = (c->r[0] + 7u) & ~7u, at = heap;
        if (size > HR_PEDAL_HEAP_END - heap) {
            c->r[0] = 0;
            return;
        }
        heap += size;
        c->r[0] = at;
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

static void task_body(int n)
{
    if (n)
        f_flash_helpers_second_task(&task_cpu[1]);
    else
        f_audio_task_task(&task_cpu[0]);
    hr_fault(&task_cpu[n], "a task of the application returned");
    swapcontext(&side[n], &side[let_by[n]]);
}

int hr_pedal_start(const char *image, int mode)
{
    static const uint32_t top[TASKS] = { HR_PEDAL_TASK_STACK, HR_PEDAL_SECOND_STACK };
    FILE *f = fopen(image, "rb");
    uint32_t head[2];
    int k;
    if (hr_memory)
        return -1;
    hr_memory = calloc(HR_PEDAL_END, 1);
    if (!f || !hr_memory) {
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
    heap = HR_PEDAL_HEAP;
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
    go_on(0);                                           /* each to its first wait */
    go_on(1);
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
    if (fault || !hr_memory) {
        memset(left, 0, HR_PEDAL_FRAMES * sizeof *left);
        memset(right, 0, HR_PEDAL_FRAMES * sizeof *right);
        return;
    }
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {
        ST32(HR_PEDAL_IN + 8u * (uint32_t)i, (uint32_t)in[i]);
        ST32(HR_PEDAL_IN + 8u * (uint32_t)i + 4u, 0);
    }
    call(f_ram_callbacks_input_block, 0, HR_PEDAL_IN, 8 * HR_PEDAL_FRAMES);
    go_on(0);
    memset(HR_AT(HR_PEDAL_OUT), 0, 8 * HR_PEDAL_FRAMES);
    call(f_ram_callbacks_output_block, 0, HR_PEDAL_OUT, 8 * HR_PEDAL_FRAMES);
    for (i = 0; i < HR_PEDAL_FRAMES; ++i) {             /* 24 bits in a word: the sign is brought up */
        left[i] = (int32_t)(LD32(HR_PEDAL_OUT + 8u * (uint32_t)i) << 8) >> 8;
        right[i] = (int32_t)(LD32(HR_PEDAL_OUT + 8u * (uint32_t)i + 4u) << 8) >> 8;
    }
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

int hr_pedal_line(const char *text, void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to)
{
    size_t length = strlen(text);
    if (!hr_memory || fault || length >= HR_PEDAL_TEXT_ROOM)
        return -1;
    /* the line in a clean buffer: the application cuts it at its first space, and reads what stands behind its end */
    memset(HR_AT(HR_PEDAL_TEXT), 0, HR_PEDAL_TEXT_ROOM);
    memcpy(HR_AT(HR_PEDAL_TEXT), text, length);
    said = hear;
    said_to = to;
    call(f_tuner_and_control_records_console_line, HR_PEDAL_TEXT, 0, 0);
    said = 0;
    return fault ? -1 : 0;
}

uint32_t hr_pedal_word(uint32_t address)
{
    return hr_memory && address <= HR_PEDAL_END - 4u ? LD32(address) : 0;
}

const char *hr_pedal_fault(void)
{
    return fault;
}
