/* Voiced boost: a gain with a voice of its own, one of three.
 *
 * One path for the three. What is under a corner is taken off, or kept as it is, and what is over it gets the gain; then a smooth curve
 * that levels off, met early and off its middle as the voice says; what stands still behind the curve is taken off again; then a low-pass.
 * Treble lifts what is over its corner and leaves the rest as it is. Tape meets the curve early and evenly, and rounds the top. Preamp is
 * the whole guitar on an uneven curve, and its tone moves both corners. No oversampling: at a high gain a very bright, very loud sound
 * folds back. It works in place (lean, effects.h): the level is the last thing it does. Written here; the numbers are in
 * effects_tables.h. tools/effects_reference.py is the same in Python. */
#include "effects.h"
#include "effects_tables.h"

enum { LOW = OWN, GAIN, LOWS, BIAS, REST, POST, TOP };
enum { TREBLE, TAPE, PREAMP };
enum { ONE = 1 << 24, MOST = 3 * (ONE / 2), IN = (1 << 25) - 1 /* twice the curve's 1: no product of the path leaves 32 bits */, OUT = (1 << 27) - 1 };

struct memory {
    int32_t low, still, top;
};

static const uint16_t treble[] = { VBOOST_TREBLE_VALUES }, tape[] = { VBOOST_TAPE_VALUES };
static const uint16_t preamp_low[] = { VBOOST_PREAMP_LOW_VALUES }, preamp_top[] = { VBOOST_PREAMP_TOP_VALUES }, pre_of[] = { VBOOST_PRE_VALUES };
static const int32_t bias_of[] = { VBOOST_BIAS_VALUES }, post_of[] = { VBOOST_POST_VALUES };

/* v - 4/27 v^3 from -1.5 to 1.5, where it is level, and level beyond; 1 is ONE. */
static inline __attribute__((always_inline)) int32_t curve(int32_t v)
{
    v = held(v, -MOST, MOST);
    return v - times(times(times(v, v, 24), v, 24), VBOOST_THIRD, 16);
}

static void set(int32_t *s, const int16_t *p)
{
    int voice = p[1];
    int32_t pre = pre_of[voice];
    s[DRY] = 0;
    s[WET] = hyperrig_decibels(p[3]);
    s[LOW] = voice == TREBLE ? hyperrig_knob(treble, p[2]) : voice == TAPE ? VBOOST_TAPE_LOW : hyperrig_knob(preamp_low, p[2]);
    s[TOP] = voice == TREBLE ? UNITY : hyperrig_knob(voice == TAPE ? tape : preamp_top, p[2]);
    s[GAIN] = hyperrig_decibels(p[0]) * pre >> 8;
    s[LOWS] = voice == TREBLE ? UNITY * pre >> 8 : 0;
    s[BIAS] = bias_of[voice];
    s[REST] = curve(bias_of[voice]);
    s[POST] = post_of[voice];
}

SOUND static void run(void *memory, const int32_t *restrict s, int32_t *restrict x, unsigned count)
{
    struct memory *restrict m = memory;
    int32_t low = m->low, still = m->still, top = m->top;
    int32_t corner = s[LOW], gain = s[GAIN], lows = s[LOWS], bias = s[BIAS], rest = s[REST], post = s[POST], round_off = s[TOP], level = s[WET];
    unsigned k;
    for (k = 0; k < count; ++k) {
        int32_t v = held(x[k], -IN, IN);
        low += times(v - low, corner, 16);
        v = times(v - low, gain, 16) + times(low, lows, 16);
        v = times(curve(v + bias) - rest, post, 16);
        still += (v - still) >> 10;
        v -= still;
        top += times(v - top, round_off, 16);
        x[k] = held(times(top, level, 16), -OUT, OUT);
    }
    m->low = low;
    m->still = still;
    m->top = top;
}

EFFECT hyperrig_fx_vboost = {
    .name = "vboost", .like = LIKE_OVERDRIVE, .lean = 1,
    .parameters = { { 0, 24, 8, 0, "ganancia_db" }, { 0, 2, 0, 0, "voicing" }, { 0, 100, 50, 0, TONO_PCT }, { -12, 12, 0, 0, NIVEL_DB } },
    .glides = 1 << WET | 1 << LOW | 1 << GAIN | 1 << LOWS | 1 << BIAS | 1 << REST | 1 << POST | 1 << TOP,
    .cost = 2800, .bytes = sizeof(struct memory), .clear = sizeof(struct memory), .set = set, .run = run
};
