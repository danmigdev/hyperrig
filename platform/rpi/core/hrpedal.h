/* The pedal's whole sound path and its console off the pedal: its sound task with the chain of its own effects, the capture and
 * what stands behind it, and the lines that an editor sends, as the application has them. Nothing of it is written again:
 * tools/lift_base_pedal.py turns the application's code, as it was built for the pedal, into C that does the same arithmetic
 * step for step, and hrpedal.c runs that C on a copy of the pedal's memory, block for block, as the pedal's converter and its
 * system drive it. What comes out is compared with the checks' simulator by tools/lift_check_sound.py and
 * tools/lift_check_console.py.
 *
 * This file and hrpedal.c are HyperRig's; the translated code keeps the application's licence and notice and is not in Git.
 * In a build only when the Makefile is given PEDAL=FOLDER. One thread. Linux (it uses the contexts of ucontext.h). */
#ifndef HYPERRIG_RPI_HRPEDAL_H
#define HYPERRIG_RPI_HRPEDAL_H
#include <stdint.h>

enum { HR_PEDAL_FRAMES = 128, HR_PEDAL_PEDALS = 24 };   /* a block of the pedal; how many pedals a program may run */
/* The Pi's time for a block's effects in the application's ticks (the pedal's budget without its AMP, at 396 MHz, four times
 * over: on a Pi 4 that is a block's worth, measured with hr_pedal), and what one AMP's capture takes of it (some 210 of the
 * 2,667 microseconds of a block of 128 frames, with room). The copies of one chain share it. */
#define HR_PEDAL_LINE_TICKS 602792u
#define HR_PEDAL_AMP_TICKS 90000u

/* The pedal that the calls below are about, from 0, until another is named: each has its own memory, flash, chain and
 * console. Named from the program, never from inside a call of this file (a block between lines may name another, and
 * names the one it found again before it returns). The pedal that was in use. At first it is pedal 0. */
int hr_pedal_use(int pedal);
int hr_pedal_in_use(void);                              /* the pedal in use: whose code runs, or whose lines and blocks come next */

/* Before the start: the pedal's flash chip is this file, a megabyte, made with every bit 1 when it is not there; what the pedal
 * keeps (presets, settings) is kept in it. Without this the chip is in memory only and forgets. 0, or -1. */
int hr_pedal_flash(const char *path);
/* COUNT bytes of the pedal's flash chip from AT (the pedal in use), for what reads the pedal's library beside it (hrnam.c). */
int hr_pedal_flash_read(uint32_t at, void *to, uint32_t count);
/* COUNT bytes put into it at AT as an erase and a program of them would leave them, and kept in its file: for what writes the
 * pedal's library beside it (hrnam.c, hr_nam_keep). 0, or -1. */
int hr_pedal_flash_put(uint32_t at, const void *from, uint32_t count);

/* Copies in series, one chain longer than a pedal's: before each hr_pedal_block of a copy fed by the one before it, how it is fed
 * and with what (128 samples a side, the application's own scale: what hr_pedal_held gave of that copy). HR_PEDAL_FED_MONO: LEFT
 * in place of the sound where the first bank begins (for a copy whose first bank or AMP plays; the caller makes the mean of two
 * sides). HR_PEDAL_FED_STEREO: LEFT there (the first bank empty, the AMP off) and RIGHT as the second bank's right side.
 * HR_PEDAL_FED_LINE: one or the other as the copy is: in stereo while its first bank does nothing and its AMP is off, else
 * mono. HR_PEDAL_FED_NONE: the card's input, as a pedal. Kept until it is given again. */
enum { HR_PEDAL_FED_NONE, HR_PEDAL_FED_MONO, HR_PEDAL_FED_STEREO, HR_PEDAL_FED_LINE };
void hr_pedal_feed(int how, const int32_t *left, const int32_t *right);
/* 1: the copy in use is not the last of its chain: the global EQ is the last copy's, and is not run here. */
void hr_pedal_inner(int inner);
/* The copy in use has the library (the capture and IR slots of the flash) of pedal OWNER, the first copy of its line; -1, or
 * itself: its own. */
void hr_pedal_library(int owner);
/* What the copy in use held behind its second bank and the global EQ in its last block, both sides (the left twice where the
 * sound was mono there), at the application's scale. 0, or -1 when the block did not get there (its banks paused, a tuner's
 * mute): then its output is what goes on. */
int hr_pedal_held(int32_t *left, int32_t *right);

/* Nested copies (core/hrpedal.c): a branch of a split that copies of its own play, through an EQ block of the split that stands
 * for it and says which copies of the line they are. hr_pedal_lane: the COUNT copies PEDALS of one line, in the line's order
 * (the first one's pedal names the line); given again when the line's copies change. hr_pedal_nested: 1 while PEDAL plays
 * nested, inside another copy's block: it is not to be played in the line's series. Those copies are inner (hr_pedal_inner). */
void hr_pedal_lane(const int *pedals, int count);
int hr_pedal_nested(int pedal);

/* What makes a block go by while a line of the console waits for the sound task (it calls hr_pedal_block once): a program
 * with a sound card gives its own; unless given, a block of silence goes by. */
void hr_pedal_between(void (*block)(void *to), void *to);

/* A line of the console can be long, and the sound must not wait for it. A program with a clock gives it here: it is called
 * with 1 before a line goes on and with 0 behind it, and calls hr_pedal_due() (from another thread too) when the next block
 * is about to be due; the line then gives way, a block goes by (hr_pedal_between), and the line goes on. Without a clock a line
 * is done in one piece, but for the blocks it waits for itself. */
void hr_pedal_slice(void (*clock)(int on, void *to), void *to);
void hr_pedal_due(void);

/* How often a line that was asked gave way to the sound (the first number), and how often it did not because the application
 * keeps the sound out where the line was: its processor's lock, its interrupts off, the sound paused, the second processor
 * held, the lock around the flash taken. Counted at each place where the line looked. */
enum { HR_PEDAL_WAYS = 6 };
void hr_pedal_ways(unsigned long counts[HR_PEDAL_WAYS]);

/* The pedal's memory from the image that the translator wrote, the sound task up to its first wait, and the pedal's mode:
 * 2 is the one it plays in, 1 passes the input through. 0, or -1 with hr_pedal_fault() saying why. Once. */
int hr_pedal_start(const char *image, int mode);

/* The same, as a pedal that is switched on. Where the table has the application's main task (HR_PEDAL_MAIN), the main task
 * runs: its start, as on a pedal, with blocks of silence going by for the time it counts, up to the mode it sets (the
 * preset the pedal starts with, playing), and then its loop, a turn at each hr_pedal_turn. With a table of before that,
 * what the main task does at its start as far as it is the sound's and the kept things' (the default of the high-pass, the
 * start of the sound's processing, the load of the kept settings, HyperRig's own start, the preset the pedal starts with:
 * tools/lift_check_console.py, START), then the playing mode. With hr_pedal_flash() before it, the pedal comes back with
 * what it kept. Once, instead of hr_pedal_start. */
int hr_pedal_switch_on(const char *image);

/* One block: 128 samples in (whole numbers of 24 bits), 128 out for each of the two outputs. */
void hr_pedal_block(const int32_t *in, int32_t *left, int32_t *right);
/* At the head of a line, a pair of physical inputs feeds branches A and B of a leading split. Without a leading split
 * the two inputs meet before the first block. A null second input is the ordinary mono path. Returns zero only
 * when both jacks should also be passed to the next copy because this one contains no blocks. */
int hr_pedal_input_block(const int32_t *in, const int32_t *second, int32_t *left, int32_t *right);
int hr_pedal_has_split_input(void);

int hr_pedal_type(const char *name);                    /* the application's number of an effect of its list, or -1 */
const char *hr_pedal_name(unsigned index);              /* the names of the list, 0 behind the last */
/* A new effect at the end of the first (path 0) or the second (path 1) chain, between two blocks: its place (0 to 15), or what
 * the application answers when it does not make it (less than 0). */
int hr_pedal_effect(int path, int type);
/* A parameter by the name the pedal's console has for it. 0, or -1 when the effect has none of that name. */
int hr_pedal_set(int place, const char *name, int value);

/* A line of the pedal's console, as the editor sends it, without its end of line; between two blocks. What the application
 * answers is given to hear, in the pieces the application sends it in, before this returns. 0, or -1 when the line is too
 * long or the translated code stopped. */
int hr_pedal_line(const char *text, void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to);

/* A turn of the pedal's control, every 10 ms, between two lines: with the main task, its next turn when its ticks have gone by
 * (the control scan with HyperRig's turn, the tuner, the settings and the flash kept, what the pedal tells by itself); without
 * it, what of HyperRig's own turn needs none of the pedal's hardware (MIDI in and out among it). What the application says
 * meanwhile is given to hear. 0, or -1 when the translated code stopped. */
int hr_pedal_turn(void (*hear)(const uint8_t *bytes, unsigned count, void *to), void *to);

/* Where the application's main task rests, when the build has it and hr_pedal_switch_on started it: its registers r0 to r15,
 * sp, the carry, the flag of testset and the address it goes on at, as they stand at its call of the system's delay (r0 is
 * the delay's answer). 1 when its next turn is due, 0 when it rests for more ticks, -1 when no main task rests. For the check
 * that compares its turns with the simulator (tools/lift_check_main.py). */
int hr_pedal_main_rest(uint32_t registers[20]);

/* The way out for the MIDI that the pedal sends (raw MIDI bytes), or 0 for none. The whole state is sent after a new one. */
void hr_pedal_midi_out(void (*send)(const uint8_t *bytes, unsigned count, void *to), void *to);

uint32_t hr_pedal_word(uint32_t address);               /* a word of the pedal's memory, for a program that looks */
int hr_pedal_has_transform(void);                       /* 1: the chip's transform is done here (hrfft.c), for the effects that need it */
const char *hr_pedal_fault(void);                       /* 0, or why the translated code stopped: then nothing of it can be trusted */
#endif
