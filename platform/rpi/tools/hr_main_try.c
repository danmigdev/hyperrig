/* The application's main task, turn by turn, with the pedal's memory and flash written before and after the turns that are
 * asked for: what tools/lift_check_main.py compares with the simulator. Not part of `all`.
 *
 *     hr_main_try IMAGE FLASH OUT_FOLDER STEP...
 *
 * The pedal is switched on with its flash in the file FLASH, as hr_service switches it on, and then each STEP in its order:
 *   blocks=N   N blocks of silence, with the main task's turn after every fourth, as the service gives it one every 10 ms;
 *   tone=N     the same with 1 kHz at a quarter of full level going in;
 *   line=TEXT  a line of the console, whose answer is printed;
 *   check      the main task's next turn (blocks go by first until it is due, of the tone when the last step had it), with no
 *              block going by inside it unless the main task waits for the sound: then blocks of silence go by as it waits,
 *              and turn-K.waited says how many (such a turn is not compared: the simulator has no sound to wait for).
 *              Into OUT_FOLDER: turn-K.before and turn-K.after (the pedal's memory below its code: each page of 4,096 bytes that
 *              is not all zeros, its address and its bytes), turn-K.flash and turn-K.flash-after (the flash chip: each page
 *              that is not all ones, its place and its bytes), turn-K.regs (twenty words before the turn, twenty after: r0 to
 *              r15, sp, the carry, the flag of testset, where it goes on) and turn-K.said (what the console sent in the turn);
 *   checks=N   N of those in a row.
 * Runs on a PC or a Pi; it is no test of either. HyperRig code. */
#define _GNU_SOURCE
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrpedal.h"

extern uint8_t *hr_memory;
enum { CODE = 0x02000000, PAGE = 4096, FLASH_SIZE = 0x100000 };

static const char *folder, *flash_path;
static long tone_at;
static int last_tone;                                   /* the last blocks had the tone: the blocks before a checked turn have it too */
static FILE *said;
static unsigned long waited;                            /* blocks that went by inside a checked turn */

static void print_said(const uint8_t *bytes, unsigned count, void *to)
{
    (void)to;
    fwrite(bytes, 1, count, stdout);
}

static void keep_said(const uint8_t *bytes, unsigned count, void *to)
{
    (void)to;
    if (said)
        fwrite(bytes, 1, count, said);
}

static void counted_between(void *to)
{
    static const int32_t silence[HR_PEDAL_FRAMES];
    int32_t left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES];
    (void)to;
    ++waited;
    hr_pedal_block(silence, left, right);
}

static void blocks(long count, int tone)
{
    int32_t in[HR_PEDAL_FRAMES], left[HR_PEDAL_FRAMES], right[HR_PEDAL_FRAMES];
    long b;
    int i;
    for (b = 0; b < count; ++b) {
        for (i = 0; i < HR_PEDAL_FRAMES; ++i, ++tone_at)
            in[i] = tone ? (int32_t)(2097152.0 * sin(2.0 * 3.14159265358979 * 1000.0 * (double)tone_at / 48000.0)) : 0;
        hr_pedal_block(in, left, right);
        if (b % 4 == 3)
            hr_pedal_turn(print_said, 0);
    }
}

static FILE *open_out(int k, const char *what)
{
    char path[4096];
    FILE *f;
    snprintf(path, sizeof path, "%s/turn-%d.%s", folder, k, what);
    if (!(f = fopen(path, "wb"))) {
        fprintf(stderr, "%s cannot be written\n", path);
        exit(1);
    }
    return f;
}

/* Each page of BYTES (SIZE of them) that is not all EMPTY: its place, then its bytes. */
static void write_pages(int k, const char *what, const uint8_t *bytes, uint32_t size, uint8_t empty)
{
    FILE *f = open_out(k, what);
    uint32_t at;
    for (at = 0; at < size; at += PAGE) {
        uint32_t i = 0;
        while (i < PAGE && bytes[at + i] == empty)
            ++i;
        if (i < PAGE && (fwrite(&at, 4, 1, f) != 1 || fwrite(bytes + at, PAGE, 1, f) != 1)) {
            fprintf(stderr, "turn-%d.%s cannot be written\n", k, what);
            exit(1);
        }
    }
    fclose(f);
}

static void write_flash(int k, const char *what)
{
    static uint8_t chip[FLASH_SIZE];
    FILE *in = fopen(flash_path, "rb");
    size_t n = in ? fread(chip, 1, sizeof chip, in) : 0;
    if (in)
        fclose(in);
    if (n != sizeof chip) {
        fprintf(stderr, "the flash's file cannot be read\n");
        exit(1);
    }
    write_pages(k, what, chip, FLASH_SIZE, 0xFF);
}

static void check(int k)
{
    uint32_t before[20], after[20];
    FILE *f;
    int due, n;
    for (n = 0; (due = hr_pedal_main_rest(before)) == 0 && n < 4000; ++n)
        blocks(1, last_tone);
    if (due != 1) {
        fprintf(stderr, "no turn of the main task is due: %s\n", hr_pedal_fault() ? hr_pedal_fault() : "it does not rest");
        exit(1);
    }
    write_pages(k, "before", hr_memory, CODE, 0);
    write_flash(k, "flash");
    said = open_out(k, "said");
    waited = 0;
    hr_pedal_between(counted_between, 0);
    hr_pedal_turn(keep_said, 0);
    hr_pedal_between(0, 0);
    fclose(said);
    said = 0;
    if (hr_pedal_main_rest(after) < 0) {
        fprintf(stderr, "the main task does not rest after its turn: %s\n", hr_pedal_fault() ? hr_pedal_fault() : "?");
        exit(1);
    }
    write_pages(k, "after", hr_memory, CODE, 0);
    write_flash(k, "flash-after");
    if (waited) {
        f = open_out(k, "waited");
        fprintf(f, "%lu\n", waited);
        fclose(f);
    }
    f = open_out(k, "regs");
    if (fwrite(before, 4, 20, f) != 20 || fwrite(after, 4, 20, f) != 20)
        exit(1);
    fclose(f);
    printf("[turn %d written%s]\n", k, waited ? ": it waited for the sound" : "");
}

int main(int argc, char **argv)
{
    int k, turns = 0;
    if (argc < 4)
        return fprintf(stderr, "usage: hr_main_try IMAGE FLASH OUT_FOLDER STEP...\n"), 2;
    flash_path = argv[2];
    folder = argv[3];
    if (hr_pedal_flash(flash_path) || hr_pedal_switch_on(argv[1]))
        return fprintf(stderr, "the pedal does not start: %s\n", hr_pedal_fault() ? hr_pedal_fault() : "its flash"), 1;
    if (hr_pedal_main_rest((uint32_t[20]){ 0 }) < 0)
        return fprintf(stderr, "this pedal has no main task that runs\n"), 1;
    for (k = 4; k < argc; ++k) {
        if (!strncmp(argv[k], "blocks=", 7))
            blocks(atol(argv[k] + 7), last_tone = 0);
        else if (!strncmp(argv[k], "tone=", 5))
            blocks(atol(argv[k] + 5), last_tone = 1);
        else if (!strncmp(argv[k], "line=", 5)) {
            printf("> %s\n", argv[k] + 5);
            hr_pedal_line(argv[k] + 5, print_said, 0);
        } else if (!strcmp(argv[k], "check"))
            check(turns++);
        else if (!strncmp(argv[k], "checks=", 7)) {
            long n = atol(argv[k] + 7);
            while (n-- > 0)
                check(turns++);
        } else
            return fprintf(stderr, "%s: no step of this program\n", argv[k]), 2;
        if (hr_pedal_fault())
            return fprintf(stderr, "the translated code stopped: %s\n", hr_pedal_fault()), 1;
    }
    return 0;
}
