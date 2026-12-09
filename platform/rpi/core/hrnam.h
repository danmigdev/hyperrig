/* A NAM capture as a block of the chain, on a Raspberry Pi (hrnam.c). HyperRig code. */
#ifndef HYPERRIG_HRNAM_H
#define HYPERRIG_HRNAM_H
#include <stdint.h>

#define HR_NAM_TYPE 49u                                 /* the id of the block: the first behind HyperRig's own (40 to 48) */
#define HR_NAM_ROOM 512u                                /* bytes of the pedal's memory for its name and rows */

/* When the pedal starts, in a build that has HyperRig's frame for effects: the name and rows at AT, which nothing else uses, the
 * id put into the list, its stage. Says how many bytes of AT it took. */
uint32_t hr_nam_start(uint32_t at);
#endif
