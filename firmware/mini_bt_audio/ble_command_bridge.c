#include "ble_command_bridge.h"
_Static_assert(sizeof(unsigned) == 4, "Original fixed-argument ABI scalar width");

static unsigned half(const uint8_t *p) { return p[0] | (unsigned)p[1] << 8; }

int hr_bt_app_legacy_command(unsigned command, unsigned argc, unsigned a,
                             const void *b, unsigned c, unsigned d)
{
    const uint8_t *bytes = b;
    switch (command) {
    case 1:
        return argc == 1 ? hr_bt_app_owner_adv_enable(a) : HR_BT_BLE_PARAMETER;
    case 2:
        if (argc != 3 || (uintptr_t)b > 0xffff) return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_adv_parameters(a, (unsigned)(uintptr_t)b, c);
    case 3:
    case 4:
        if (argc != 2 || a > 31) return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_adv_payload(command, bytes, a);
    case 5:
        if (argc != 1 || a > 0xffff) return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_disconnect((uint16_t)a);
    case 9:
        if (argc != 1 || !a || (a & 3)) return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_room((uint32_t *)(uintptr_t)a);
    case 10:
        if (argc != 4 || (a != 8 && a != 18) || c > 0xffff || d)
            return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_send((uint16_t)a, bytes, (uint16_t)c);
    case 11:
        /* Current ELF main-task tuple at L02035810+1174: 12,24,0,400.
         * The owner forwards its own immutable tuple, not this borrowed pointer. */
        if (argc != 2 || a > 0xffff || !bytes || half(bytes) != 12 ||
            half(bytes + 2) != 24 || half(bytes + 4) || half(bytes + 6) != 400)
            return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_connection_parameters((uint16_t)a);
    case 20:
        if (argc != 3 || a > 0xffff || (uintptr_t)b != 251 || c != 2120)
            return HR_BT_BLE_PARAMETER;
        return hr_bt_app_owner_data_length((uint16_t)a);
    default:
        return HR_BT_BLE_PARAMETER;
    }
}
