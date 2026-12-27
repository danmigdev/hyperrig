"""Check the advertising payload and error handling without enabling advertising."""
import unittest

from bt_native import BT, check_native

HARNESS = r'''
#include <assert.h>
#include <stdarg.h>
#include <string.h>
#include "firmware/mini_bt_audio/ble_app.h"
static unsigned step, fail_step;
static uint16_t name_length = 13;
static int missing_name;
const uint8_t *hr_bt_app_name(uint16_t *length)
{
    static const uint8_t name[] = "HyperRig 1234xxxxxxxxxxxxxxxxxxxxx";
    *length = name_length; return missing_name ? 0 : name;
}
int ble_user_cmd_prepare(int command, int argc, ...)
{
    va_list ap;
    int n;
    const uint8_t *p;
    va_start(ap, argc);
    ++step;
    assert(command == (int)step);
    switch (command) {
    case 1:
        assert(argc == 1 && va_arg(ap, int) == 0); break;
    case 2:
        assert(argc == 3 && va_arg(ap, int) == 160);
        assert(va_arg(ap, int) == 0 && va_arg(ap, int) == 7); break;
    case 3:
        n = va_arg(ap, int); p = va_arg(ap, void *);
        assert(argc == 2 && n == 21);
        { static const uint8_t expected[] = {2,1,6,17,7,0,0xc7,0xc4,0x4e,0xe3,0x6c,0x51,0xa7,
                                            0x33,0x4b,0xe8,0xed,0x5a,0x0e,0xb8,3};
          assert(memcmp(expected, p, sizeof expected) == 0); }
        break;
    case 4:
        n = va_arg(ap, int); p = va_arg(ap, void *);
        assert(argc == 2 && n == 15 && p[0] == 14 && p[1] == 9);
        assert(memcmp(p + 2, "HyperRig 1234", 13) == 0); break;
    default: assert(0);
    }
    va_end(ap);
    return step == fail_step ? -100 : 0;
}
int main(void)
{
    assert(hr_bt_app_prepare_advertising() == 0 && step == 4);
    for (fail_step = 1; fail_step <= 4; ++fail_step) {
        step = 0;
        assert(hr_bt_app_prepare_advertising() == -100 && step == fail_step);
    }
    step = 0; name_length = 0;
    assert(hr_bt_app_prepare_advertising() == -95 && step == 0);
    name_length = 30;
    assert(hr_bt_app_prepare_advertising() == -95 && step == 0);
    name_length = 13; missing_name = 1;
    assert(hr_bt_app_prepare_advertising() == -95 && step == 0);
    return 0;
}
'''


class BleAppConfig(unittest.TestCase):
    def test_static_payload_and_error_propagation_without_enabling_advertising(self):
        check_native(self, HARNESS, [BT / 'ble_app_config.c'])


if __name__ == '__main__':
    unittest.main()
