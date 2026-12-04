/* Single new-host LE transport owner. No resident-host ABI aliases. */
#ifndef HYPERRIG_BT_AUDIO_BLE_APP_OWNER_H
#define HYPERRIG_BT_AUDIO_BLE_APP_OWNER_H
#include "ble_app_product.h"

enum {
    HR_BT_ATT_CONTROL_BYTES = 188,
    HR_BT_ATT_PAYLOAD_BYTES = 244,
    HR_BT_ATT_QUEUE_BYTES = 1024,
    HR_BT_ATT_RAM_BYTES = 1456,
    HR_BT_ATT_LOCAL_MTU = 247,
    HR_BT_BLE_BUSY = -100, HR_BT_BLE_OVERFLOW = -99, HR_BT_BLE_FAILED = -98,
    HR_BT_BLE_BUFFER_FULL = -97, HR_BT_BLE_BUFFER_ERROR = -96,
    HR_BT_BLE_PARAMETER = -95, HR_BT_BLE_NOT_RUNNING = -94, HR_BT_BLE_CCC = -93
};

struct hr_bt_app_owner_status {
    uint16_t connection, payload;
    uint8_t configured, quarantined;
    int last_error, disconnect_error, advertising_error;
};
void hr_bt_app_owner_status(struct hr_bt_app_owner_status *status);
int hr_bt_app_owner_configure(void);
int hr_bt_app_owner_room(uint32_t *bytes);
int hr_bt_app_owner_send(uint16_t attribute, const uint8_t *bytes, uint16_t size);
int hr_bt_app_owner_disconnect(uint16_t connection);
/* Private replacement for reviewed console_helpers_ble_drop callsites. */
void hr_bt_app_owner_drop(unsigned connection);
int hr_bt_app_owner_connection_parameters(uint16_t connection);
int hr_bt_app_owner_data_length(uint16_t connection);
int hr_bt_app_owner_adv_enable(unsigned enable);
int hr_bt_app_owner_adv_parameters(unsigned interval, unsigned type, unsigned channels);
int hr_bt_app_owner_adv_payload(unsigned command, const uint8_t *bytes, unsigned size);

/* Implemented in ble_app_boot.c and ble_persistence.c, not success stubs.
 * hr_bt_app_boot_prepare MUST run before btstack_init/sm_init. Profile-time
 * identity checks do not redo cold setters. The explicit RF/calibration gate
 * remains unresolved in ble_app_boot.h; a matching address is not RF proof.
 * The LE storage gate validates actual syscfg-provider observations and the NEW
 * persistent-list cache against the existing application records. Classic's
 * bt_vm_interface needs a different, genuine persistent backing (see its exact
 * contract in ble_persistence.h); it is not aliased to the BLE cache or NULL.
 */
int hr_bt_app_require_radio_identity(void);
int hr_bt_app_require_bond_backend(void);

/* Native execution tests cannot establish actual cross-task/IRQ scheduling.
 * All operations serialize metadata and synchronous SDK send/MTU operations
 * through the existing application lock. The SDK's own IRQ adapters must remain
 * correct and nesting-compatible. Advertising/disconnect success means command
 * QUEUED, not controller completion. Its payload pointers stay valid forever.
 */
#endif
