/* HyperRig's own settings for every preset, beside the application's: HRSET.
 *
 *   press   1: in the Presets layout a preset comes when its switch is pressed, and not when it is let go (pairs.c). 0 at first.
 *   lpf     the input's low-pass in Hz (lowpass.c): 0 for off, or 3000 to 12000 in steps of 500. 0 at first.
 *
 * Console: HRSET says "HRSET press=<0|1> lpf=<Hz>". "HRSET press=<0|1>" and "HRSET lpf=<Hz>" set one of them and say both; what is not
 * in its form or within its range changes nothing. They apply at once, in memory. GSAVE keeps them in HyperRig's own record (own.c,
 * section S: a byte of bits, of which the first is press, and the low-pass in hundreds of Hz). The section is left out while both are
 * as at first, so the record of a pedal that uses neither is the bytes it was; an older HyperRig leaves the section out.
 *
 * Read once, in the main task, at the first turn of the control scan or when the console asks first.
 * HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of this code has been made. */
#include <stdint.h>

enum { LETTER = 'S', BYTES = 2, PRESS = 1, LOWEST = 30, HIGHEST = 120, STEP = 5 };       /* the low-pass in hundreds of Hz */

extern void bond_records_and_prints_print_b(const char *format, ...);
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);              /* own.c */
void hyperrig_lowpass_set(unsigned hz);                                              /* lowpass.c */
int hyperrig_press_wished(void);
unsigned hyperrig_options_put(uint8_t *to, unsigned room);
void hyperrig_options_turn(void);
int hyperrig_options_console(const char *rest);

static struct {
    uint8_t read, press, lowpass;                         /* lowpass: hundreds of Hz, or 0 */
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
    hyperrig_lowpass_set(options.lowpass * 100u);
}

/* Whether a preset of the Presets layout comes at the press. */
int hyperrig_press_wished(void)
{
    read();
    return options.press;
}

/* For own.c: the section S as GSAVE keeps it; nothing while both are as at first. */
unsigned hyperrig_options_put(uint8_t *to, unsigned room)
{
    read();
    if ((!options.press && !options.lowpass) || room < BYTES)
        return 0;
    to[0] = options.press;
    to[1] = options.lowpass;
    return BYTES;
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
    }
    bond_records_and_prints_print_b("HRSET press=%d lpf=%d\n", options.press, options.lowpass * 100);
    return 1;
}
