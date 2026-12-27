/* The TANK-MINI's mono converter delivers signed 24-bit words shifted left
 * seven bits (ram_callbacks_convert). Trim precedes all filters and effects.
 * The Pi service calls the same sample code before routing either jack. */
#include "effects.h"
#include "input.h"

void hyperrig_input_trim(int32_t *block);
void hyperrig_input_set(int db);
void hyperrig_input_peaks(uint32_t *raw, uint32_t *trimmed);
uint32_t hyperrig_input_cost(void);

static volatile int32_t target;
static int32_t previous;
static volatile unsigned listening, bank;
static volatile struct {
    uint32_t raw, trimmed;
} peaks[2];

void hyperrig_input_set(int db)
{
    target = hr_input_gain(db);
}

/* The audio task preempts the control task. Switch banks before reading the
 * completed interval, so a new peak cannot be cleared by a concurrent read. */
void hyperrig_input_peaks(uint32_t *raw, uint32_t *trimmed)
{
    unsigned old = bank;
    bank = !old;
    *raw = peaks[old].raw;
    *trimmed = peaks[old].trimmed;
    peaks[old].raw = peaks[old].trimmed = 0;
    listening = 750;                                 /* stop metering after two seconds without a reader */
}

SOUND void hyperrig_input_trim(int32_t *block)
{
    int32_t to = target, from = previous;
    uint32_t before = 0, after = 0;
    int i;
    if (!to)
        return;
    if (!from)
        from = to;
    previous = to;
    if (from == HR_INPUT_UNITY && to == HR_INPUT_UNITY) {
        if (!listening)
            return;
        for (i = 0; i < HR_INPUT_FRAMES; ++i) {
            int32_t raw = block[i] >> 7;
            uint32_t peak = raw < 0 ? -raw : raw;
            if (peak > before)
                before = peak;
        }
        after = before;                              /* leave all original bits in the block */
    } else {
        for (i = 0; i < HR_INPUT_FRAMES; ++i) {
            int32_t raw = block[i] >> 7;
            int32_t value = hr_input_sample(raw, hr_input_ramp(from, to, i));
            uint32_t a = raw < 0 ? -raw : raw, b = value < 0 ? -value : value;
            if (a > before)
                before = a;
            if (b > after)
                after = b;
            block[i] = value * 128;
        }
    }
    if (listening) {
        unsigned b = bank;
        --listening;
        if (before > 8388608)
            before = 8388608;
        if (after > 8388608)
            after = 8388608;
        if (before > peaks[b].raw)
            peaks[b].raw = before;
        if (after > peaks[b].trimmed)
            peaks[b].trimmed = after;
    }
}

uint32_t hyperrig_input_cost(void)
{
    return target && target != HR_INPUT_UNITY ? 1400 : 0;
}
