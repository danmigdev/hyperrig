/* HyperRig's own settings for every preset, beside the application's: HRSET.
 *
 *   press   1: in the Presets layout a preset comes when its switch is pressed, and not when it is let go (pairs.c). 0 at first.
 *   lpf     the input's low-pass in Hz (lowpass.c): 0 for off, or 3000 to 12000 in steps of 500. 0 at first.
 *   trim    input gain before the filters (input.c), in whole dB from -30 to 12. 0 at first.
 *
 * HRSET says "HRSET press=<0|1> lpf=<Hz> trim=<dB>". Setting one option at a time applies it in memory and returns all three.
 * A malformed or out-of-range value changes nothing. HRSET peak returns the raw and trimmed peaks since the last reading.
 * GSAVE writes section S with press in the first bit, the low-pass in hundreds of Hz and an optional signed byte for trim.
 * At zero trim, older records keep their exact layout. The section is omitted when all three settings are zero.
 *
 * Read once, in the main task, at the first turn of the control scan or when the console asks first.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include "input.h"

enum { LETTER = 'S', BYTES = 2, PRESS = 1, LOWEST = 30, HIGHEST = 120, STEP = 5 };       /* the low-pass in hundreds of Hz */

extern void bond_records_and_prints_print_b(const char *format, ...);
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
void hyperrig_lowpass_set(unsigned hz);                                              /* lowpass.c */
void hyperrig_input_set(int db);                                                     /* input.c */
void hyperrig_input_peaks(uint32_t *raw, uint32_t *trimmed);
int hyperrig_press_wished(void);
unsigned hyperrig_options_put(uint8_t *to, unsigned room);
void hyperrig_options_turn(void);
int hyperrig_options_console(const char *rest);

static struct {
    uint8_t read, press, lowpass;                         /* lowpass: hundreds of Hz, or 0 */
    int8_t trim;
} options;

static int right(unsigned hundreds)
{
    return !hundreds || (hundreds >= LOWEST && hundreds <= HIGHEST && hundreds % STEP == 0);
}

/* The record's section, the first time: what is not within its range is as at first. */
static void read(void)
{
    const uint8_t *kept;
    unsigned n;
    if (options.read)
        return;
    options.read = 1;
    kept = hyperrig_own_section(LETTER, &n);
    if (kept && n >= 1)
        options.press = kept[0] & PRESS;
    if (kept && n >= 2 && right(kept[1]))
        options.lowpass = kept[1];
    if (kept && n >= 3 && (int8_t)kept[2] >= HR_INPUT_MIN && (int8_t)kept[2] <= HR_INPUT_MAX)
        options.trim = (int8_t)kept[2];
    hyperrig_input_set(options.trim);
    hyperrig_lowpass_set(options.lowpass * 100u);
}

/* Whether a preset of the Presets layout comes at the press. */
int hyperrig_press_wished(void)
{
    read();
    return options.press;
}

/* Section S stays two bytes whenever only the older options are set. */
unsigned hyperrig_options_put(uint8_t *to, unsigned room)
{
    unsigned size;
    read();
    size = BYTES + (options.trim != 0);
    if ((!options.press && !options.lowpass && !options.trim) || room < size)
        return 0;
    to[0] = options.press;
    to[1] = options.lowpass;
    if (options.trim)
        to[2] = (uint8_t)options.trim;
    return size;
}

/* Once in each turn of the control scan: the first reads what was kept. */
void hyperrig_options_turn(void)
{
    read();
}

/* The digits at p, to its end: their number, or -1 when there are none, something else follows, it is too large, or it is not written
 * as a number is (a zero before other digits). */
static int number(const char *p)
{
    int v = 0, digits = 0;
    if (p[0] == '0' && p[1])
        return -1;
    for (; *p >= '0' && *p <= '9' && digits < 6; ++p, ++digits)
        v = 10 * v + (*p - '0');
    return digits && !*p ? v : -1;
}

static const char *after(const char *text, const char *word)
{
    while (*word && *text == *word)
        ++text, ++word;
    return *word ? 0 : text;
}

int hyperrig_options_console(const char *rest)
{
    const char *value;
    int v;
    read();
    while (*rest == ' ')
        ++rest;
    if ((value = after(rest, "press=")) != 0) {
        if ((v = number(value)) == 0 || v == 1)
            options.press = (uint8_t)v;
    } else if ((value = after(rest, "lpf=")) != 0) {
        if ((v = number(value)) >= 0 && v % 100 == 0 && v / 100 <= 255 && right((unsigned)v / 100)) {
            options.lowpass = (uint8_t)(v / 100);
            hyperrig_lowpass_set((unsigned)v);
        }
    } else if ((value = after(rest, "trim=")) != 0) {
        int negative = *value == '-';
        v = number(value + negative);
        if (negative ? v > 0 && v <= -HR_INPUT_MIN : v >= 0 && v <= HR_INPUT_MAX) {
            options.trim = (int8_t)(negative ? -v : v);
            hyperrig_input_set(options.trim);
        }
    } else if ((value = after(rest, "peak")) != 0 && !*value) {
        uint32_t raw, trimmed;
        hyperrig_input_peaks(&raw, &trimmed);
        bond_records_and_prints_print_b("HRSET peak=%d,%d\n", (int)raw, (int)trimmed);
        return 1;
    }
    bond_records_and_prints_print_b("HRSET press=%d lpf=%d trim=%d\n", options.press, options.lowpass * 100, options.trim);
    return 1;
}
