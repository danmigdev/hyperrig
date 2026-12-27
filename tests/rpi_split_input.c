/* Offline signal check for the translated Pi application. Run with the split-input-check target in platform/rpi. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hrpedal.h"

static void answer(const uint8_t *bytes, unsigned count, void *unused)
{
    (void)unused;
    if (count >= 3 && !memcmp(bytes, "ERR", 3)) {
        fprintf(stderr, "%.*s", (int)count, (const char *)bytes);
        exit(1);
    }
}

static void command(const char *text)
{
    if (hr_pedal_line(text, answer, NULL))
        exit(1);
}

/* The same tone on either jack. Give the filters, gain and latency compensation time to settle. */
static double level(int a, int b, int stereo)
{
    int32_t l[HR_PEDAL_FRAMES], r[HR_PEDAL_FRAMES], out[HR_PEDAL_FRAMES], other[HR_PEDAL_FRAMES];
    double sum = 0;
    for (int n = 0; n < 300; ++n) {
        for (int i = 0; i < HR_PEDAL_FRAMES; ++i) {
            int32_t v = (int32_t)(180000 * sin(i * 6.283185307179586 * 16 / HR_PEDAL_FRAMES));   /* 6 kHz */
            l[i] = a * v;
            r[i] = b * v;
        }
        hr_pedal_input_block(l, stereo ? r : NULL, out, other);
        if (n >= 280)
            for (int i = 0; i < HR_PEDAL_FRAMES; ++i)
                sum += (double)out[i] * out[i] + (double)other[i] * other[i];
    }
    if (hr_pedal_fault())
        exit(1);
    return sqrt(sum / (40 * HR_PEDAL_FRAMES));
}

static void check(const char *name, double ratio, double want)
{
    printf("%s %.6f (expected %.6f)\n", name, ratio, want);
    if (!isfinite(ratio) || fabs(ratio - want) > 0.005)
        exit(1);
}

int main(int argc, char **argv)
{
    if (argc != 3 || !hr_pedal_has_split_input() || hr_pedal_start(argv[1], 2))
        return 2;
    const int pre = !strcmp(argv[2], "P");
    command("AMPX 0");
    command("LIM 0");
    command("GAIN 0 0");
    command("STW 100");
    const double mono = level(1, 0, 0);
    if (mono < 1000)
        return 1;
    /* A saved pedal trim must never attenuate the Pi's already trimmed signal again. */
    command("HRSET trim=-12");
    check("no second trim inside a copy", level(1, 0, 0) / mono, 1);
    command("HRSET trim=0");
    check("empty left", level(1, 0, 1) / mono, 0.5);
    check("empty right", level(0, 1, 1) / mono, 0.5);
    command(pre ? "FXA P 99 boost" : "FXA Q 99 boost");
    command("FXP 0 0 6");
    command("FXL 0 1");
    command(pre ? "FXXO P 0 0 1" : "FXXO Q 0 0 1");
    double a = level(1, 0, 1), b = level(0, 1, 1);
    check("left through A, B dry", a / b, pow(10, 6.0 / 20));
    check("mono feeds both branches", level(1, 0, 0) / (a + b), 1);
    command(pre ? "FXA P 99 boost" : "FXA Q 99 boost");
    command("FXP 1 0 -6");
    command("FXL 1 2");
    command("GAIN -3 0");
    command("HPF 80");
    b = level(0, 1, 1);
    command("HRSET lpf=6000");
    if (hr_pedal_turn(answer, NULL))                       /* the control scan enables the filter */
        return 1;
    check("right low-pass at cutoff", level(0, 1, 1) / b, sqrt(0.5));
    for (int st = 0; st < 2; ++st) {
        command(st ? "STW 100" : "STW 0");
        a = level(1, 0, 1);
        b = level(0, 1, 1);
        check("separate gains", a / b, pow(10, 12.0 / 20));
        check("same input on A and B", level(1, 1, 1) / level(1, 0, 0), 1);
    }
    command("FXE 0 0");
    check("bypass A", level(1, 0, 1) / b, pow(10, 6.0 / 20));
    check("B unchanged", level(0, 1, 1) / b, 1);
    command(pre ? "FXMIX P 0 -6 0" : "FXMIX Q 0 -6 0");
    check("A mixer matches B boost", level(1, 0, 1) / level(0, 1, 1), 1);
    command(pre ? "FXMIX P 0 0 0" : "FXMIX Q 0 0 0");
    command("FXL 0 0");
    check("later split gets the shared signal", level(1, 0, 1) / level(0, 1, 1), 1);

    /* A long branch, or one with an AMP, plays in its own copy behind an EQ placeholder. */
    const int copies[] = {0, 1, 2};
    hr_pedal_lane(copies, 3);
    for (int i = 1; i <= 2; ++i) {
        hr_pedal_use(i);
        if (hr_pedal_start(argv[1], 2))
            return 2;
        command("AMPX 0");
        command("FXA Q 99 boost");
        command(i == 1 ? "FXP 0 0 -6" : "FXP 0 0 6");
    }
    hr_pedal_use(0);
    command("FXR 1");
    command("FXR 0");
    command(pre ? "FXA P 99 eq" : "FXA Q 99 eq");
    command("FXP 0 0 -15");
    command("FXP 0 1 -15");
    command("FXP 0 2 4301");
    command("FXP 0 3 -15");
    command("FXL 0 1");
    command(pre ? "FXA P 99 eq" : "FXA Q 99 eq");
    command("FXP 1 0 -15");
    command("FXP 1 1 -14");
    command("FXP 1 2 4301");
    command("FXP 1 3 -15");
    command("FXL 1 2");
    check("independent nested branches", level(0, 1, 1) / level(1, 0, 1), pow(10, 12.0 / 20));
    if (!hr_pedal_nested(1) || !hr_pedal_nested(2))
        return 1;
    return 0;
}
