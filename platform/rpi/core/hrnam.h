/* A NAM capture as a block of the chain, on a Raspberry Pi (hrnam.c). HyperRig code. */
#ifndef HYPERRIG_HRNAM_H
#define HYPERRIG_HRNAM_H
#include <stdint.h>

#define HR_NAM_TYPE 49u                                 /* the id of the block: the first behind HyperRig's own (40 to 48) */
#define HR_NAM_ROOM 512u                                /* bytes of the pedal's memory for its name and rows */
/* What a capture costs in the application's ticks on the Pi, of some 600,000 a block: a capture takes some 210 microseconds of the
 * 2,667 of a block of 128 frames here (measured with hr_pedal on a Pi 4), so six fit with the rest of a chain. The amp, which is a
 * capture too, is charged the same here (core/hrpedal.c, the budget). */
#define HR_NAM_TICKS 90000u

/* When the pedal starts, in a build that has HyperRig's frame for effects: the name and rows at AT, which nothing else uses, the
 * id put into the list, its stage. Says how many bytes of AT it took. */
uint32_t hr_nam_start(uint32_t at);

#define HR_NAM_SLOTS 15u                                /* the library's slots */
#define HR_NAM_MOST 8152u                               /* the bytes of a capture that a slot takes, behind its header */
/* A capture put into slot SLOT of the library of the pedal in use, under NAME (1 to 23 plain letters, no '), as CSAVE keeps one:
 * the slot's header ("TKGC", the length, the CRC-32, a word 0, the name in 24 bytes) and the capture's bytes, the rest of the slot
 * erased (its log of trims too). The amp is not touched. Only an A2-Lite capture whose last four bytes are the CRC-32 of the rest
 * is taken. 0; -1 for the slot, -2 for the name, -3 for what the bytes are, -4 for their CRC, -5 when the flash is not there. */
int hr_nam_keep(uint32_t slot, const char *name, const uint8_t *data, uint32_t count);
/* The CRC-32 of COUNT bytes (the one of zlib and of the editor's crc32). */
uint32_t hr_nam_crc(const uint8_t *data, uint32_t count);
#endif
