/* Static payload setup; boot/visibility gates are enforced by ble_app_owner.c. */
#include "ble_app.h"

/* le/ble_api.h: command/return enums and argc are 32-bit, remaining args varargs.
 * This is the new SDK dispatcher, NOT the specialized resident L0204c744 ABI. */
extern int ble_user_cmd_prepare(int command, int argc, ...);
_Static_assert(sizeof(int) == 4, "SDK enum and variadic integer ABI");

int hr_bt_app_prepare_advertising(void)
{
    static const uint8_t advertising[] = {
        2, 1, 6, 17, 7,
        0x00, 0xc7, 0xc4, 0x4e, 0xe3, 0x6c, 0x51, 0xa7,
        0x33, 0x4b, 0xe8, 0xed, 0x5a, 0x0e, 0xb8, 0x03
    };
    /* The SDK requires persistent storage, not a stack-local payload. */
    static uint8_t response[31];
    static uint16_t prepared_length;
    uint16_t length, i;
    const uint8_t *name = hr_bt_app_name(&length);
    int result;
    if (!name || !length || length > sizeof response - 2)
        return -95; /* BLE_CMD_PARAM_ERROR, not a truncated complete-name field. */
    if (prepared_length) {
        if (length != prepared_length) return -95;
        for (i = 0; i < length; ++i)
            if (response[2 + i] != name[i]) return -95;
    }
    result = ble_user_cmd_prepare(1, 1, 0); /* ADV_ENABLE: disable before setters */
    if (result)
        return result;
    if (!prepared_length) {
        response[0] = (uint8_t)(length + 1);
        response[1] = 9;
        for (i = 0; i < length; ++i)
            response[2 + i] = name[i];
        prepared_length = length;
    }
    result = ble_user_cmd_prepare(2, 3, 160, 0, 7); /* ADV_PARAM */
    if (result)
        return result;
    result = ble_user_cmd_prepare(3, 2, (int)sizeof advertising, (void *)advertising);
    if (result)
        return result;
    return ble_user_cmd_prepare(4, 2, (int)length + 2, (void *)response);
}
