/* HyperRig's own settings, kept as the record of preset 31 (11A) in the application's preset store.
 *
 * The record TKGX that GSAVE keeps (midi.c) is full. Presets 31 and 32 (11A and 11B) are HyperRig's instead: ten banks of three
 * are the presets, and the eleventh is closed to them (the bank step, the preset step, the loader and the store, each under
 * MINI_PRODUCT). The store keeps two presets in a block of 4 KB and writes a pair anew in a spare block before the old one goes,
 * so the record is as safe as a preset is: preset_storage_preparation_preset_write writes it, with the sibling as it was.
 *
 * The record is a preset's head (TKGQ, the length, preset_storage_checksum of what follows, 0, a name) and a payload of HyperRig's:
 * OWN_TAG, a version, and sections, each a letter, its length and its bytes. A section that is not known is left out when read;
 * one that is known and shorter or longer is taken as far as it goes, so an older or a newer HyperRig keeps what it can.
 *
 * Presets that were in 11A and 11B before are moved, the first time the record is written, into the first free slots of the thirty,
 * as they are stored (their name, their scenes): nothing of them is lost. When no slot is free for 11A, nothing is written over and
 * the keep says NO_ROOM, until a slot is freed; 11B, which nothing writes over, waits for a free slot the same way.
 *
 * Read once, the first time it is asked for, in the main task; written by GSAVE when it differs from what was kept. A section that puts
 * nothing is left out, so a record without the stage view's tiles is the same as before them.
 *
 * The stage view's rows (TILES, section T) are the editor's bytes, kept here as they come, up to 64: what fills each row of the stage
 * view, which the firmware does not read. They follow the pedal from one computer to another.
 *
 * The Bluetooth MIDI controllers that are let in again (ble_midi.c, section C) are written by the pedal itself when it learns or
 * forgets one: hyperrig_own_section_keep puts that section anew into the record as it was kept, with every other section as it is
 * there, so that nothing that was changed and not saved is written with it.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { OWN_PRESET = 30, CLOSED = 30, PRESETS = 32, HEAD = 40, BYTES = 508, MAGIC = 0x51474b54, VERSION = 1, NAME = 16, NAME_BYTES = 24 };
enum { AT_VERSION = 4, AT_SECTIONS = 5, LIMIT = 1880, NO_ROOM = -91, NO_MEMORY = -100, OLD_PAIR = 31, TILE_BYTES = 64 };
static const char OWN_TAG[4] = { 'H', 'R', 'S', '1' };

extern int preset_storage_address(unsigned preset);
extern void preset_storage_preparation_prepare(void);
extern int preset_storage_preparation_preset_write(unsigned preset, const void *head, const void *payload, unsigned length);
extern uint32_t preset_storage_checksum(const void *data, unsigned length);
extern int storage_control_read(unsigned address, void *to, unsigned length);
extern int preset_storage_available(unsigned preset);
extern int preset_storage_preparation_record_copy(unsigned address, void *to);       /* the whole record; 0 for none */
extern void *L0203c15c(uint32_t bytes);                   /* gives memory, or 0 */
extern void L0203d218(void *memory);                      /* takes it back */
extern void bond_records_and_prints_print_b(const char *format, ...);

int hyperrig_own_refuses(unsigned preset);
int hyperrig_own_keep(void);
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);
int hyperrig_own_console(const char *rest);
int hyperrig_tiles_console(const char *rest);
unsigned hyperrig_pairs_put(uint8_t *to, unsigned room);                             /* pairs.c */
unsigned hyperrig_map_put(uint8_t *to, unsigned room);                               /* map.c */
unsigned hyperrig_ble_midi_put(uint8_t *to, unsigned room);                          /* ble_midi.c */
void hyperrig_ble_midi_read(void);
void hyperrig_profile_turn(void);                                                   /* profiles.c: its section read the first time */
void hyperrig_options_turn(void);                                                   /* options.c: the same */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length);
static unsigned tiles_put(uint8_t *to, unsigned room);

/* The sections, by their letter: what each puts in and takes back. */
struct section {
    uint8_t letter;
    unsigned (*put)(uint8_t *to, unsigned room);           /* how many bytes it put */
};
unsigned hyperrig_profiles_put(uint8_t *to, unsigned room);                          /* profiles.c */
unsigned hyperrig_features_put(uint8_t *to, unsigned room);                          /* features.c */
unsigned hyperrig_options_put(uint8_t *to, unsigned room);                           /* options.c */
static const struct section sections[] = {
    { 'P', hyperrig_pairs_put },                          /* the pairs A+B and B+C in Custom */
    { 'M', hyperrig_map_put },                            /* MIDI's map */
    { 'T', tiles_put },                                   /* the stage view's rows, the editor's bytes */
    { 'C', hyperrig_ble_midi_put },                       /* the Bluetooth MIDI controllers that are let in again */
    { 'G', hyperrig_profiles_put },                       /* the guitar profiles, and the one in use */
    { 'F', hyperrig_features_put },                       /* the parts turned on for the next start, when not the default */
    { 'S', hyperrig_options_put },                        /* HyperRig's own settings for every preset, when not as at first */
};

static struct {
    uint32_t kept;                                        /* the checksum of what is kept, or 0 */
    uint16_t length;                                      /* of the payload read, 0 when there is none of HyperRig's */
    uint8_t read, writing, found, moved;
    uint8_t page[HEAD + BYTES] __attribute__((aligned(4)));   /* the store reads the head by words */
} own;

static struct {
    uint8_t read, length;
    uint8_t bytes[TILE_BYTES];
} tiles;
_Static_assert(HEAD + BYTES <= 1920 && BYTES + 4 <= 1880, "a preset's record");

static uint32_t word(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static void put_word(uint8_t *p, uint32_t v)
{
    p[0] = v, p[1] = v >> 8, p[2] = v >> 16, p[3] = v >> 24;
}

static int tagged(const uint8_t *p)
{
    unsigned i;
    for (i = 0; i < sizeof OWN_TAG; ++i)
        if (p[i] != (uint8_t)OWN_TAG[i])
            return 0;
    return 1;
}

/* The record as it is in the store, into own.page; once. */
static void read_once(void)
{
    uint8_t *head = own.page, *payload = own.page + HEAD;
    uint32_t length;
    int address;
    if (own.read)
        return;
    own.read = 1;
    own.length = 0;
    preset_storage_preparation_prepare();
    address = preset_storage_address(OWN_PRESET);
    if (!address || storage_control_read(address, head, HEAD) || word(head) != MAGIC)
        return;
    own.found = 1;                                        /* something is there: a preset of before, or HyperRig's */
    length = word(head + 4);
    if (length < AT_SECTIONS || length > BYTES || storage_control_read(address + HEAD, payload, length))
        return;
    if (word(head + 8) != preset_storage_checksum(payload, length) || !tagged(payload))
        return;
    own.length = length;
    own.kept = word(head + 8);
}

/* The bytes of a section as they were read, and their length; 0 when the record has none. */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length)
{
    const uint8_t *p, *end;
    read_once();
    p = own.page + HEAD + AT_SECTIONS;
    end = own.page + HEAD + own.length;
    while (own.length && p + 3 <= end) {
        unsigned n = p[1] | p[2] << 8;
        if (p + 3 + n > end)
            break;
        if (p[0] == letter) {
            *length = n;
            return p + 3;
        }
        p += 3 + n;
    }
    *length = 0;
    return 0;
}

/* The stage view's tiles, from the record the first time. A longer section is taken as far as it goes. */
static void tiles_chosen(void)
{
    const uint8_t *kept;
    unsigned n, i;
    if (tiles.read)
        return;
    tiles.read = 1;
    kept = hyperrig_own_section('T', &n);
    if (!kept)
        n = 0;
    if (n > TILE_BYTES)
        n = TILE_BYTES;
    for (i = 0; i < n; ++i)
        tiles.bytes[i] = kept[i];
    tiles.length = n;
}

static unsigned tiles_put(uint8_t *to, unsigned room)
{
    unsigned i;
    tiles_chosen();
    if (room < tiles.length)
        return 0;
    for (i = 0; i < tiles.length; ++i)
        to[i] = tiles.bytes[i];
    return tiles.length;
}

/* Presets 31 and 32 are HyperRig's: the store writes them for own.c alone. */
int hyperrig_own_refuses(unsigned preset)
{
    return preset >= CLOSED && preset < PRESETS && !own.writing;
}

/* A preset of before in 11A or 11B: into the first free slot of the thirty, and out of its own. 1 when it went, or there was none; 0 when
 * no slot is free; else the store's error. */
static int move_out(unsigned preset)
{
    uint8_t *record;
    int address = preset_storage_address(preset), length, to, result;
    if (!address)
        return 1;
    if (!(record = L0203c15c(HEAD + LIMIT)))
        return NO_MEMORY;
    length = preset_storage_preparation_record_copy(address, record);
    if (length <= HEAD || (preset == OWN_PRESET && tagged(record + HEAD))) {
        L0203d218(record);
        return length < 0 ? length : 1;                   /* nothing there, or HyperRig's own */
    }
    for (to = 0; to < CLOSED && preset_storage_available(to); ++to)
        ;
    result = to == CLOSED ? 0 : preset_storage_preparation_preset_write(to, record, record + HEAD, length - HEAD);
    L0203d218(record);
    if (to == CLOSED || result)
        return to == CLOSED ? 0 : result;
    if (preset == OLD_PAIR) {
        own.writing = 1;                                  /* 11B is empty now: it moves once */
        result = preset_storage_preparation_preset_write(preset, 0, 0, 0);
        own.writing = 0;
        if (result)
            return result;
    }
    return 1;
}

#ifdef HYPERRIG_CLASSIC_BONDS
/* Keep an 11B preset left by earlier firmware before provisioning the private Classic file. */
int hyperrig_own_move_old_pair(void)
{
    return move_out(OLD_PAIR);
}
#endif

/* With GSAVE: the record anew, when it differs from what is kept. 0, or the store's error, or NO_ROOM. */
int hyperrig_own_keep(void)
{
    uint8_t *head = own.page, *payload = own.page + HEAD;
    unsigned length = AT_SECTIONS, i;
    uint32_t sum;
    int result;
    read_once();
    tiles_chosen();                                       /* read before the page is written over */
    hyperrig_ble_midi_read();
    hyperrig_profile_turn();
    hyperrig_options_turn();
    for (i = 0; i < sizeof OWN_TAG; ++i)
        payload[i] = OWN_TAG[i];
    payload[AT_VERSION] = VERSION;
    for (i = 0; i < sizeof sections / sizeof sections[0]; ++i) {
        unsigned n;
        if (!sections[i].put || length + 3 > BYTES)
            continue;
        n = sections[i].put(payload + length + 3, BYTES - length - 3);
        if (!n)
            continue;
        payload[length] = sections[i].letter;
        payload[length + 1] = n;
        payload[length + 2] = n >> 8;
        length += 3 + n;
    }
    sum = preset_storage_checksum(payload, length);
    if (own.length == length && own.kept == sum)
        return 0;
    if (!own.moved) {
        int first = own.length ? 1 : move_out(OWN_PRESET), second;
        if (first <= 0)
            return first ? first : NO_ROOM;               /* a preset of before stays in 11A until a slot is free */
        second = move_out(OLD_PAIR);
        if (second < 0)
            return second;
        own.moved = second == 1;                          /* 11B without a free slot: tried again at the next keep */
    }
    put_word(head, MAGIC);
    put_word(head + 4, length);
    put_word(head + 8, sum);
    put_word(head + 12, 0);
    for (i = 0; i < NAME_BYTES; ++i)
        head[NAME + i] = i < 8 ? "HyperRig"[i] : 0;
    own.writing = 1;
    result = preset_storage_preparation_preset_write(OWN_PRESET, head, payload, length);
    own.writing = 0;
    if (!result) {
        own.length = length;
        own.kept = sum;
        own.found = 1;
    }
    return result;
}

/* One section anew, into the record as it was kept: the others as they are there, this one at the end, or none when length is 0. 0, or
 * the store's error; NO_ROOM when it does not fit, or when 11A has no record of HyperRig's yet (the next GSAVE writes it). */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length)
{
    uint8_t *head = own.page, *payload = own.page + HEAD, *p, *end, *to;
    unsigned n, i;
    uint32_t sum;
    int result;
    read_once();
    tiles_chosen();
    if (!own.length)
        return NO_ROOM;
    p = to = payload + AT_SECTIONS;
    end = payload + own.length;
    while (p + 3 <= end) {
        n = p[1] | p[2] << 8;
        if (p + 3 + n > end)
            break;
        if (p[0] != letter)
            for (i = 0; i < 3 + n; ++i)
                *to++ = p[i];
        p += 3 + n;
    }
    n = (unsigned)(to - payload);
    if (length && n + 3 + length > BYTES)
        return NO_ROOM;
    if (length) {
        to[0] = (uint8_t)letter;
        to[1] = (uint8_t)length;
        to[2] = (uint8_t)(length >> 8);
        for (i = 0; i < length; ++i)
            to[3 + i] = bytes[i];
        n += 3 + length;
    }
    own.length = (uint16_t)n;                             /* the page is the record to be kept */
    sum = preset_storage_checksum(payload, n);
    if (sum == own.kept)
        return 0;
    put_word(head + 4, n);
    put_word(head + 8, sum);
    own.writing = 1;
    result = preset_storage_preparation_preset_write(OWN_PRESET, head, payload, n);
    own.writing = 0;
    own.kept = result ? 0 : sum;                          /* not written: the next GSAVE writes it */
    return result;
}

/* OWN: OWN <1 when the record is HyperRig's> <the payload's length> <1 when something was in 11A>. OWN keep: written now, as GSAVE does. */
int hyperrig_own_console(const char *rest)
{
    int result = 0;
    if (rest[0] == 'k' && rest[1] == 'e' && rest[2] == 'e' && rest[3] == 'p')
        result = hyperrig_own_keep();
    else
        read_once();
    bond_records_and_prints_print_b("OWN %d %d %d %d\n", own.length > 0, own.length, own.found, result);
    return 1;
}

static int hex_digit(unsigned c)
{
    return c - '0' < 10 ? (int)(c - '0') : c - 'a' < 6 ? (int)(c - 'a' + 10) : -1;
}

/* TILES: the stage view's rows, as the editor set them; TILES =<hex>: these bytes (2 to 128 hex digits, an even count); TILES =: none,
 * the editor's default. A wrong form changes nothing. The answer is always TILES <hex>, or TILES none. Kept by GSAVE. */
int hyperrig_tiles_console(const char *rest)
{
    uint8_t bytes[TILE_BYTES];
    char text[2 * TILE_BYTES + 1];
    const char *p = rest + 1;
    unsigned n = 0, i;
    int high, low;
    tiles_chosen();
    if (*rest == '=') {
        while (n < TILE_BYTES && (high = hex_digit((unsigned char)p[0])) >= 0 && (low = hex_digit((unsigned char)p[1])) >= 0) {
            bytes[n++] = high << 4 | low;
            p += 2;
        }
        if (!*p) {
            for (i = 0; i < n; ++i)
                tiles.bytes[i] = bytes[i];
            tiles.length = n;
        }
    }
    for (i = 0; i < tiles.length; ++i) {
        text[2 * i] = "0123456789abcdef"[tiles.bytes[i] >> 4];
        text[2 * i + 1] = "0123456789abcdef"[tiles.bytes[i] & 15];
    }
    text[2 * i] = 0;
    bond_records_and_prints_print_b("TILES %s\n", tiles.length ? text : "none");
    return 1;
}
