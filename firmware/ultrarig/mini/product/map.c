/* MIDI's map of the player's own: each message that comes (a program change, a controller, a note) to an action; and the same message
 * out when what it acts on changes on the pedal, so a controller's lights and screen follow.
 *
 * An entry is eight bytes: the kind of message (1 program change, 2 controller, 3 note), the channel (0: as MIDI's settings take
 * them, or 1 to 16), its number, the value it needs (255: any), and an action: its kind and three bytes.
 *   1 to 10   the actions of the switches (actions.c): a scene, a preset and a scene, the next and the preset before, the next scene
 *             and the one before, a tap, a block on and off, the tuner, the amp; done when the value is 64 or more (a note: when it
 *             is pressed), so a controller that sends 127 and 0 for one press does it once
 *   20        a block (a: its kind, b: which of that kind, or a: its place and b: 255) on from 64, off below; a note on and off is
 *             a block on while the key is held
 *   21        a knob (a: the kind of block, the first of it in the chain; b: the knob from 0) along its way, 0 to 127
 *   22, 23    the next bank and the bank before: the same place in it
 *   24        the volume, as MIDI's controller of the volume
 *   25        the next guitar profile (actions.c), once a press
 * An entry that matches comes before the fixed numbers of MIDI's settings, which then do nothing with that message. Entries of
 * kinds 2, 20 and 21 are told: the preset that becomes the one of the entry, the block that is switched, the knob that moves.
 *
 * The entries are kept in HyperRig's own record (own.c, section M). MAP: the entries; MAP k =<16 hex digits>: entry k; MAP last:
 * the last message that came, for the editor to learn one from.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { ENTRIES = 24, BYTES = 8, ANY = 255, PLACE = 255, PRESETS = 30, BANK = 3, G_PRESET = 92, EVENT_ENABLE = 101, EVENT_PARAMETER = 112 };
enum { PROGRAM = 1, CONTROL = 2, NOTE = 3 };
enum { A_PRESET = 2, A_BLOCK = 20, A_KNOB = 21, A_BANK_UP = 22, A_BANK_DOWN = 23, A_VOLUME = 24, A_GUITAR = 25, A_LAST_SWITCH = 10 };

extern uint8_t L01c1f180[];
extern void bond_records_and_prints_print_b(const char *format, ...);
extern int preset_storage_available(unsigned preset);
extern int preset_loader_load(unsigned preset);
extern int slot_commands_enable_command(unsigned slot, unsigned on);
extern unsigned preset_application_effect_enabled(unsigned slot);
extern int preset_application_effect_type(unsigned slot);
extern const int16_t *preset_application_metadata(unsigned type, unsigned parameter);
extern int preset_application_parameter(unsigned slot, unsigned parameter);
extern int dispatch_helpers_parameter_apply(unsigned slot, unsigned parameter, int value, unsigned glide);
extern void panel_inputs_event_queue(unsigned kind, unsigned a, unsigned b);
extern uint8_t L01c1f7e0[];                                                          /* the glide of MIDI's knobs */
int hyperrig_action(const uint8_t *a, uint32_t clock, uint32_t ms);                 /* actions.c */
int hyperrig_block_of(unsigned kind, unsigned n);                                    /* ramp.c */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
int hyperrig_midi_put(unsigned status, unsigned a, unsigned b);                      /* midi.c: 1 when it is in the packet */
void hyperrig_midi_set_volume(unsigned value);                                       /* midi.c */
int hyperrig_map_message(const uint8_t *m, uint32_t clock, uint32_t ms);
void hyperrig_map_heard(const uint8_t *m);
void hyperrig_map_tell(void);
void hyperrig_map_forget(void);
unsigned hyperrig_map_put(uint8_t *to, unsigned room);
int hyperrig_map_console(const char *rest);

static struct {
    uint8_t entry[ENTRIES][BYTES];
    int16_t told[ENTRIES];                                /* what was told of each, or -1 */
    uint8_t read, last[3], heard;
} map;

static void chosen(void)
{
    unsigned n, i, k;
    const uint8_t *kept;
    if (map.read)
        return;
    map.read = 1;
    kept = hyperrig_own_section('M', &n);
    for (k = 0; k < ENTRIES; ++k) {
        for (i = 0; i < BYTES; ++i)
            map.entry[k][i] = kept && k * BYTES + i < n ? kept[k * BYTES + i] : 0;
        map.told[k] = -1;
    }
}

/* The kind of message of a status, as the entries have it; 0 for none. */
static unsigned kind_of(unsigned status, unsigned value)
{
    switch (status >> 4) {
    case 0xc: return PROGRAM;
    case 0xb: return CONTROL;
    case 0x9: return NOTE;
    case 0x8: return NOTE;                                /* a key let go: a note of value 0 */
    }
    (void)value;
    return 0;
}

static int matches(const uint8_t *e, const uint8_t *m, unsigned value)
{
    return e[0] && e[0] == kind_of(m[0], value) && (!e[1] || e[1] == (m[0] & 15) + 1) && e[2] == m[1]
        && (e[3] == ANY || e[0] == NOTE || e[3] == value);    /* a note: any velocity, and its release */
}

static void knob(const uint8_t *a, unsigned value)
{
    int slot = hyperrig_block_of(a[1], 0), to;
    const int16_t *range;
    if (slot < 0 || !(range = preset_application_metadata(a[1], a[2])))
        return;
    to = range[0] + ((range[1] - range[0]) * (int)value + 63) / 127;
    if (to == preset_application_parameter(slot, a[2]))
        return;
    dispatch_helpers_parameter_apply(slot, a[2], to, L01c1f7e0[0]);
    panel_inputs_event_queue(EVENT_PARAMETER, slot, a[2]);
}

static int bank(int step)
{
    int preset = *(volatile int32_t *)(L01c1f180 + G_PRESET), to;
    if (preset < 0)
        preset = 0;
    to = (preset + step * BANK + PRESETS) % PRESETS;
    if (!preset_storage_available(to))
        return 0;
    return !preset_loader_load(to);
}

/* A message that came, after the checks of MIDI's settings (its channel, an echo); 0 when no entry takes it, else what it cost. */
int hyperrig_map_message(const uint8_t *m, uint32_t clock, uint32_t ms)
{
    unsigned k, value = (m[0] >> 4) == 0xc ? 0 : (m[0] >> 4) == 0x8 ? 0 : m[2], on = value >= 64 || ((m[0] >> 4) == 0x9 && value), taken = 0;
    chosen();
    for (k = 0; k < ENTRIES; ++k) {
        const uint8_t *e = map.entry[k], *a = e + 4;
        int slot;
        unsigned once = on || e[0] == PROGRAM || (e[0] == CONTROL && e[3] != ANY);      /* a press, or the value it asks for */
        if (!matches(e, m, value))
            continue;
        taken = 1;
        if (a[0] && (a[0] <= A_LAST_SWITCH || a[0] == A_GUITAR)) {
            if (once)
                hyperrig_action(a, clock, ms);
        } else if (a[0] == A_BLOCK) {
            if ((slot = hyperrig_block_of(a[1], a[2])) >= 0 && preset_application_effect_enabled(slot) != on) {
                slot_commands_enable_command(slot, on);
                panel_inputs_event_queue(EVENT_ENABLE, slot, 0);
            }
        } else if (a[0] == A_KNOB)
            knob(a, e[0] == PROGRAM ? 127 : value);
        else if (a[0] == A_BANK_UP || a[0] == A_BANK_DOWN) {
            if (once)
                bank(a[0] == A_BANK_UP ? 1 : -1);
        } else if (a[0] == A_VOLUME)
            hyperrig_midi_set_volume(value);
    }
    return taken;
}

/* Every message that came, for MAP last. */
void hyperrig_map_heard(const uint8_t *m)
{
    map.last[0] = m[0], map.last[1] = m[1], map.last[2] = m[2];
    ++map.heard;
}

/* Once in a turn in which MIDI tells: the entries whose preset, block or knob changed. */
void hyperrig_map_tell(void)
{
    unsigned k;
    int preset = *(volatile int32_t *)(L01c1f180 + G_PRESET);
    chosen();
    for (k = 0; k < ENTRIES; ++k) {
        const uint8_t *e = map.entry[k], *a = e + 4;
        unsigned status = e[0] == PROGRAM ? 0xc0 : e[0] == CONTROL ? 0xb0 : 0x90, sent = 1;       /* on the channel of MIDI's out */
        int now = -1, slot;
        const int16_t *range;
        if (!e[0])
            continue;
        if (a[0] == A_PRESET)
            now = preset == a[1];
        else if (a[0] == A_BLOCK && (slot = hyperrig_block_of(a[1], a[2])) >= 0)
            now = preset_application_effect_enabled(slot) ? 1 : 0;
        else if (a[0] == A_KNOB && (slot = hyperrig_block_of(a[1], 0)) >= 0 && (range = preset_application_metadata(a[1], a[2])) && range[1] > range[0])
            now = ((preset_application_parameter(slot, a[2]) - range[0]) * 127 + (range[1] - range[0]) / 2) / (range[1] - range[0]);
        if (now == map.told[k])
            continue;
        if (now >= 0 && !(a[0] == A_PRESET && !now)) {
            if (e[0] == PROGRAM)
                sent = hyperrig_midi_put(status, e[2], 0);
            else if (a[0] == A_KNOB)
                sent = hyperrig_midi_put(status, e[2], now > 127 ? 127 : now);
            else
                sent = hyperrig_midi_put(now || e[0] == CONTROL ? status : 0x80, e[2], now ? (e[3] != ANY ? e[3] : 127) : 0);
        }
        if (!sent)
            return;                                       /* no room in this packet: the rest in the next turn */
        map.told[k] = now;
    }
}

/* A device that came: every entry is told anew. */
void hyperrig_map_forget(void)
{
    unsigned k;
    chosen();
    for (k = 0; k < ENTRIES; ++k)
        map.told[k] = -1;
}

/* --- kept and said --- */

unsigned hyperrig_map_put(uint8_t *to, unsigned room)
{
    unsigned k, i, n = 0;
    chosen();
    for (k = 0; k < ENTRIES && n + BYTES <= room; ++k)
        for (i = 0; i < BYTES; ++i)
            to[n++] = map.entry[k][i];
    return n;
}

static int hex(unsigned c)
{
    return c - '0' < 10 ? (int)(c - '0') : c - 'a' < 6 ? (int)(c - 'a' + 10) : -1;
}

static void say(unsigned k)
{
    const uint8_t *e = map.entry[k];
    bond_records_and_prints_print_b("MAP %d %02x%02x%02x%02x%02x%02x%02x%02x\n", k, e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7]);
}

/* MAP: every entry that is not empty, then MAP end; MAP k =<16 hex digits>: entry k, then its line; MAP last: MAP last <status> <a> <b>
 * <how many came, modulo 256>. */
int hyperrig_map_console(const char *rest)
{
    unsigned k = 0, n;
    chosen();
    if (rest[0] == 'l' && rest[1] == 'a' && rest[2] == 's' && rest[3] == 't') {
        bond_records_and_prints_print_b("MAP last %02x %02x %02x %d\n", map.last[0], map.last[1], map.last[2], map.heard);
        return 1;
    }
    if (rest[0] >= '0' && rest[0] <= '9') {
        uint8_t bytes[BYTES];
        int high, low;
        const char *p = rest;
        while (*p >= '0' && *p <= '9')
            k = 10 * k + (*p++ - '0');
        if (k < ENTRIES && p[0] == ' ' && p[1] == '=') {
            for (n = 0; n < BYTES && (high = hex(p[2 + 2 * n])) >= 0 && (low = hex(p[3 + 2 * n])) >= 0; ++n)
                bytes[n] = high << 4 | low;
            if (n == BYTES && !p[2 + 2 * n]) {
                for (n = 0; n < BYTES; ++n)
                    map.entry[k][n] = bytes[n];
                map.told[k] = -1;
            }
        }
        if (k < ENTRIES)
            say(k);
        return 1;
    }
    for (k = 0; k < ENTRIES; ++k)
        if (map.entry[k][0])
            say(k);
    bond_records_and_prints_print_b("MAP end\n");
    return 1;
}
