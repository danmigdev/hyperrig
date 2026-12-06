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
 *   that is taken as the wish to have it again (hyperrig_features_turn): kept, and the pedal restarts with it.
 * - Bit 4 is not a wish and not the console's: the minute for letting a device in is to open once at the next start. It is kept with
 *   the wish for Bluetooth when the pedal brings it back, so that the hold ends as it does on a pedal with Bluetooth, with the minute
 *   open; the start that acts on it takes it out of the record again.
 *
 * A restart waits for the switches. The start's guard (mini/shims/entry_recovery_v2, docs/MINI_PRODUCT.md "If it does not start")
 * sends a pedal that starts with any of its three switches held to the ROM's update mode, and the hold of A and B is two switches
 * held: on one pedal the first build of this, which restarted as soon as the minute opened, came up in that mode, and a power cycle
 * with the switches left alone brought it back. So no restart of this file happens while A, B or C is down or the application's
 * gesture of A and B is not over, nor before they have been up for SETTLED_MS; the restart that HRFEAT go asks for waits the same
 * way. A hold that goes on to six seconds turns the radio off as the application has it and closes the minute: then nothing is kept
 * and the pedal does not restart.
 *
 * Console: HRFEAT says "HRFEAT want=<bits> now=<bits> can=<bits> kept=<n>": what is wished for the next start, what this start gave
 * (bit 1 only when USB audio found its memory), and the bits this firmware knows. "HRFEAT <bits>" sets the wishes and keeps them at
 * once (kept=0, or the store's answer; on a pedal without a record of HyperRig's yet the record is written whole, as Save to pedal
 * writes it, and -91 says that the wishes did not fit in it). "HRFEAT go" answers and restarts the pedal, as after the power was off,
 * so that the wishes apply.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { USB_AUDIO_ON = 1, BLUETOOTH_OFF = 2, KNOWN = USB_AUDIO_ON | BLUETOOTH_OFF, ONCE_MINUTE = 4, LETTER = 'F', NO_ROOM = -91 };
/* The application's state: its lock, whether its Bluetooth is up, the link's handle, whether the Bluetooth is still starting, whether
 * the minute for letting a device in runs, the level of each switch by its number. Its settings: the numbers of A, B and C. */
enum { S_LOCK = 58, S_BLE = 60, S_LINK = 82, S_STARTING = 1456, S_MINUTE = 1532, S_LEVEL = 1567, G_RAW = 116, SWITCHES = 3 };
enum { SETTLED_MS = 300, MINUTE_WAIT_MS = 20000 };
enum { BACK_NONE, BACK_PEDAL, BACK_ASKED };               /* a restart that waits: for Bluetooth, asked on the pedal; HRFEAT go */

extern uint8_t L01c26890[], L01c1f180[];
extern uint8_t L01c2685e[];                               /* the application's gesture of A and B: 0 when neither is down */
extern void bond_records_and_prints_print_b(const char *format, ...);
extern void hyperrig_effects_start(void);                 /* effects.c: what the sound needs of the effects comes into the RAM */
extern void storage_coordination_irq_enter(void);
extern void storage_coordination_irq_leave(void);
extern void storage_coordination_notify(int event, int what, int value);
extern uint32_t console_helpers_now_ms(void);
extern void console_helpers_key_open(uint32_t now);       /* the minute runs from now; the radio is not off any more */
extern void console_helpers_ble_advertise(void);
void hyperrig_restart_with(const uint32_t *request);      /* restart.S; does not come back */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length);
int hyperrig_own_keep(void);                              /* the whole record anew, as GSAVE writes it */
int hyperrig_uac_memory(void);                            /* uac.c: takes its memory; 1 when it has it */

static struct {
    uint8_t read, started, want, now;
    uint8_t once;                                         /* the minute is to open once at this start */
    uint8_t back;                                         /* a restart that waits for the switches (BACK_) */
    uint8_t timed, clocked;                               /* since and from are set */
    uint32_t since;                                       /* when a switch was last seen down, or the restart was asked for */
    uint32_t from;                                        /* when this start first looked for its Bluetooth, for the minute */
} features;

static void read(void)
{
    unsigned length;
    const uint8_t *kept;
    uint8_t byte;
    if (features.read)
        return;
    features.read = 1;
    kept = hyperrig_own_section(LETTER, &length);
    byte = kept && length >= 1 ? kept[0] : 0;
    features.want = byte & KNOWN;
    features.once = (byte & ONCE_MINUTE) != 0;
}

/* The wishes into the record, at once, and whether the minute opens once at the next start. 0, or the store's answer; NO_ROOM when
 * the record does not hold them afterwards. */
static int keep(uint8_t want, unsigned once)
{
    int kept;
    uint8_t byte = (uint8_t)(want | (once ? ONCE_MINUTE : 0));
    features.want = want;
    features.once = once != 0;
    kept = hyperrig_own_section_keep(LETTER, &byte, byte ? 1 : 0);
    if (kept == NO_ROOM)                                  /* no record of HyperRig's on this pedal yet: written whole now */
        kept = hyperrig_own_keep();
    if (!kept && byte) {                                  /* kept only when the record says so: a full record leaves the section out */
        unsigned length;
        const uint8_t *is = hyperrig_own_section(LETTER, &length);
        if (!is || length < 1 || is[0] != byte)
            kept = NO_ROOM;
    }
    return kept;
}

/* Whether a restart would find a switch down: A, B or C, or the application's gesture of A and B not over. */
static int held(void)
{
    unsigned f;
    if (L01c2685e[0])
        return 1;
    for (f = 0; f < SWITCHES; ++f)
        if (L01c26890[S_LEVEL + L01c1f180[G_RAW + f]])
            return 1;
    return 0;
}

/* The application's nesting of interrupts is RAM code, out of a direct call's reach from here: called through pointers the compiler
 * may not see through, as uac.c calls it. */
static void (*const volatile interrupts_off)(void) = storage_coordination_irq_enter;
static void (*const volatile interrupts_back)(void) = storage_coordination_irq_leave;

static void restart(void)
{
    static const uint32_t none[20];
    hyperrig_restart_with(none);
}

/* The minute for letting a device in, opened as the application opens it for the hold of A and B and for the console's BLE pair:
 * under its lock, noted in its events, and the advertisement made anew when no link is there. */
static void minute(void)
{
    interrupts_off();
    __asm__ volatile("csync\n.Lhr_features_lock_%=:\n"
                     "testset b[%0]\nifeq goto .Lhr_features_lock_%=\ncsync"
                     : : "r" (L01c26890 + S_LOCK) : "memory");
    console_helpers_key_open(console_helpers_now_ms());
    __asm__ volatile("csync" : : : "memory");
    *(volatile uint8_t *)(L01c26890 + S_LOCK) = 0;
    interrupts_back();
    storage_coordination_notify(32, -7, 1);
    if (!*(volatile uint16_t *)(L01c26890 + S_LINK))
        console_helpers_ble_advertise();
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
    hyperrig_effects_start();
    read();
    features.now &= BLUETOOTH_OFF;
    if ((features.want & USB_AUDIO_ON) && hyperrig_uac_memory())
        features.now |= USB_AUDIO_ON;
    features.started = 1;
}

/* Once in each turn of the control scan (hyperrig.c), every 10 ms or more; now in milliseconds. */
void hyperrig_features_turn(uint32_t now)
{
    if (!features.started)
        return;
    /* Bluetooth that is off, asked for again on the pedal itself: the minute opened with nothing to open it for. */
    if (!features.back && (features.now & BLUETOOTH_OFF) && L01c26890[S_MINUTE]) {
        features.back = BACK_PEDAL;
        features.timed = 0;
    }
    if (features.back) {
        if (!features.timed || held()) {
            features.timed = 1;
            features.since = now;
            return;
        }
        if (features.back == BACK_PEDAL && !L01c26890[S_MINUTE]) {
            features.back = BACK_NONE;                    /* held on to six seconds, or the minute ran out: not asked for after all */
            return;
        }
        if (now - features.since < SETTLED_MS)
            return;
        if (features.back == BACK_PEDAL)
            (void)keep(features.want & (uint8_t)~BLUETOOTH_OFF, 1);
        restart();
    }
    /* The start after that: the minute, once, when the Bluetooth is up. A start whose Bluetooth does not come up forgets it. */
    if (features.once) {
        if (!features.clocked) {
            features.clocked = 1;
            features.from = now;
        }
        if (!(features.now & BLUETOOTH_OFF)) {
            if (!L01c26890[S_STARTING] && L01c26890[S_BLE])
                minute();
            else if (now - features.from < MINUTE_WAIT_MS)
                return;
        }
        (void)keep(features.want, 0);
    }
}

/* Section F of HyperRig's own record: the wishes, and the minute to open once, when they are not the default. */
unsigned hyperrig_features_put(uint8_t *to, unsigned room)
{
    uint8_t byte;
    read();
    byte = (uint8_t)(features.want | (features.once ? ONCE_MINUTE : 0));
    if (!byte || room < 1)
        return 0;
    to[0] = byte;
    return 1;
}

int hyperrig_features_console(const char *rest)
{
    int kept = 0;
    read();
    if (rest[0] == 'g' && rest[1] == 'o' && !rest[2]) {
        bond_records_and_prints_print_b("HRFEAT go\n");
        features.back = BACK_ASKED;                       /* in a turn of the scan, when no switch is down */
        features.timed = 0;
        return 1;
    }
    if (rest[0] >= '0' && rest[0] <= '9' && !rest[1] && !((unsigned)(rest[0] - '0') & ~(unsigned)KNOWN)) {
        kept = keep((uint8_t)(rest[0] - '0'), 0);
    } else if (rest[0]) {
        bond_records_and_prints_print_b("ERR HRFEAT <bits within %d> | go\n", KNOWN);
        return 1;
    }
    bond_records_and_prints_print_b("HRFEAT want=%d now=%d can=%d kept=%d\n", features.want, features.now, KNOWN, kept);
    return 1;
}
