/* A level for the application's chorus, flanger, phaser and tremolo: -12 to 12 dB, in whole dB.
 *
 * The four had no level. Each gets one in the first row of its parameters that had no meaning (the chorus and the flanger the
 * seventh, the phaser and the tremolo the sixth; the rows are in the application's table under MINI_PRODUCT). A block that is made
 * has 0 in a row without a name, the knob command holds such a row at 0, and a preset that is read has each of its numbers held
 * within the ends of its row, which for a row without a name are 0 and 0: so no build from before can have left anything but 0
 * there, which is 0 dB. With the row named, the application holds what it reads within -12 and 12 the same way, so a record from
 * elsewhere with a larger number plays at an end of the level. A number beyond the ends that reached a block without passing the
 * application's reading would be 0 dB. A scene keeps the level with the other numbers of the block.
 *
 * The level works on what the block gave: the application's code of the four is left as it is, and effect_processing_individual
 * calls hyperrig_modlevel_sound once for each block, behind the last call of the block's own sound and before its fade for on and
 * off, with the block's samples and, when it was worked in stereo, the other channel's. At 0 dB, with the gain of the block before
 * at 0 dB too, no sample is touched: the sound is that of before, bit for bit. Otherwise the gain goes from where it was to the new
 * one on a straight line over the block, so a knob, a scene or a ramp is not heard as steps; a block that is new, or was off,
 * begins at its level. What comes in is held within 2^27, as the frame of HyperRig's effects holds it (effects.c), and so is what
 * goes out.
 *
 * Its ticks are counted in the room for blocks while a level is not 0 dB (hyperrig_modlevel_cost, in hyperrig_extra_cost): twice
 * for a chorus that is not set to mono and a tremolo that is set to stereo, which may be worked on two channels.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include "effects.h"

enum { BLOCKS = 16, BLOCK = 480, ON = 1, THERE = 2, PARAMETERS = 70, CHORUS = 11, FLANGER, PHASER, TREMOLO, MOST = 12 };
enum { CLOCK = 20, MODE = 10, LIMIT = (1 << 27) - 1 };
enum { COST = 620 };                                      /* ticks of a block of one channel while its level is not 0 dB, as the check measures them, with some over */

extern uint8_t L01c2c220[];                               /* the blocks */
extern uint8_t L01c1f7f0[];                               /* the application's; the word at CLOCK counts the blocks of sound */
extern uint8_t L01c32db0[];                               /* its state of the sound; the byte at MODE is not 0 while a block is worked on two channels */
void hyperrig_modlevel_sound(uint8_t *object, int32_t *left, unsigned count, int32_t *right);
uint32_t hyperrig_modlevel_cost(void);

/* The row of the level, for each of the four. */
TABLE static const uint8_t row_of[] = { 6, 6, 5, 5 };
/* 10 ^ (dB / 20) of 2^16, for -12 to 12 dB. */
TABLE static const int32_t gain_of[2 * MOST + 1] = {
    16462, 18471, 20724, 23253, 26090, 29274, 32846, 36854, 41350, 46396, 52057, 58409,
    65536,
    73533, 82505, 92572, 103868, 116541, 130762, 146717, 164619, 184706, 207243, 232531, 260904,
};

/* Of the block of sound before, for each block of the chain: four bytes each. The clock is kept in 16 bits, so a block that comes
 * back on after 65,536 blocks of sound to the block, some three minutes, is taken for one that went on: it moves to its level over
 * one block, in place of beginning at it. */
static struct {
    uint16_t clock;                                       /* of that block of sound */
    int8_t level;                                         /* at its end, in dB */
    uint8_t known;                                        /* there was one */
} was[BLOCKS];

/* The level of a block of the four, in dB; 0 for what is not within its ends. */
static inline __attribute__((always_inline)) int level_of(const uint8_t *object, unsigned which)
{
    int db = ((const int16_t *)(const void *)(object + PARAMETERS))[row_of[which]];
    return db < -MOST || db > MOST ? 0 : db;
}

SOUND static void scale(int32_t *x, unsigned count, int32_t from, int32_t step)
{
    unsigned k;
    for (k = 0; k < count; ++k) {
        from += step;
        x[k] = held(times(held(x[k], -LIMIT, LIMIT), from, 16), -LIMIT, LIMIT);
    }
}

/* From effect_processing_individual, for each block that was worked: its samples, and the other channel's or 0. */
SOUND void hyperrig_modlevel_sound(uint8_t *object, int32_t *left, unsigned count, int32_t *right)
{
    unsigned which = object[0] - CHORUS, place;
    int32_t clock, goal, from, step;
    int db;
    if (which > TREMOLO - CHORUS || !count)
        return;
    place = (unsigned)(object - L01c2c220) / BLOCK;
    if (place >= BLOCKS)
        return;
    clock = *(volatile int32_t *)(void *)(L01c1f7f0 + CLOCK);
    db = level_of(object, which);
    goal = gain_of[db + MOST];
    from = (uint16_t)((uint32_t)clock - was[place].clock) > 1 || !was[place].known ? goal : gain_of[was[place].level + MOST];      /* new, or it was off: at its level */
    was[place].clock = (uint16_t)clock;
    was[place].level = (int8_t)db;
    was[place].known = 1;
    if (goal == UNITY && from == UNITY)
        return;                                           /* 0 dB: as it came */
    step = (goal - from) / (int32_t)count;
    from = goal - step * (int32_t)count;                  /* so that the last sample is at the level itself */
    scale(left, count, from, step);
    if (right && L01c32db0[MODE])
        scale(right, count, from, step);
}

/* The ticks the levels take, for the room for blocks. */
uint32_t hyperrig_modlevel_cost(void)
{
    const uint8_t *object = L01c2c220;
    uint32_t ticks = 0;
    unsigned block;
    for (block = 0; block < BLOCKS; ++block, object += BLOCK) {
        unsigned which = object[0] - CHORUS;
        const int16_t *p = (const int16_t *)(const void *)(object + PARAMETERS);
        if (!object[THERE] || !object[ON] || which > TREMOLO - CHORUS || !level_of(object, which))
            continue;
        ticks += COST;
        if ((which == CHORUS - CHORUS && !p[5]) || (which == TREMOLO - CHORUS && p[4]))
            ticks += COST;                                /* its second channel */
    }
    return ticks;
}
