/* HyperRig's own effects off the pedal: the same C that the TANK-MINI's firmware has (firmware/ultrarig/mini/product: effects.c, the
 * fx_*.c of its list, thirds.c, harmonizer.c), built for a Linux process, with the little of the pedal's application that this code
 * reads given here as plain data. The first piece of HyperRig for a Raspberry Pi; nothing of it has run on one.
 *
 * Samples are whole numbers as on the pedal: full level is 2^23 in an int32_t, and up to 2^27 comes in and goes out. A block is made
 * with its defaults, a parameter is one of its rows (the names are the console's), and it is run on up to 128 samples at a time, as
 * the pedal's audio task runs it. hr_core_tick() is the pedal's count of blocks of sound: once for each block of the whole chain. */
#ifndef HYPERRIG_RPI_HRCORE_H
#define HYPERRIG_RPI_HRCORE_H
#include <stdint.h>

enum { HR_FIRST_EFFECT = 40, HR_ROWS = 7, HR_BLOCK = 128 };

struct hr_row {
    const char *name;                   /* 0 from the first row that the effect does not have */
    int low, high, normal;
};

struct hr_block;

unsigned hr_effect_count(void);                                 /* the effects of the list, from the id HR_FIRST_EFFECT on */
const char *hr_effect_name(unsigned type);                      /* "?" for an id that nothing has */
int hr_effect_type(const char *name);                           /* the id, or -1 */
void hr_effect_rows(unsigned type, struct hr_row rows[HR_ROWS]);
unsigned hr_effect_memory(unsigned type);                       /* bytes of its memory, the frame's own included */

struct hr_block *hr_block_new(unsigned type);                   /* at its defaults; 0 when the id has nothing or memory is short */
void hr_block_free(struct hr_block *block);
int hr_block_set(struct hr_block *block, const char *name, int value);          /* 0, or -1 when it has no such row; held within the row's ends */
void hr_block_run(struct hr_block *block, int32_t *samples, unsigned count);    /* in place */

void hr_core_tick(void);                                        /* a block of sound has gone by */
void hr_core_tempo(unsigned tenths_of_bpm);                     /* the tap tempo, as the pedal keeps it; 1200 at first */
void hr_core_tuning(float a_hz);                                /* the tuner's A; 440 at first */
#endif
