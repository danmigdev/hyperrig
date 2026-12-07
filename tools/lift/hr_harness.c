/* Runs translated functions of the application (tools/lift_listing.py) on the pedal's memory, for the comparison with the
 * simulator (tools/lift_check_functions.py). The memory is one array from the RAM's first address to past the flash's last,
 * so an address of the pedal is an index. HyperRig code.
 *
 *     hr_harness IMAGE.bin CASES.txt
 *
 * A line of CASES.txt: the function's address, sixteen registers, sp, rets (hexadecimal). For each case the memory starts as the
 * image; the answer is the registers, sp, and every word of the RAM that is other than it was. */
#include <stdio.h>
#include <stdlib.h>
#include "hr_lift.h"
#include "lifted.h"

enum { BASE = 0x01C00000u, RAM = 0x00080000u, SPAN = 0x00500000u };

uint8_t *hr_memory;
static uint8_t *first;
static const char *fault;

/* The checked way to the memory (built without HR_MEMORY_DIRECT): an address outside the array is a fault of the case. */
uint32_t HR_LD8(uint32_t address)
{
    if (address - BASE >= SPAN) {
        if (!fault)
            fault = "strayed";
        return 0;
    }
    return hr_memory[address - BASE];
}

void HR_ST8(uint32_t address, uint32_t value)
{
    if (address - BASE >= RAM) {
        if (!fault)
            fault = "strayed";
        return;
    }
    hr_memory[address - BASE] = (uint8_t)value;
}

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

void hr_system(struct hr_cpu *c, const char *what)
{
    (void)c;
    (void)what;                                 /* one thread and no interrupts here: the processor's own instructions do nothing */
}

void hr_call(struct hr_cpu *c, uint32_t address)
{
    unsigned lo = 0, hi = hr_function_count;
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

int main(int argc, char **argv)
{
    FILE *f;
    uint32_t head[2], address;
    struct hr_cpu c;
    if (argc != 3)
        return 2;
    hr_memory = calloc(SPAN, 1);
    first = calloc(SPAN, 1);
    f = fopen(argv[1], "rb");
    if (!f || !hr_memory || !first)
        return 2;
    while (fread(head, 4, 2, f) == 2) {
        if (head[0] < BASE || head[0] - BASE + head[1] > SPAN || fread(first + (head[0] - BASE), 1, head[1], f) != head[1])
            return 2;
    }
    fclose(f);
    f = fopen(argv[2], "r");
    if (!f)
        return 2;
    while (fscanf(f, "%x", &address) == 1) {
        uint32_t k;
        for (k = 0; k < 16; ++k)
            if (fscanf(f, "%x", &c.r[k]) != 1)
                return 2;
        if (fscanf(f, "%x %x", &c.sp, &c.rets) != 2)
            return 2;
        c.fc = c.fz = 0;
        memcpy(hr_memory, first, RAM);
        fault = 0;
        hr_call(&c, address);
        printf("%x", address);
        for (k = 0; k < 16; ++k)
            printf(" %x", c.r[k]);
        printf(" %x", c.sp);
        for (k = 0; k < RAM; k += 4)
            if (memcmp(hr_memory + k, first + k, 4))
                printf(" %x:%x", BASE + k, LD32(BASE + k));
        printf(" | %s\n", fault ? fault : "-");
    }
    return 0;
}
