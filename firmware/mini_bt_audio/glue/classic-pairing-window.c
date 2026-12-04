#include <stdint.h>
#include "resident_timer.h"

extern volatile uint8_t L01c26890[], L01c1f180[];
extern uint32_t console_helpers_now_ms(void);
extern uint32_t console_helpers_key_left(uint32_t now);
extern void hr_bt_classic_set_visibility(uint8_t enable);

/* This callback and the SDK state are owned by the btstack task. */
static void check_window(void *unused)
{
    (void)unused;
    uint8_t enable = L01c26890[60] && L01c1f180[17] &&
        !(L01c26890[1536] & 1) && !L01c26890[61] &&
        console_helpers_key_left(console_helpers_now_ms()) != 0;
    hr_bt_classic_set_visibility(enable);
}

void hr_bt_classic_window_init(void)
{
    /* A timer allocation failure leaves Classic visibility disabled. */
    hr_bt_classic_set_visibility(0);
    (void)hr_bt_resident_sys_timer_add(0, check_window, 100);
}
