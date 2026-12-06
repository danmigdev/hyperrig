/* HyperRig for TANK-MINI: the parts that can be turned off so that the sound has their memory and their time.
 *
 * A part that is on takes its memory at the pedal's start, before the application makes the effects' pool from the largest block that
 * is free then (main_task); a part that is off takes none, and what it would have taken is free memory for the pool and for what the
 * pedal needs while it runs. So a wish applies at the next start, not at once. The wishes are one byte, a bit for each departure from
 * the default, kept in HyperRig's own record (own.c, section F) and left out of it while it is 0: USB audio off, Bluetooth on.
 *
 * - Bit 1, USB audio on: the USB port as a sound card (uac.c), 10.4 KB of rings and buffers.
 * - Bit 2, Bluetooth off: all of it, the editor and MIDI over Bluetooth and the music from a phone. The application then does not
 *   start its Bluetooth at all (main_task asks hyperrig_bluetooth_wished where a safe session skips it): the stack's tasks and memory
 *   are not taken, and its radio takes no time. A pedal can then only be reached over the cable, so the pedal itself brings it back:
 *   when A and B are held for three seconds the application opens its minute for letting a device in, and with no Bluetooth started
 *   that is taken as the wish to have it again: kept, and the pedal restarts with it (hyperrig_features_turn).
 *
 * Console: HRFEAT says "HRFEAT want=<bits> now=<bits> can=<bits> kept=<n>": what is wished for the next start, what this start gave
 * (bit 1 only when USB audio found its memory), and the bits this firmware knows. "HRFEAT <bits>" sets the wishes and keeps them at
 * once (kept=0, or the store's answer; on a pedal without a record of HyperRig's yet the record is written whole, as Save to pedal
 * writes it, and -91 says that the wishes did not fit in it). "HRFEAT go" answers and restarts the pedal, as after the power was off,
 * so that the wishes apply.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { USB_AUDIO_ON = 1, BLUETOOTH_OFF = 2, KNOWN = USB_AUDIO_ON | BLUETOOTH_OFF, LETTER = 'F', NO_ROOM = -91, MINUTE = 1532 };

extern uint8_t L01c26890[];                               /* the application's state: at MINUTE, whether its minute for letting a device in runs */
extern void bond_records_and_prints_print_b(const char *format, ...);
extern void L0203feb8(unsigned turns);                    /* waits, ten milliseconds a turn */
void hyperrig_restart_with(const uint32_t *request);      /* restart.S; does not come back */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length);
int hyperrig_own_keep(void);                              /* the whole record anew, as GSAVE writes it */
int hyperrig_uac_memory(void);                            /* uac.c: takes its memory; 1 when it has it */

static struct {
    uint8_t read, started, want, now;
} features;

static void read(void)
{
    unsigned length;
    const uint8_t *kept;
    if (features.read)
        return;
    features.read = 1;
    kept = hyperrig_own_section(LETTER, &length);
    features.want = (kept && length >= 1 ? kept[0] : 0) & KNOWN;
}

/* The wishes into the record, at once. 0, or the store's answer; NO_ROOM when the record does not hold them afterwards. */
static int keep(uint8_t want)
{
    int kept;
    features.want = want;
    kept = hyperrig_own_section_keep(LETTER, &want, want ? 1 : 0);
    if (kept == NO_ROOM)                                  /* no record of HyperRig's on this pedal yet: written whole now */
        kept = hyperrig_own_keep();
    if (!kept && want) {                                  /* kept only when the record says so: a full record leaves the section out */
        unsigned length;
        const uint8_t *is = hyperrig_own_section(LETTER, &length);
        if (!is || length < 1 || is[0] != want)
            kept = NO_ROOM;
    }
    return kept;
}

static void restart(void)
{
    static const uint32_t none[20];
    L0203feb8(10);                                        /* what was said leaves before the port closes */
    hyperrig_restart_with(none);
}

/* From main_task, before it starts the Bluetooth: 1 when it is to start. */
int hyperrig_bluetooth_wished(void)
{
    read();
    features.now = (uint8_t)((features.now & ~BLUETOOTH_OFF) | (features.want & BLUETOOTH_OFF));
    return !(features.want & BLUETOOTH_OFF);
}

/* From main_task, once, before the effects' pool is made: what is wished takes its memory now. */
void hyperrig_features_start(void)
{
    read();
    features.now &= BLUETOOTH_OFF;
    if ((features.want & USB_AUDIO_ON) && hyperrig_uac_memory())
        features.now |= USB_AUDIO_ON;
    features.started = 1;
}

/* Once in each turn of the control scan (hyperrig.c): Bluetooth that is off, asked for again on the pedal itself. */
void hyperrig_features_turn(void)
{
    if (!features.started || !(features.now & BLUETOOTH_OFF) || !L01c26890[MINUTE])
        return;
    (void)keep(features.want & (uint8_t)~BLUETOOTH_OFF);
    restart();
}

/* Section F of HyperRig's own record: the wishes, when they are not the default. */
unsigned hyperrig_features_put(uint8_t *to, unsigned room)
{
    read();
    if (!features.want || room < 1)
        return 0;
    to[0] = features.want;
    return 1;
}

int hyperrig_features_console(const char *rest)
{
    int kept = 0;
    read();
    if (rest[0] == 'g' && rest[1] == 'o' && !rest[2]) {
        bond_records_and_prints_print_b("HRFEAT go\n");
        restart();
    }
    if (rest[0] >= '0' && rest[0] <= '9' && !rest[1] && !((unsigned)(rest[0] - '0') & ~(unsigned)KNOWN)) {
        kept = keep((uint8_t)(rest[0] - '0'));
    } else if (rest[0]) {
        bond_records_and_prints_print_b("ERR HRFEAT <bits within %d> | go\n", KNOWN);
        return 1;
    }
    bond_records_and_prints_print_b("HRFEAT want=%d now=%d can=%d kept=%d\n", features.want, features.now, KNOWN, kept);
    return 1;
}
