/* The effects of HyperRig beside those of the application, and the frame around them. The application's ids end at 39; these are
 * the ids from 40 on, in the order of the list. The application calls what is here by name, under .if MINI_PRODUCT, wherever its
 * own tables of the effects end. HyperRig code; docs/EFFECT_PLUGINS.md.
 *
 * An effect is an object of 480 bytes: its type in the first byte, its parameters as 16-bit words from the byte 70, the address of its
 * own memory at the byte 84 (the application gives it, cleared, moves it, and takes it back), and words that the application replaces
 * when a parameter moves, from the byte 288: the settings here. */
#include "effects.h"

/* The list. A new effect goes to its end: the place is its id, and the id is in the presets that people have. */
#define EFFECTS(X) X(octaver) X(swell) X(reverse) X(ensemble) X(vintage) X(glide) X(ambience) X(dual) X(vboost)

enum { FIRST = 40, PARAMETERS = 70, MEMORY = 84, STATE = 288, ROWS = 7, GLIDE = 256, LIMIT = (1 << 27) - 1, CLOCK = 20 };
enum { UP_A_DECIBEL = 73533, DOWN_A_DECIBEL = 58409 };

#define DECLARE(name) extern const struct effect hyperrig_fx_##name;
#define ENTRY(name) &hyperrig_fx_##name,
EFFECTS(DECLARE)
static const struct effect *const effects[] = { EFFECTS(ENTRY) };      /* in the flash, as the descriptions are */
enum { COUNT = sizeof effects / sizeof *effects };

/* What the sound needs of the descriptions, in the RAM: a flash that is being written has nothing to give. A description is 108 bytes
 * and this is 8 of them, and 2 more for its ticks; the rest is read where the flash can be read, by what makes, lists and sets an
 * effect. Filled when the pedal starts (hyperrig_effects_start, before the pool for the effects is made), and at the latest when
 * anything of a description is asked for, which is before any of its sound. Until then an effect's sound is the sound as it came. */
enum { LEAN = 1 << 15 };                                /* in glides, whose own bits end below SETTINGS: the effect works in place */

SOUND static void as_it_came(void *memory, const int32_t *settings, int32_t *x, unsigned count)
{
    (void)memory;
    (void)settings;
    (void)x;
    (void)count;
}

#define QUIET(name) { as_it_came, LEAN, 0 },
static struct sound {
    void (*run)(void *memory, const int32_t *settings, int32_t *x, unsigned count);
    uint16_t glides;                                    /* and LEAN */
    uint16_t clear;
} sound_of[COUNT] = { EFFECTS(QUIET) };
static uint16_t cost_of[COUNT];
static uint8_t known;

extern uint8_t L01c1f7f0[];                             /* the application's; the word at CLOCK counts the blocks of sound */

const uint32_t hyperrig_effect_end = FIRST + COUNT;     /* the first id that nothing has */

/* What is before the memory of the effect itself: the head, and for an effect that is not lean the two copies of a chunk. */
struct head {
    int32_t clock, now[SETTINGS];
};
struct frame {
    int32_t clock, now[SETTINGS];
    int32_t source[CHUNK], x[CHUNK];
};

/* Once, and not from the sound: the descriptions are read in the flash. */
void hyperrig_effects_start(void)
{
    unsigned k;
    if (known)
        return;
    for (k = 0; k < COUNT; ++k) {
        const struct effect *e = effects[k];
        cost_of[k] = e->cost;
        sound_of[k].clear = e->clear;
        sound_of[k].glides = (uint16_t)(e->glides | (e->lean ? LEAN : 0));
        sound_of[k].run = e->run;
    }
    known = 1;
}

static const struct effect *effect_of(unsigned type)
{
    hyperrig_effects_start();
    return type - FIRST < COUNT ? effects[type - FIRST] : 0;
}

const char *hyperrig_effect_name(unsigned type)
{
    const struct effect *e = effect_of(type);
    return e ? e->name : "?";
}

/* The id of the application whose group it is in, and whose light a footswitch has for it. */
unsigned hyperrig_effect_like(unsigned type)
{
    const struct effect *e = effect_of(type);
    return e ? e->like : 0;
}

/* Its seven parameters, or 0. */
const struct parameter *hyperrig_effect_rows(unsigned type)
{
    const struct effect *e = effect_of(type);
    return e ? e->parameters : 0;
}

/* The memory it needs, in halfwords. */
uint32_t hyperrig_effect_memory(unsigned type)
{
    const struct effect *e = effect_of(type);
    return e ? ((e->lean ? sizeof(struct head) : sizeof(struct frame)) + e->bytes + 1) / 2 : 0;
}

/* The ticks it takes. Also called while sound is made. */
SOUND uint32_t hyperrig_effect_cost(unsigned type)
{
    return type - FIRST < COUNT ? cost_of[type - FIRST] : 0;
}

int32_t hyperrig_decibels(int db)
{
    int32_t v = UNITY;
    for (; db > 0; --db)
        v = times(v, UP_A_DECIBEL, 16);
    for (; db < 0; ++db)
        v = times(v, DOWN_A_DECIBEL, 16);
    return v;
}

int32_t hyperrig_knob(const uint16_t *values, int percent)
{
    int i = percent / 10, rest = percent % 10;
    return rest ? values[i] + (values[i + 1] - values[i]) * rest / 10 : values[i];
}

/* An object's settings, from its parameters. */
void hyperrig_effect_construct(uint8_t *object)
{
    const struct effect *e = effect_of(object[0]);
    const int16_t *p = (const int16_t *)(object + PARAMETERS);
    int16_t kept[ROWS];
    int k;
    if (!e)
        return;
    for (k = 0; k < ROWS; ++k)
        kept[k] = held(p[k], e->parameters[k].low, e->parameters[k].high);
    e->set((int32_t *)(object + STATE), kept);
}

/* A block of sound, or a part of one. Without memory, as when it is short, the sound goes by. */
SOUND void hyperrig_effect_process(uint8_t *object, int32_t *samples, unsigned count)
{
    unsigned which = object[0] - FIRST;
    struct frame *m = *(struct frame **)(object + MEMORY);
    const int32_t *goal = (const int32_t *)(object + STATE);
    int32_t clock = *(volatile int32_t *)(L01c1f7f0 + CLOCK);
    void (*run)(void *memory, const int32_t *settings, int32_t *x, unsigned count);
    unsigned glides, lean, n, k;
    int32_t *own;
    if (which >= COUNT || !m)
        return;
    run = sound_of[which].run;
    glides = sound_of[which].glides;
    lean = glides & LEAN;
    own = lean ? (int32_t *)((struct head *)m + 1) : (int32_t *)(m + 1);
    if ((uint32_t)(clock - m->clock) > 1) {                     /* it is new, or it was off */
        for (k = 0; k < SETTINGS; ++k)
            m->now[k] = goal[k];
        for (k = 0; k < sound_of[which].clear / sizeof(int32_t); ++k)
            own[k] = 0;
    }
    m->clock = clock;
    for (; count; count -= n, samples += n) {
        int32_t dry = m->now[DRY], wet = m->now[WET], by_dry = (goal[DRY] - dry) / GLIDE, by_wet = (goal[WET] - wet) / GLIDE;
        n = count < CHUNK ? count : CHUNK;
        for (k = lean ? WET : OWN; k < SETTINGS; ++k) {
            int32_t step = glides >> k & 1 ? (goal[k] - m->now[k]) * (int32_t)n / GLIDE : 0;
            m->now[k] = step ? m->now[k] + step : goal[k];
        }
        if (lean) {                                             /* in place: what it leaves is the block's sound */
            run(own, m->now, samples, n);
            continue;
        }
        for (k = 0; k < n; ++k)
            m->x[k] = m->source[k] = held(samples[k], -LIMIT, LIMIT);
        run(m + 1, m->now, m->x, n);
        dry = by_dry ? dry : goal[DRY];
        wet = by_wet ? wet : goal[WET];
        for (k = 0; k < n; ++k) {
            dry += by_dry;
            wet += by_wet;
            samples[k] = held((int32_t)(((int64_t)m->source[k] * dry + (int64_t)m->x[k] * wet) >> 16), -LIMIT, LIMIT);
        }
        m->now[DRY] = dry;
        m->now[WET] = wet;
    }
}
