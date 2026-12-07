/* The effects that the pedal's application has of its own (chorus, delays, reverbs and the rest), off the pedal: the application's
 * code translated to C (tools/lift_base_effects.py writes it; it is not kept in Git), run on a copy of the pedal's memory. The
 * samples are the pedal's, which tools/lift_check_effect.py compares with the checks' simulator.
 *
 * This file and hrbase.c are HyperRig's; the translated code they run is the application's and keeps its licence and notice.
 * Built only when the Makefile is given BASE=FOLDER, the folder of the translated files. One thread. */
#ifndef HYPERRIG_RPI_HRBASE_H
#define HYPERRIG_RPI_HRBASE_H
#include <stdint.h>

/* The pedal's memory from the image that the translator wrote (base-image.bin). 0, or -1 when the file is not that. Again: all
 * effects are gone and the memory is as at the start. */
int hr_base_start(const char *image);

unsigned hr_base_count(void);                           /* the effects of the table */
const char *hr_base_name(unsigned index);
int hr_base_type(const char *name);                     /* the application's number of the effect, or -1 */

/* A new effect at its defaults: its place (0 to 15), or what the application answers when it does not make it (less than 0). */
int hr_base_new(int type);
/* A parameter by the name the pedal's console has for it. 0, or -1 when the effect has none of that name. The application holds
 * the number within the parameter's ends. */
int hr_base_set(int place, const char *name, int value);
/* Up to 128 samples, in place: whole numbers, 2^23 the full level, as on the pedal. */
void hr_base_run(int place, int32_t *samples, unsigned count);
void hr_base_tick(void);                                /* a block of sound has gone by */

const char *hr_base_fault(void);                        /* 0, or why the translated code stopped: then nothing of it can be trusted */
#endif
