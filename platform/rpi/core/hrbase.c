/* See hrbase.h. The pedal's memory is one array from the RAM's first address to past the flash's last, so that an address of the
 * pedal is an index (hr_lift.h with HR_MEMORY_DIRECT). The application asks for an effect's memory through an address it keeps
 * in its state: here that address stands for a simple allocator in the space between the pedal's RAM and its flash, where the
 * pedal has nothing. Nothing is given back yet: hr_base_start again empties it. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hr_lift.h"
#include "lifted.h"
#include "hr_base_table.h"
#include "hrbase.h"

enum { BASE = 0x01C00000u, SPAN = 0x00500000u, STACK_TOP = 0x01C7B000u, RETURN = 0x01C70000u, PLACES = 16, OBJECT = 480 };

uint8_t *hr_memory;
static struct hr_cpu cpu;
static uint32_t heap;
static const char *fault;
static int type_at[PLACES];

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

void hr_call(struct hr_cpu *c, uint32_t address)
{
    unsigned lo = 0, hi = hr_function_count;
    if (address == HR_BASE_ALLOCATOR) {                 /* r0: the bytes that are asked for; the answer: where they are, or 0 */
        uint32_t size = (c->r[0] + 7u) & ~7u, at = heap;
        if (size > HR_BASE_HEAP_END - heap) {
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
    cpu.sp = STACK_TOP;
    cpu.rets = RETURN;
    function(&cpu);
    return cpu.r[0];
}

int hr_base_start(const char *image)
{
    FILE *f = fopen(image, "rb");
    uint32_t head[2];
    int k;
    if (!f)
        return -1;
    if (!hr_memory)
        hr_memory = malloc(SPAN);
    if (!hr_memory) {
        fclose(f);
        return -1;
    }
    memset(hr_memory, 0, SPAN);
    while (fread(head, 4, 2, f) == 2)
        if (head[0] < BASE || head[0] - BASE + head[1] > SPAN || fread(hr_memory + (head[0] - BASE), 1, head[1], f) != head[1]) {
            fclose(f);
            return -1;
        }
    fclose(f);
    memset(&cpu, 0, sizeof cpu);
    heap = HR_BASE_HEAP;
    fault = 0;
    for (k = 0; k < PLACES; ++k)
        type_at[k] = -1;
    return 0;
}

unsigned hr_base_count(void)
{
    return sizeof hr_base_effects / sizeof *hr_base_effects;
}

const char *hr_base_name(unsigned index)
{
    return index < hr_base_count() ? hr_base_effects[index].name : "?";
}

static const struct hr_base_effect *effect_of(int type)
{
    unsigned k;
    for (k = 0; k < hr_base_count(); ++k)
        if (hr_base_effects[k].type == type)
            return &hr_base_effects[k];
    return 0;
}

int hr_base_type(const char *name)
{
    unsigned k;
    for (k = 0; k < hr_base_count(); ++k)
        if (!strcmp(hr_base_effects[k].name, name))
            return hr_base_effects[k].type;
    return -1;
}

int hr_base_new(int type)
{
    int place;
    if (!hr_memory || fault || !effect_of(type))
        return -1;
    place = (int)call(f_effect_setup_create, 0, 99, (uint32_t)type);
    if (place >= 0 && place < PLACES)
        type_at[place] = type;
    return fault ? -1 : place;
}

int hr_base_set(int place, const char *name, int value)
{
    const struct hr_base_effect *e = place >= 0 && place < PLACES ? effect_of(type_at[place]) : 0;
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

void hr_base_run(int place, int32_t *samples, unsigned count)
{
    if (place < 0 || place >= PLACES || type_at[place] < 0 || fault || count > 128)
        return;
    memcpy(HR_AT(HR_BASE_SAMPLES), samples, count * sizeof *samples);
    call(f_effect_processing_dispatch, HR_BASE_OBJECTS + (uint32_t)(OBJECT * place), HR_BASE_SAMPLES, count);
    memcpy(samples, HR_AT(HR_BASE_SAMPLES), count * sizeof *samples);
}

void hr_base_tick(void)
{
    if (hr_memory)
        ST32(HR_BASE_CLOCK, LD32(HR_BASE_CLOCK) + 1u);
}

const char *hr_base_fault(void)
{
    return fault;
}
