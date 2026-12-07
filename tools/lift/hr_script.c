/* Runs translated functions of the application one after another on one memory, as a session on the pedal does: for the
 * comparison of a whole effect with the simulator (tools/lift_check_effect.py). HyperRig code.
 *
 *     hr_script IMAGE.bin SCRIPT.txt
 *
 * IMAGE.bin: records of an address, a length and that many bytes: the memory as the simulator had it when the session began.
 * SCRIPT.txt, a line each:
 *     call ADDRESS N ARG...     the function at ADDRESS with N numbers in r0 on; the other registers stay as the call before left
 *                               them, sp and rets are the simulator's. Answers "call R0 FAULT" (FAULT is - when all went well)
 *     poke ADDRESS N WORD...    N words into the memory
 *     dump ADDRESS N            answers "dump WORD..."
 *     heap ADDRESS FIRST END    a call of ADDRESS is a request for memory (r0 bytes), answered from FIRST up to END
 *     ram                       answers "ram ADDRESS:WORD..." for every word of the RAM that is other than in the image
 *     time ADDRESS N ARG... COUNT   the call COUNT times over, on the memory as it goes; answers "time NANOSECONDS" for one call
 *     task N ADDRESS STACK      task N (0 or 1) of the application: the function at ADDRESS, which does not return, with
 *                               registers and a stack of its own (STACK is its top)
 *     turns WAIT POST SEMAPHORE SPIN WORD IDLE WORK FIRST SECOND
 *                               where the tasks take turns (see below, at the tasks): the system's wait and post, the
 *                               semaphore of task 1, the place where a task spins until WORD is 0, the place where task 1
 *                               looks for work, which there is when WORK is not 0 or FIRST and SECOND differ. A build with
 *                               --hook of the first two and --hook-at of the other two
 *     resume N                  task N goes on from where it gave way, until it gives way again; answers "resume FAULT"
 *     sends ADDRESS             the console's send (a build with --hook of it): every call answers "sent BYTES", the bytes in hexadecimal
 * Numbers are hexadecimal. */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <ucontext.h>
#include "hr_lift.h"
#include "lifted.h"

/* RAM: what may be stored to and is compared, up to the flash: the pedal's RAM and what lies behind it, where the check's
 * allocator lets a large effect's memory run to, as in the simulator. */
enum { BASE = 0x01C00000u, RAM = 0x00400000u, SPAN = 0x00500000u, STACK_TOP = 0x01C7B000u, RETURN = 0x01C70000u };

uint8_t *hr_memory;
static uint8_t *first;
static const char *fault;
static FILE *trace;

/* A line for each call of a build with --trace: the function and r0 to r3 as it begins, the function, r0 and r1 as it ends. */
void hr_trace(struct hr_cpu *c, uint32_t address, int out)
{
    if (!trace)
        return;
    if (out)
        fprintf(trace, "< %x %x %x\n", address, c->r[0], c->r[1]);
    else
        fprintf(trace, "> %x %x %x %x %x\n", address, c->r[0], c->r[1], c->r[2], c->r[3]);
}

/* A read outside the pedal's RAM and flash gives 0, as the simulator's memory does where nothing was put: the application
 * itself reads such places (an address that is none). They are counted. A store there is a fault. The chip's registers, which
 * lie under REGISTERS, are memory here as they are in the simulator: what was stored is what is read, and 0 before. */
enum { REGISTERS = 0x00200000u };
static unsigned long beyond;
static uint8_t *registers;

uint32_t HR_LD8(uint32_t address)
{
    if (address < REGISTERS)
        return registers[address];
    if (address - BASE >= SPAN) {
        ++beyond;
        return 0;
    }
    return hr_memory[address - BASE];
}

void HR_ST8(uint32_t address, uint32_t value)
{
    if (address < REGISTERS) {
        registers[address] = (uint8_t)value;
        return;
    }
    if (address - BASE >= RAM) {
        if (!fault)
            fault = "strayed";
        return;
    }
    hr_memory[address - BASE] = (uint8_t)value;
}

void hr_watch(struct hr_cpu *c, uint32_t at)
{
    int k;
    if (!trace)
        return;
    fprintf(trace, "@ %x", at);
    for (k = 0; k < 16; ++k)
        fprintf(trace, " %x", c->r[k]);
    fprintf(trace, " %x\n", c->sp);
}

void hr_fault(struct hr_cpu *c, const char *why)
{
    (void)c;
    if (!fault)
        fault = why;
}

/* The address that stands for the allocator, and the memory it gives: each request its own piece, nothing given back. */
static uint32_t allocator, heap, heap_end;

/* The application's tasks: functions that never return and wait at a service of the pedal's system. Here each has its own
 * registers, its own stack in the pedal's memory and its own stack of this program. One of them runs at a time, as on one core;
 * who runs next is decided at four places only, the same way as tools/lift_check_sound.py decides it for the simulator:
 *   - the system's wait: the task gives way to whoever let it go on, and goes on behind the wait when it is let again;
 *   - the system's post of the helper task's semaphore: that task, if it waits, goes on at once, until it gives way;
 *   - the place where a task spins until a word of the memory is 0: if the word is not 0 and the helper idles, the helper goes on;
 *   - the place where the helper looks for work: if there is none, it gives way (it idles).
 * Task 0 is let go on by the script (`resume 0`), task 1 is the helper. */
enum { TASKS = 2, SCRIPT = TASKS, OWN_STACK = 16 << 20 };  /* the C of a traced build keeps much on this program's stack */
static ucontext_t side[TASKS + 1];
static struct hr_cpu task_cpu[TASKS];
static uint32_t task_entry[TASKS];
static int let_by[TASKS], made[TASKS], waits[TASKS], idles[TASKS], over[TASKS], running = SCRIPT;
static uint32_t wait_at, post_at, helper_semaphore, spin_at, spin_word, idle_at, idle_word, idle_first, idle_second;
static uint32_t send_at;                                /* the console's send, when a script says where it is */

static void task_body(int n)
{
    hr_call(&task_cpu[n], task_entry[n]);
    over[n] = 1;                                        /* it returned, which a task does not: the script is told */
    swapcontext(&side[n], &side[let_by[n]]);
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

/* What a build with --hook or --hook-at leaves to this program. */
void hr_hook(struct hr_cpu *c, uint32_t address)
{
    if (address == wait_at && wait_at) {
        if (running != SCRIPT) {
            waits[running] = 1;
            give_way();
        }
        c->r[0] = 0;                                    /* the wait is over, without a fault */
    } else if (address == post_at && post_at) {
        uint32_t semaphore = c->r[0];
        c->r[0] = 0;
        if (semaphore == helper_semaphore && made[1] && waits[1] && running != 1)
            go_on(1);
    } else if (address == spin_at && spin_at) {
        if (LD32(spin_word) && made[1] && idles[1] && running != 1)
            go_on(1);
    } else if (address == idle_at && idle_at) {
        if (running == 1 && !LD32(idle_word) && LD32(idle_first) == LD32(idle_second)) {
            idles[1] = 1;
            give_way();
        }
    } else if (address == send_at && send_at) {         /* the console sends r1 bytes at r0: they are said, and nothing goes anywhere */
        uint32_t k;
        printf("sent ");
        for (k = 0; k < c->r[1] && k < 4096u; ++k)
            printf("%02x", LD8U(c->r[0] + k));
        printf("\n");
        c->r[0] = 0;
    } else
        hr_fault(c, "a service that this program does not do");
}

/* The processor's own instructions, as the checks' simulated pedal has them: one core, whose number is 0, and no interrupts. */
void hr_system(struct hr_cpu *c, const char *what)
{
    unsigned n;
    if (sscanf(what, "r%u = cnum", &n) == 1 && n < 16)
        c->r[n] = 0;
}

void hr_call(struct hr_cpu *c, uint32_t address)
{
    unsigned lo = 0, hi = hr_function_count, k;
    if (allocator && address == allocator) {            /* r0: the bytes that are asked for; the answer: where they are, or 0 */
        uint32_t size = (c->r[0] + 7u) & ~7u;
        hr_trace(c, address, 0);
        if (size > heap_end - heap)
            c->r[0] = 0;
        else {
            c->r[0] = heap;
            heap += size;
        }
        hr_trace(c, address, 1);
        return;
    }
    for (k = 0; k < hr_stub_count; ++k)
        if (hr_stubs[k].address == address) {
            hr_trace(c, address, 0);
            c->r[0] = hr_stubs[k].value;
            hr_trace(c, address, 1);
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
    else {
        static char which[96];
        if (!fault)
            snprintf(which, sizeof which, "a call through a register to %x, which is no translated function", address);
        hr_fault(c, which);
    }
}

int main(int argc, char **argv)
{
    FILE *f;
    uint32_t head[2], address, n, k, word;
    struct hr_cpu c;
    char what[16];
    if (argc != 3 && argc != 4)
        return 2;
    trace = argc == 4 ? fopen(argv[3], "w") : 0;
    setvbuf(stdout, 0, _IOLBF, 0);                      /* what was answered is there when a call does not come back */
    hr_memory = calloc(SPAN, 1);
    first = calloc(SPAN, 1);
    registers = calloc(REGISTERS, 1);
    f = fopen(argv[1], "rb");
    if (!f || !hr_memory || !first || !registers)
        return 2;
    while (fread(head, 4, 2, f) == 2)
        if (head[0] < BASE || head[0] - BASE + head[1] > SPAN || fread(first + (head[0] - BASE), 1, head[1], f) != head[1])
            return 2;
    fclose(f);
    memcpy(hr_memory, first, SPAN);
    memset(&c, 0, sizeof c);
    f = fopen(argv[2], "r");
    if (!f)
        return 2;
    while (fscanf(f, "%15s", what) == 1) {
        if (!strcmp(what, "call")) {
            if (fscanf(f, "%x %x", &address, &n) != 2 || n > 16)
                return 2;
            for (k = 0; k < n; ++k)
                if (fscanf(f, "%x", &c.r[k]) != 1)
                    return 2;
            c.sp = STACK_TOP;
            c.rets = RETURN;
            fault = 0;
            hr_call(&c, address);
            printf("call %x %s\n", c.r[0], fault ? fault : "-");
        } else if (!strcmp(what, "heap")) {
            if (fscanf(f, "%x %x %x", &allocator, &heap, &heap_end) != 3)
                return 2;
        } else if (!strcmp(what, "task")) {
            uint32_t n, top;
            char *own = malloc(OWN_STACK);
            if (fscanf(f, "%x", &n) != 1 || n >= TASKS || made[n] || fscanf(f, "%x %x", &task_entry[n], &top) != 2 || !own)
                return 2;
            memset(&task_cpu[n], 0, sizeof task_cpu[n]);
            task_cpu[n].sp = top;
            task_cpu[n].rets = RETURN;
            getcontext(&side[n]);
            side[n].uc_stack.ss_sp = own;
            side[n].uc_stack.ss_size = OWN_STACK;
            side[n].uc_link = &side[SCRIPT];
            makecontext(&side[n], (void (*)(void))task_body, 1, (int)n);
            made[n] = 1;
        } else if (!strcmp(what, "turns")) {
            if (fscanf(f, "%x %x %x %x %x %x %x %x %x", &wait_at, &post_at, &helper_semaphore, &spin_at, &spin_word, &idle_at, &idle_word, &idle_first, &idle_second) != 9)
                return 2;
        } else if (!strcmp(what, "sends")) {
            if (fscanf(f, "%x", &send_at) != 1)
                return 2;
        } else if (!strcmp(what, "resume")) {
            uint32_t n;
            if (fscanf(f, "%x", &n) != 1 || n >= TASKS || !made[n] || over[n])
                return 2;
            fault = 0;
            go_on((int)n);
            printf("resume %s\n", over[n] ? "the task returned" : fault ? fault : "-");
        } else if (!strcmp(what, "time")) {
            uint32_t args[16], count, i;
            struct timespec a, b;
            if (fscanf(f, "%x %x", &address, &n) != 2 || n > 16)
                return 2;
            for (k = 0; k < n; ++k)
                if (fscanf(f, "%x", &args[k]) != 1)
                    return 2;
            if (fscanf(f, "%x", &count) != 1 || !count)
                return 2;
            fault = 0;
            clock_gettime(CLOCK_MONOTONIC, &a);
            for (i = 0; i < count; ++i) {
                for (k = 0; k < n; ++k)
                    c.r[k] = args[k];
                c.sp = STACK_TOP;
                c.rets = RETURN;
                hr_call(&c, address);
            }
            clock_gettime(CLOCK_MONOTONIC, &b);
            printf("time %.1f %s\n", ((double)(b.tv_sec - a.tv_sec) * 1e9 + (double)(b.tv_nsec - a.tv_nsec)) / count, fault ? fault : "-");
        } else if (!strcmp(what, "poke")) {
            if (fscanf(f, "%x %x", &address, &n) != 2)
                return 2;
            for (k = 0; k < n; ++k) {
                if (fscanf(f, "%x", &word) != 1 || address + 4 * k - BASE >= RAM)
                    return 2;
                memcpy(hr_memory + (address + 4 * k - BASE), &word, 4);
            }
        } else if (!strcmp(what, "dump")) {
            if (fscanf(f, "%x %x", &address, &n) != 2)
                return 2;
            printf("dump");
            for (k = 0; k < n; ++k)
                printf(" %x", LD32(address + 4 * k));
            printf("\n");
        } else if (!strcmp(what, "ram")) {
            printf("ram");
            for (k = 0; k < RAM; k += 4)
                if (memcmp(hr_memory + k, first + k, 4))
                    printf(" %x:%x", BASE + k, LD32(BASE + k));
            printf("\nbeyond %lu\n", beyond);
        } else
            return 2;
    }
    return 0;
}
