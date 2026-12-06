/* See hrcore.h. The effect is an object laid out as the pedal's application lays it out (480 bytes: its type in the first byte, its
 * parameters as 16-bit words from the byte 70, the address of its memory at the byte 84, its settings from the byte 288), because the
 * firmware's code is used as it is. On the pedal the address is four bytes; here it is the processor's, which the frame reads as such,
 * and the bytes behind it up to the settings are not used by the effects of the list. */
#include <stdlib.h>
#include <string.h>
#include "effects.h"
#include "hrcore.h"

enum { OBJECT = 480, PARAMETERS = 70, MEMORY = 84, CLOCK = 20, TEMPO = 12, TUNED_TO = 144 };

/* What this code reads of the pedal's application. */
uint8_t L01c1f7f0[64];                          /* the count of blocks at CLOCK, the tap tempo at TEMPO in tenths of a beat a minute */
uint8_t settings_of_the_application[256];       /* the A of the tuner at TUNED_TO, a number with a point */

/* The names of parameters that the pedal takes from the application's own tables: the console's words. */
const char AMORT_PCT[] = "amort_pct", ATAQUE_MS[] = "ataque_ms", FUZZ_PCT[] = "fuzz_pct", LIMPIO_PCT[] = "limpio_pct",
           MEZCLA_PCT[] = "mezcla_pct", NIVEL_DB[] = "nivel_db", PROF_PCT[] = "prof_pct", REALIM_PCT[] = "realim_pct",
           SENS_PCT[] = "sens_pct", TIEMPO_MS[] = "tiempo_ms", TONO_PCT[] = "tono_pct";

extern const uint32_t hyperrig_effect_end;
const char *hyperrig_effect_name(unsigned type);
const struct parameter *hyperrig_effect_rows(unsigned type);
uint32_t hyperrig_effect_memory(unsigned type);
void hyperrig_effect_construct(uint8_t *object);
void hyperrig_effect_process(uint8_t *object, int32_t *samples, unsigned count);

struct hr_block {
    uint8_t object[OBJECT];
    void *memory;
};

static int started;

static void start(void)
{
    if (!started) {
        started = 1;
        hr_core_tempo(1200);
        hr_core_tuning(440.0f);
        memcpy(L01c1f7f0 + CLOCK, &(int32_t){ 1000 }, 4);       /* not 0 or 1: a block's first run has to see that it is new */
    }
}

unsigned hr_effect_count(void)
{
    return hyperrig_effect_end - HR_FIRST_EFFECT;
}

const char *hr_effect_name(unsigned type)
{
    return hyperrig_effect_name(type);
}

int hr_effect_type(const char *name)
{
    unsigned type;
    for (type = HR_FIRST_EFFECT; type < hyperrig_effect_end; ++type)
        if (!strcmp(hyperrig_effect_name(type), name))
            return (int)type;
    return -1;
}

void hr_effect_rows(unsigned type, struct hr_row rows[HR_ROWS])
{
    const struct parameter *p = hyperrig_effect_rows(type);
    int k, ended = !p;
    for (k = 0; k < HR_ROWS; ++k) {
        ended = ended || !p[k].name;
        rows[k] = ended ? (struct hr_row){ 0, 0, 0, 0 } : (struct hr_row){ p[k].name, p[k].low, p[k].high, p[k].normal };
    }
}

unsigned hr_effect_memory(unsigned type)
{
    return hyperrig_effect_memory(type) * 2;
}

struct hr_block *hr_block_new(unsigned type)
{
    const struct parameter *rows = hyperrig_effect_rows(type);
    struct hr_block *b;
    int k;
    start();
    if (!rows || !(b = calloc(1, sizeof *b)))
        return 0;
    if (!(b->memory = calloc(1, hr_effect_memory(type) + 16))) {
        free(b);
        return 0;
    }
    b->object[0] = (uint8_t)type;
    for (k = 0; k < HR_ROWS && rows[k].name; ++k)
        memcpy(b->object + PARAMETERS + 2 * k, &rows[k].normal, 2);
    memcpy(b->object + MEMORY, &b->memory, sizeof b->memory);
    hyperrig_effect_construct(b->object);
    return b;
}

void hr_block_free(struct hr_block *b)
{
    if (b) {
        free(b->memory);
        free(b);
    }
}

int hr_block_set(struct hr_block *b, const char *name, int value)
{
    const struct parameter *rows = hyperrig_effect_rows(b->object[0]);
    int k;
    for (k = 0; k < HR_ROWS && rows[k].name; ++k)
        if (!strcmp(rows[k].name, name)) {
            int16_t v = (int16_t)(value < rows[k].low ? rows[k].low : value > rows[k].high ? rows[k].high : value);
            memcpy(b->object + PARAMETERS + 2 * k, &v, 2);
            hyperrig_effect_construct(b->object);
            return 0;
        }
    return -1;
}

void hr_block_run(struct hr_block *b, int32_t *samples, unsigned count)
{
    hyperrig_effect_process(b->object, samples, count);
}

void hr_core_tick(void)
{
    int32_t clock;
    start();
    memcpy(&clock, L01c1f7f0 + CLOCK, 4);
    ++clock;
    memcpy(L01c1f7f0 + CLOCK, &clock, 4);
}

void hr_core_tempo(unsigned tenths_of_bpm)
{
    int32_t tempo = (int32_t)tenths_of_bpm;
    memcpy(L01c1f7f0 + TEMPO, &tempo, 4);
}

void hr_core_tuning(float a_hz)
{
    memcpy(settings_of_the_application + TUNED_TO, &a_hz, sizeof a_hz);
}
