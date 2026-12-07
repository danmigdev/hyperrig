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

enum { HR_PEDAL_FRAMES = 128 };                          /* a block of the pedal */

/* Before the start: the pedal's flash chip is this file, a megabyte, made with every bit 1 when it is not there; what the pedal
 * keeps (presets, settings) is kept in it. Without this the chip is in memory only and forgets. 0, or -1. */
int hr_pedal_flash(const char *path);

/* What makes a block go by while a line of the console waits for the sound task (it calls hr_pedal_block once): a program
 * with a sound card gives its own; unless given, a block of silence goes by. */
void hr_pedal_between(void (*block)(void *to), void *to);

/* The pedal's memory from the image that the translator wrote, the sound task up to its first wait, and the pedal's mode:
 * 2 is the one it plays in, 1 passes the input through. 0, or -1 with hr_pedal_fault() saying why. Once. */
int hr_pedal_start(const char *image, int mode);

/* One block: 128 samples in (whole numbers of 24 bits), 128 out for each of the two outputs. */
void hr_pedal_block(const int32_t *in, int32_t *left, int32_t *right);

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

uint32_t hr_pedal_word(uint32_t address);               /* a word of the pedal's memory, for a program that looks */
const char *hr_pedal_fault(void);                       /* 0, or why the translated code stopped: then nothing of it can be trusted */
#endif
