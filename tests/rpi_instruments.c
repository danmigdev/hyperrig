/* Test the actual service mixer and two translated pedal instances without opening a device. */
#define main service_main
#include "../platform/rpi/tools/hr_service.c"
#undef main
#include <assert.h>

/* The console and the audio task share one thread. Sample the peak between known audio blocks. */
static void check_peak(int k, int raw, int trimmed)
{
    int pair[2];
    char expected[80], actual[80];
    struct visitor v = { .at = k, .state = SIDE };
    assert(!socketpair(AF_UNIX, SOCK_DGRAM, 0, pair));
    v.fd = pair[0];
    strcpy(v.line, "HRPI inputpeak");
    service_line(&v, v.line);
    int size = snprintf(expected, sizeof expected, "HRPI inputpeak %d %d\n", raw, trimmed);
    assert(recv(pair[1], actual, sizeof actual, MSG_DONTWAIT) == size);
    assert(!memcmp(expected, actual, size));
    close(pair[0]);
    close(pair[1]);
}

static void check_input(void)
{
    int32_t a[FRAMES] = { -1, 0, 1, 101 }, b[FRAMES] = { 8388607, -8388608 }, x[FRAMES], y[FRAMES];
    input_block(0, a, b, x, y);
    assert(!memcmp(a, x, sizeof a) && !memcmp(b, y, sizeof b));
    input_block(0, a, NULL, x, NULL);
    check_peak(1, 0, 0);
    check_peak(0, 8388608, 8388608);
    check_peak(0, 0, 0);

    /* A saved boost is active immediately on the first frame and never wraps through the other polarity. */
    set_input_trim(1, 12);
    input_block(1, b, NULL, x, NULL);
    assert(x[0] == 8388607 && x[1] == -8388608);
    check_peak(1, 8388608, 8388608);
    for (int i = 0; i < FRAMES; ++i)
        a[i] = b[i] = 1000000;
    set_input_trim(0, -6);
    input_block(0, a, b, x, y);
    assert(x[0] < a[0] && x[0] > 990000 && abs(x[FRAMES - 1] - 501187) < 10);
    int first = x[0];
    for (int i = 1; i < FRAMES; ++i)
        assert(x[i] < x[i - 1] && x[i] == y[i]);
    input_block(0, a, b, x, y);
    assert(x[0] == x[FRAMES - 1]);
    check_peak(0, 1000000, first);
    input_block(0, a, NULL, x, NULL);
    check_peak(0, 1000000, x[0]);
    set_input_trim(0, 0);
    set_input_trim(1, 0);
}

static void check_mix(const char *test, int l, int r, double want_l, double want_r)
{
    int32_t a[FRAMES], b[FRAMES], x[FRAMES], y[FRAMES];
    static double reference;
    double left = 0, right = 0;
    for (int i = 0; i < FRAMES; ++i) {
        int32_t v = (int32_t)(180000 * sin(i * 6.283185307179586 * 2 / FRAMES));
        a[i] = v * l;
        b[i] = v * r;
    }
    for (int n = 0; n < 300; ++n) {
        one_block(a, b, x, y);
        if (n >= 280)
            for (int i = 0; i < FRAMES; ++i) {
                left += (double)x[i] * x[i];
                right += (double)y[i] * y[i];
            }
    }
    if (!reference)
        reference = sqrt(left);
    left = sqrt(left) / reference;
    right = sqrt(right) / reference;
    printf("%s L %.4f R %.4f\n", test, left, right);
    if (reference < 1000 || !isfinite(left + right) || fabs(left - want_l) > .005 || fabs(right - want_r) > .005)
        exit(1);
}

int main(int argc, char **argv)
{
    if (argc != 2)
        return 2;
    check_input();
    lanes_on = 2;
    for (int k = 0; k < lanes_on; ++k) {
        lanes[k].pedal[0] = k;
        lanes[k].started = lanes[k].made = lanes[k].copies = 1;
        hr_pedal_use(k);
        if (hr_pedal_start(argv[1], 2) || hr_pedal_line("AMPX 0", NULL, NULL) ||
            hr_pedal_line("LIM 0", NULL, NULL) || hr_pedal_line("GAIN 0 0", NULL, NULL))
            return 2;
    }
    split = 1;
    set_level(1, 0, 1);
    int32_t x[FRAMES], y[FRAMES];
    for (int i = 0; i < FRAMES; ++i)
        x[i] = y[i] = 123456;
    output_level(1, x, y);
    for (int i = 0; i < FRAMES; ++i)
        if (x[i] || y[i])
            return 1;
    set_level(1, 0, 0);
    check_mix("guitar", 1, 0, 1, 0);
    check_mix("voice", 0, 1, 0, 1);
    set_input_trim(0, -6);
    set_input_trim(1, 6);
    check_mix("input trims", 1, 1, .5012, 1.9953);
    input_mode = INPUT_RIGHT;
    check_mix("input trims follow instruments", 1, 0, 0, 1.9953);
    input_mode = INPUT_STEREO;
    solo = 1;
    check_mix("stereo left", 1, 0, .2506, .2506);
    check_mix("stereo right", 0, 1, .2506, .2506);
    check_mix("stereo both", 1, 1, .5012, .5012);
    solo = 0;
    set_input_trim(0, 0);
    set_input_trim(1, 0);
    input_mode = INPUT_RIGHT;
    check_mix("swapped", 1, 0, 0, 1);
    input_mode = INPUT_LEFT;
    solo = 1;
    check_mix("guitar only", 1, 1, 1, 0);
    solo = 2;
    check_mix("voice only", 1, 1, 0, 1);
    split = 0;
    check_mix("voice only stereo", 1, 1, 1, 1);
    solo = 0;
    check_mix("stereo mix", 1, 1, 2, 2);
    set_level(1, -6, 0);
    set_level(0, 0, 1);
    check_mix("guitar muted", 1, 1, .5012, .5012);
    set_level(0, 0, 0);
    split = 1;
    check_mix("unmute", 1, 1, 1, .5012);
    set_level(1, -6, 1);
    check_mix("voice muted", 1, 1, 1, 0);
    return 0;
}
