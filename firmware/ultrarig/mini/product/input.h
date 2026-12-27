/* The converter stage shared by the pedal and the Pi service. One Q16 gain
 * per frame, even when both jacks feed the same instrument. */
#ifndef HYPERRIG_INPUT_H
#define HYPERRIG_INPUT_H
#include <stdint.h>

enum { HR_INPUT_MIN = -30, HR_INPUT_MAX = 12, HR_INPUT_UNITY = 65536, HR_INPUT_FRAMES = 128 };

/* round(65536 * 10^(dB/20)), indexed in whole dB. Only used on the control thread. */
static inline int32_t hr_input_gain(int db)
{
    static const int32_t gains[] = {
        2072, 2325, 2609, 2927, 3285, 3685, 4135, 4640, 5206, 5841,
        6554, 7353, 8250, 9257, 10387, 11654, 13076, 14672, 16462, 18471,
        20724, 23253, 26090, 29274, 32846, 36854, 41350, 46396, 52057, 58409,
        65536, 73533, 82505, 92572, 103868, 116541, 130762, 146717, 164619,
        184706, 207243, 232531, 260904
    };
    return db >= HR_INPUT_MIN && db <= HR_INPUT_MAX ? gains[db - HR_INPUT_MIN] : HR_INPUT_UNITY;
}

static inline __attribute__((always_inline)) int32_t hr_input_ramp(int32_t from, int32_t to, int frame)
{
    return from + (to - from) * (frame + 1) / HR_INPUT_FRAMES;
}

/* The 24-bit converter range also defines full scale for the editor's meters. */
static inline __attribute__((always_inline)) int32_t hr_input_sample(int32_t raw, int32_t gain)
{
    int32_t v = (int32_t)(((int64_t)raw * gain + 32768) >> 16);
    return v > 8388607 ? 8388607 : v < -8388608 ? -8388608 : v;
}
#endif
