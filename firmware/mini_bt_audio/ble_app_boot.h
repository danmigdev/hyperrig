/* Cold preparation is separate from the profile-time readiness check. */
#ifndef HYPERRIG_BT_AUDIO_BLE_APP_BOOT_H
#define HYPERRIG_BT_AUDIO_BLE_APP_BOOT_H
#include "ble_persistence.h"

/* Call once after the real application settings/ID load, BEFORE the single
 * btstack_init/controller startup. Failure must stop Bluetooth startup; this
 * function does not start a host/controller and does not repair missing bonds.
 * It prepares actual new-SDK Classic name/address and derived LE identity,
 * policy and power inputs from the preserved application flash-ID helpers.
 * It also performs persistence preflight. Profile-time checks are readback only;
 * the Classic address setter's seed accumulation must not be repeated there.
 */
int hr_bt_app_boot_prepare(void);
int hr_bt_app_boot_error(void);

/* Public hci_ll.h ABI: one byte, four two-bit fields. */
struct hr_bt_app_ll_policy {
    uint8_t own_address_type : 2;
    uint8_t advertising_filter : 2;
    uint8_t scanning_filter : 2;
    uint8_t initiator_filter : 2;
};

/* DELIBERATELY UNRESOLVED: the actual new RF/calibration owner has not been
 * established by an address setter or a matching power word. This gate must
 * validate the selected bt_rf_init / Classic+LE RF and calibration/NV path,
 * board/register/timing ownership and compatible IRQ/DMA resources. Returning
 * zero merely because boot_prepare ran is NOT a valid implementation.
 * No old RF initializer or guessed board values may be substituted here.
 */
int hr_bt_app_require_rf_calibration(void);
#endif
