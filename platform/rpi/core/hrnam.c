/* A NAM capture as a block of the chain, on a Raspberry Pi: as many as the processor and the memory take, each with a capture of
 * the pedal's own library (its slots, as CSAVE keeps them), anywhere in either path. The pedal keeps its one capture, the amp.
 *
 * The block is a type of HyperRig's frame for its own effects (firmware/ultrarig/mini/product/effects.c), the first id behind
 * the pedal's: the application knows those ids through seven functions of the frame, which are here in a form of the Pi's own
 * (tools/lift_base_pedal.py, NAM) that answers for this type and leaves every other id to their translation. When the pedal
 * starts, the word that ends the list of ids is moved one on, the type is given the stage of the frame's others, and its name and
 * its rows are put where the application reads them. So FXA, FXT, FXS, presets and scenes have it as any other effect, and a
 * pedal leaves it out of a preset it reads, as it does with any id it does not know (docs/EFFECT_PLUGINS.md, "Stored form").
 *
 * Its rows: the capture's slot (0 to 14), the gain going in, the level coming out (dB), the mix with the sound as it came (%).
 *
 * The capture is run as the application runs its own amp: the gain, the shift into the network's numbers (by the model's own
 * input bits, as the amp does), the application's capture (hr_capture_process: the hand-written engine of core/hrfast.c under
 * it), the shift back by the model's output bits; then the level and the mix. Its state is the application's own form, made
 * by the application's own parser (capture_live_parse) from the slot's bytes, each block's on its own: the model's context, its
 * network's layers and rings. All of that is in the block's own memory, which the application gives, counts in MEM, may move and
 * takes back with the block: the memory also says where it was when it was made, and a block that finds itself moved makes it
 * again (its rings start silent then, as after a change of the slot), and so does one whose slot was given another capture since
 * (the slot's header is not the one it was made from). Nothing of a block is kept beside it, so two pedals (the Pi's two lines)
 * each have their own.
 *
 * The library is written here too, for the Pi's service (hr_nam_keep): a capture goes into its slot as CSAVE keeps one, without
 * passing through the amp as an upload of the pedal's does (LDBEGIN, LDB, LDEND, then CSAVE), so the amp plays on as it did.
 *
 * HyperRig code. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include "hr_lift.h"
#include "lifted.h"
#include "hr_pedal_table.h"
#include "hrpedal.h"
#include "hrnam.h"

/* Where slot N of the library is in the flash, as the application keeps it: 0 to 7 from 0xDF000, 8 to 14 from 0xCF000, 8 KB each. */
static uint32_t slot_place(uint32_t slot)
{
    return slot < 8u ? 0xDF000u + 8192u * slot : 0xCF000u + 8192u * (slot - 8u);
}

static void put32(uint8_t *at, uint32_t v)
{
    at[0] = (uint8_t)v;
    at[1] = (uint8_t)(v >> 8);
    at[2] = (uint8_t)(v >> 16);
    at[3] = (uint8_t)(v >> 24);
}

uint32_t hr_nam_crc(const uint8_t *data, uint32_t count)
{
    uint32_t c = 0xFFFFFFFFu, k;
    while (count--) {
        c ^= *data++;
        for (k = 0; k < 8u; ++k)
            c = c & 1u ? (c >> 1) ^ 0xEDB88320u : c >> 1;
    }
    return ~c;
}

int hr_nam_keep(uint32_t slot, const char *name, const uint8_t *data, uint32_t count)
{
    uint8_t kept[8192];
    const size_t length = strlen(name);
    size_t k;
    if (slot >= HR_NAM_SLOTS)
        return -1;
    if (!length || length > 23u || name[0] == ' ' || name[length - 1] == ' ')
        return -2;
    for (k = 0; k < length; ++k)
        if (name[k] < 0x20 || name[k] > 0x7E || name[k] == '\'')
            return -2;
    if (count < 64u || count > HR_NAM_MOST || memcmp(data, "A2L1", 4))
        return -3;
    if (hr_nam_crc(data, count - 4u) != (data[count - 4u] | data[count - 3u] << 8 | data[count - 2u] << 16 | (uint32_t)data[count - 1u] << 24))
        return -4;
    memset(kept, 0xFF, sizeof kept);
    memcpy(kept, "TKGC", 4);
    put32(kept + 4, count);
    put32(kept + 8, hr_nam_crc(data, count));
    put32(kept + 12, 0);
    memset(kept + 16, 0, 24);
    memcpy(kept + 16, name, length);
    memcpy(kept + 40, data, count);
    return hr_pedal_flash_put(slot_place(slot), kept, sizeof kept) ? -5 : 0;
}

#ifdef HR_PEDAL_EFFECT_END

enum {
    NAM = HR_NAM_TYPE, LIKE = 21,                       /* the type, and the application's effect whose group it has: the clean amp */
    TICKS = HR_NAM_TICKS,
    PARAMETERS = 70, MEMORY = 84, STATE = 288,          /* in the application's object of an effect */
    SLOTS = 15, BLOB_MOST = 8152, TURN = 64, LIMIT = (1 << 27) - 1,
    MAGIC = 0x314D414Eu                                 /* "NAM1" */
};

/* The block's memory: where it was made and of what (the slot, and the first 12 bytes of its header as they were then: a capture
 * saved into the slot since is seen by them), then the model's context, the parser's box, a turn in and out, the slot's bytes and
 * the network's own memory (the arena). An A2-Lite's arena is 101,008 bytes; a larger shape is refused. */
enum {
    AT_MAGIC = 0, AT_BASE = 4, AT_SLOT = 8, AT_READY = 12, AT_LEFT = 16, AT_HEAD = 20, HEAD = 12,
    CONTEXT = 64, BOX = 320, DRY = 336, IN = DRY + 4 * TURN, OUT = IN + 4 * TURN,
    BLOB = OUT + 4 * TURN, ARENA = BLOB + 8192, ARENA_ROOM = 104448, BYTES = ARENA + ARENA_ROOM
};

/* Where its name and rows are in the pedal's memory (hr_nam_start); the block of sound in which a capture was last made. */
static uint32_t place, made_in = 0xFFFFFFFFu;

/* A function of the application, called from here on the caller's stack: its first four arguments, its answer. */
static uint32_t call(void (*f)(struct hr_cpu *), const struct hr_cpu *from, uint32_t a, uint32_t b, uint32_t c, uint32_t d)
{
    struct hr_cpu own = *from;
    own.r[0] = a;
    own.r[1] = b;
    own.r[2] = c;
    own.r[3] = d;
    own.sp = (from->sp - 64u) & ~7u;
    f(&own);
    return own.r[0];
}

static int32_t held(int64_t v, int64_t low, int64_t high)
{
    return (int32_t)(v < low ? low : v > high ? high : v);
}

/* As the amp's own shifts: right by N, or left by -N held within 31 bits (one more than the most negative below 0). */
static int32_t shifted(int32_t v, int n)
{
    if (n > 0)
        return (int32_t)SAR((uint32_t)v, (uint32_t)n);
    if (n < 0)
        return held((int64_t)v * ((int64_t)1 << -n), -0x7FFFFFFF, 0x7FFFFFFF);
    return v;
}

static int32_t gain_of(int db)
{
    return (int32_t)lround(65536.0 * pow(10.0, db / 20.0));
}

static const struct { const char *name; int16_t low, high, normal; } ROWS[] = {
    { "nam_slot", 0, SLOTS - 1, 0 }, { "ganancia_db", -24, 24, 0 }, { "nivel_db", -30, 12, 0 }, { "mezcla_pct", 0, 100, 100 }
};
enum { ROW_COUNT = sizeof ROWS / sizeof *ROWS };

/* The name at place, the rows (the application's form: low, high, normal, a halfword not used, the name's address; seven, the
 * first without a name ends them) at place + 64, their names behind them. */
uint32_t hr_nam_start(uint32_t at)
{
    uint32_t names = at + 64u + 12u * 7u, k;
    place = at;
    memset(HR_AT(at), 0, HR_NAM_ROOM);
    memcpy(HR_AT(at), "nam", 4);
    for (k = 0; k < ROW_COUNT; ++k) {
        const uint32_t row = at + 64u + 12u * k;
        ST16(row, (uint32_t)(int32_t)ROWS[k].low);
        ST16(row + 2u, (uint32_t)(int32_t)ROWS[k].high);
        ST16(row + 4u, (uint32_t)(int32_t)ROWS[k].normal);
        ST32(row + 8u, names);
        memcpy(HR_AT(names), ROWS[k].name, strlen(ROWS[k].name) + 1);
        names += (uint32_t)strlen(ROWS[k].name) + 1u;
    }
    if (LD32(HR_PEDAL_EFFECT_END) <= NAM)
        ST32(HR_PEDAL_EFFECT_END, NAM + 1u);
    ST8(HR_PEDAL_STAGES + NAM, LD8U(HR_PEDAL_STAGES + 40u));   /* the stage of the frame's own effects */
    return names - at;
}

void f_hyperrig_effect_name(struct hr_cpu *c)
{
    if (c->r[0] == NAM && place)
        c->r[0] = place;
    else
        f_hyperrig_effect_name_translated(c);
}

void f_hyperrig_effect_like(struct hr_cpu *c)
{
    if (c->r[0] == NAM && place)
        c->r[0] = LIKE;
    else
        f_hyperrig_effect_like_translated(c);
}

void f_hyperrig_effect_rows(struct hr_cpu *c)
{
    if (c->r[0] == NAM && place)
        c->r[0] = place + 64u;
    else
        f_hyperrig_effect_rows_translated(c);
}

void f_hyperrig_effect_memory(struct hr_cpu *c)          /* in halfwords */
{
    if (c->r[0] == NAM && place)
        c->r[0] = BYTES / 2u;
    else
        f_hyperrig_effect_memory_translated(c);
}

void f_hyperrig_effect_cost(struct hr_cpu *c)
{
    if (c->r[0] == NAM && place)
        c->r[0] = TICKS;
    else
        f_hyperrig_effect_cost_translated(c);
}

/* The settings from the rows, where the application keeps an effect's settings: the slot, the gain, the level, the mix (Q16). */
void f_hyperrig_effect_construct(struct hr_cpu *c)
{
    const uint32_t object = c->r[0];
    int v[ROW_COUNT], k;
    if (LD8U(object) != NAM || !place) {
        f_hyperrig_effect_construct_translated(c);
        return;
    }
    for (k = 0; k < ROW_COUNT; ++k) {
        v[k] = (int16_t)LD16U(object + PARAMETERS + 2u * (uint32_t)k);
        v[k] = v[k] < ROWS[k].low ? ROWS[k].low : v[k] > ROWS[k].high ? ROWS[k].high : v[k];
    }
    ST32(object + STATE, (uint32_t)v[0]);
    ST32(object + STATE + 4u, (uint32_t)gain_of(v[1]));
    ST32(object + STATE + 8u, (uint32_t)gain_of(v[2]));
    ST32(object + STATE + 12u, (uint32_t)(v[3] * 65536 / 100));
}

/* The slot's capture into the block's memory M, made the application's way. Without a capture there (an empty slot, another shape,
 * a damaged one) the block lets the sound by. */
static void make(const struct hr_cpu *c, uint32_t m, uint32_t slot)
{
    uint8_t head[40];
    const uint32_t physical = slot_place(slot);
    uint32_t bytes, size;
    ST32(m + AT_MAGIC, MAGIC);
    ST32(m + AT_BASE, m);
    ST32(m + AT_SLOT, slot);
    ST32(m + AT_READY, 0);
    if (hr_pedal_flash_read(physical, head, sizeof head))
        memset(head, 0xFF, sizeof head);
    memcpy(HR_AT(m + AT_HEAD), head, HEAD);
    if ((head[0] | head[1] << 8 | head[2] << 16 | (uint32_t)head[3] << 24) != 0x43474B54u)
        return;
    bytes = head[4] | head[5] << 8 | head[6] << 16 | (uint32_t)head[7] << 24;
    if (bytes < 40u || bytes > BLOB_MOST || hr_pedal_flash_read(physical + 40u, HR_AT(m + BLOB), bytes))
        return;
    size = call(f_capture_dispatch_size, c, m + BLOB, bytes, 0, 0);
    if (!size || size > ARENA_ROOM)
        return;
    memset(HR_AT(m + CONTEXT), 0, 256);
    memset(HR_AT(m + ARENA), 0, size);
    ST32(m + BOX, m + ARENA);
    ST32(m + BOX + 4u, 0);
    ST32(m + BOX + 8u, size);
    if (call(f_capture_live_parse, c, m + CONTEXT, m + BOX, m + BLOB, bytes))
        return;
    call(f_capture_live_reset, c, m + CONTEXT, 0, 0, 0);
    ST32(m + AT_READY, 1);
}

/* COUNT samples of the block at SAMPLES, in turns of 64 (a block is 128); samples of a part that is shorter go by as they came,
 * and are counted in the block's memory. */
void f_hyperrig_effect_process(struct hr_cpu *c)
{
    const uint32_t object = c->r[0], samples = c->r[1], count = c->r[2];
    uint32_t m, slot, done, k;
    int32_t gain, level, mix;
    int in_shift, out_shift;
    uint8_t head[HEAD];
    if (LD8U(object) != NAM || !place) {
        f_hyperrig_effect_process_translated(c);
        return;
    }
    m = LD32(object + MEMORY);
    if (!m)
        return;                                         /* without memory the sound goes by */
    slot = LD32(object + STATE);
    if (slot >= SLOTS)
        slot = 0;
    if (hr_pedal_flash_read(slot_place(slot), head, HEAD))
        memset(head, 0xFF, HEAD);
    if (LD32(m + AT_MAGIC) != MAGIC || LD32(m + AT_BASE) != m || LD32(m + AT_SLOT) != slot || memcmp(HR_AT(m + AT_HEAD), head, HEAD)) {
        /* One capture is made in a block, and a block that waits for its turn lets the sound by: six made in one block (a preset
         * that comes) would take longer than the block lasts. */
        const uint32_t block = LD32(HR_PEDAL_STATE + 380u);
        if (block == made_in)
            return;
        made_in = block;
        make(c, m, slot);
    }
    if (!LD32(m + AT_READY))
        return;
    gain = (int32_t)LD32(object + STATE + 4u);
    level = (int32_t)LD32(object + STATE + 8u);
    mix = (int32_t)LD32(object + STATE + 12u);
    in_shift = 26 - (int)(int8_t)LD8U(m + CONTEXT + 10u);
    out_shift = (int)(int8_t)LD8U(m + CONTEXT + 13u) - 26;
    for (done = 0; done + TURN <= count; done += TURN) {
        const uint32_t x = samples + 4u * done;
        for (k = 0; k < TURN; ++k) {
            const int32_t v = (int32_t)LD32(x + 4u * k);
            ST32(m + DRY + 4u * k, (uint32_t)v);
            ST32(m + IN + 4u * k, (uint32_t)shifted(held(((int64_t)v * gain) >> 16, -0x7FFFFFFF, 0x7FFFFFFF), in_shift));
        }
        call(f_hr_capture_process, c, m + CONTEXT, m + IN, m + OUT, TURN);
        for (k = 0; k < TURN; ++k) {
            const int64_t wet = ((int64_t)shifted((int32_t)LD32(m + OUT + 4u * k), out_shift) * level) >> 16;
            const int64_t dry = (int32_t)LD32(m + DRY + 4u * k);
            ST32(x + 4u * k, (uint32_t)held((dry * (65536 - mix) + wet * mix) >> 16, -LIMIT, LIMIT));
        }
    }
    if (done < count)
        ST32(m + AT_LEFT, LD32(m + AT_LEFT) + count - done);
}
#endif
