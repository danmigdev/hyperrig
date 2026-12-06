/* HyperRig for TANK-MINI: the parts that can be turned off so that the sound has their memory.
 *
 * A part that is on takes its memory at the pedal's start, before the application makes the effects' pool from the largest block that
 * is free then (main_task); a part that is off takes none, and what it would have taken is free memory for the pool and for what the
 * pedal needs while it runs. So a wish applies at the next start, not at once. The wishes are one byte, a bit for each part, kept in
 * HyperRig's own record (own.c, section F) and left out of it while they are the default: USB audio off.
 *
 * - USB audio (FEATURE_USB_AUDIO): the USB port as a sound card (uac.c), 10.4 KB of rings and buffers. Off by default.
 *
 * Console: HRFEAT says "HRFEAT want=<bits> now=<bits> can=<bits>": what is wished for the next start, what this start gave (a part
 * that found no memory is not in it), and the bits this firmware knows. "HRFEAT <bits>" sets the wishes and keeps them at once
 * (kept=0, or the store's answer; on a pedal without a record of HyperRig's yet the record is written whole, as Save to pedal
 * writes it, and -91 says that the wishes did not fit in it). "HRFEAT go"
 * answers and restarts the pedal, as after the power was off, so that the wishes apply.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { FEATURE_USB_AUDIO = 1, KNOWN = FEATURE_USB_AUDIO, DEFAULT = 0, LETTER = 'F', NO_ROOM = -91 };

extern void bond_records_and_prints_print_b(const char *format, ...);
extern void L0203feb8(unsigned turns);                    /* waits, ten milliseconds a turn */
void hyperrig_restart_with(const uint32_t *request);      /* restart.S; does not come back */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length);
int hyperrig_own_keep(void);                              /* the whole record anew, as GSAVE writes it */
int hyperrig_uac_memory(void);                            /* uac.c: takes its memory; 1 when it has it */

static struct {
    uint8_t read, want, now;
} features;

static void read(void)
{
    unsigned length;
    const uint8_t *kept;
    if (features.read)
        return;
    features.read = 1;
    kept = hyperrig_own_section(LETTER, &length);
    features.want = (kept && length >= 1 ? kept[0] : DEFAULT) & KNOWN;
}

/* From main_task, once, before the effects' pool is made: what is wished takes its memory now. */
void hyperrig_features_start(void)
{
    read();
    features.now = 0;
    if ((features.want & FEATURE_USB_AUDIO) && hyperrig_uac_memory())
        features.now |= FEATURE_USB_AUDIO;
}

/* Whether a part has its memory in this start. */
int hyperrig_feature_now(unsigned feature)
{
    return (features.now & feature) != 0;
}

/* Section F of HyperRig's own record: the wishes, when they are not the default. */
unsigned hyperrig_features_put(uint8_t *to, unsigned room)
{
    read();
    if (features.want == DEFAULT || room < 1)
        return 0;
    to[0] = features.want;
    return 1;
}

int hyperrig_features_console(const char *rest)
{
    int kept = 0;
    read();
    if (rest[0] == 'g' && rest[1] == 'o' && !rest[2]) {
        static const uint32_t none[20];
        bond_records_and_prints_print_b("HRFEAT go\n");
        L0203feb8(10);                                    /* the answer leaves before the port closes */
        hyperrig_restart_with(none);
    }
    if (rest[0] >= '0' && rest[0] <= '9' && !rest[1] && !((unsigned)(rest[0] - '0') & ~(unsigned)KNOWN)) {
        uint8_t want = (uint8_t)(rest[0] - '0');
        features.want = want;
        kept = hyperrig_own_section_keep(LETTER, &want, want == DEFAULT ? 0 : 1);
        if (kept == NO_ROOM)                              /* no record of HyperRig's on this pedal yet: written whole now */
            kept = hyperrig_own_keep();
        if (!kept && want != DEFAULT) {                   /* kept only when the record says so: a full record leaves the section out */
            unsigned length;
            const uint8_t *is = hyperrig_own_section(LETTER, &length);
            if (!is || length < 1 || is[0] != want)
                kept = NO_ROOM;
        }
    } else if (rest[0]) {
        bond_records_and_prints_print_b("ERR HRFEAT <bits within %d> | go\n", KNOWN);
        return 1;
    }
    bond_records_and_prints_print_b("HRFEAT want=%d now=%d can=%d kept=%d\n", features.want, features.now, KNOWN, kept);
    return 1;
}
