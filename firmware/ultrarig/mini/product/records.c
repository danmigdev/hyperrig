/* A stored preset as the store keeps it, read and written whole, for the editor's copies of the presets on the computer: the earlier
 * versions of each preset, and a copy of all of them when the pedal connects. Nothing is loaded and nothing is heard: the record is read
 * from the flash, and written back as a preset is written (preset_storage_preparation_preset_write, a pair at a time, safe as a save).
 *
 * PREC n head: PREC n <length of the payload> <its checksum, hex>; 0 0 for none. PREC n: the same line, then the whole record (head and
 * payload) in lines PREC n +<up to 64 bytes in hex>, then PREC end. PREC n begin <length> <checksum>, then PREC n +<hex> lines, then
 * PREC n end: written into preset n (1A to 10C) when it is whole and its checksum right; PREC n ok, or PREC n bad.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { PRESETS = 30, HEAD = 40, LIMIT = 1880, MAGIC = 0x51474b54, LINE = 64 };

extern int preset_storage_address(unsigned preset);
extern void preset_storage_preparation_prepare(void);
extern int preset_storage_preparation_record_copy(unsigned address, void *to);
extern int preset_storage_preparation_preset_write(unsigned preset, const void *head, const void *payload, unsigned length);
extern uint32_t preset_storage_checksum(const void *data, unsigned length);
extern void bond_records_and_prints_print_b(const char *format, ...);
extern void *L0203c15c(uint32_t bytes);                   /* gives memory, or 0 */
extern void L0203d218(void *memory);                      /* takes it back */
int hyperrig_records_console(const char *rest);

static struct {
    uint8_t *record;                                      /* the one being written, HEAD + LIMIT bytes, or 0 */
    uint16_t at, length;
    uint32_t sum;
    uint8_t preset;
} in;

static uint32_t word(const uint8_t *p)
{
    return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24;
}

static int hex(unsigned c)
{
    return c - '0' < 10 ? (int)(c - '0') : c - 'a' < 6 ? (int)(c - 'a' + 10) : -1;
}

static const char *number(const char *p, unsigned *n, unsigned base)
{
    int d;
    *n = 0;
    while ((d = hex((unsigned char)*p)) >= 0 && d < (int)base)
        *n = *n * base + d, ++p;
    return p;
}

static int starts(const char *p, const char *word_)
{
    while (*word_)
        if (*p++ != *word_++)
            return 0;
    return 1;
}

static void drop(void)
{
    if (in.record)
        L0203d218(in.record);
    in.record = 0;
}

static void say(unsigned preset, int all)
{
    uint8_t *record = L0203c15c(HEAD + LIMIT);
    int address, length = 0, i, k;
    char text[2 * LINE + 1];
    if (!record) {
        bond_records_and_prints_print_b("PREC %d bad\n", preset);
        return;
    }
    preset_storage_preparation_prepare();
    address = preset_storage_address(preset);
    if (address)
        length = preset_storage_preparation_record_copy(address, record);
    if (length <= HEAD || word(record) != MAGIC)
        length = 0;
    bond_records_and_prints_print_b("PREC %d %d %08x\n", preset, length ? length - HEAD : 0, length ? word(record + 8) : 0);
    for (i = 0; all && i < length; i += LINE) {
        for (k = 0; k < LINE && i + k < length; ++k) {
            text[2 * k] = "0123456789abcdef"[record[i + k] >> 4];
            text[2 * k + 1] = "0123456789abcdef"[record[i + k] & 15];
        }
        text[2 * k] = 0;
        bond_records_and_prints_print_b("PREC %d +%s\n", preset, text);
    }
    if (all)
        bond_records_and_prints_print_b("PREC end\n");
    L0203d218(record);
}

/* The record that came, whole and right, into its preset: 1 when it was written. */
static int put(void)
{
    const uint8_t *r = in.record;
    if (in.at != HEAD + in.length || word(r) != MAGIC || word(r + 4) != in.length || word(r + 8) != in.sum
        || preset_storage_checksum(r + HEAD, in.length) != in.sum)
        return 0;
    return !preset_storage_preparation_preset_write(in.preset, r, r + HEAD, in.length);
}

int hyperrig_records_console(const char *rest)
{
    unsigned preset, n;
    const char *p = number(rest, &preset, 10);
    if (p == rest || preset >= PRESETS || (*p != ' ' && *p)) {
        bond_records_and_prints_print_b("PREC bad\n");
        return 1;
    }
    if (!*p || starts(p, " head")) {
        say(preset, !*p);
        return 1;
    }
    if (starts(p, " begin ")) {
        unsigned length, sum;
        p = number(p + 7, &length, 10);
        if (*p == ' ')
            number(p + 1, &sum, 16);
        drop();
        if (*p != ' ' || length > LIMIT || !(in.record = L0203c15c(HEAD + LIMIT))) {
            bond_records_and_prints_print_b("PREC %d bad\n", preset);
            return 1;
        }
        in.preset = preset, in.at = 0, in.length = length, in.sum = sum;
        bond_records_and_prints_print_b("PREC %d begin\n", preset);
        return 1;
    }
    if (starts(p, " +") && in.record && in.preset == preset) {
        int high, low;
        for (p += 2; (high = hex((unsigned char)p[0])) >= 0 && (low = hex((unsigned char)p[1])) >= 0 && in.at < HEAD + LIMIT; p += 2)
            in.record[in.at++] = high << 4 | low;
        bond_records_and_prints_print_b("PREC %d %d\n", preset, in.at);
        return 1;
    }
    if (starts(p, " end") && in.record && in.preset == preset) {
        n = put();
        drop();
        bond_records_and_prints_print_b(n ? "PREC %d ok\n" : "PREC %d bad\n", preset);
        return 1;
    }
    drop();
    bond_records_and_prints_print_b("PREC %d bad\n", preset);
    return 1;
}
