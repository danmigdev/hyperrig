/* Strong new-host initialization using the pinned SDK's public API sequence.
 * Application bindings remain required imports until their ownership is proven.
 * This is not a complete BLE preservation implementation or an installed hook. */
#include "ble_profile.h"

_Static_assert(sizeof(int) == 4 && sizeof(uint16_t) == 2, "SDK scalar ABI");

/* Signatures follow le/att.h, le/sm.h, le/ble_api.h, le/le_user.h and
 * le/le_common_define.h. The public IO-capability enum uses a 32-bit argument. */
extern void le_device_db_init(void);
extern void sm_init(void);
extern void sm_set_io_capabilities(int capability);
extern void sm_set_authentication_requirements(uint8_t requirements);
extern void sm_set_encryption_key_size_range(uint8_t minimum, uint8_t maximum);
extern void sm_set_request_security(int enabled);
extern void sm_event_callback_set(hr_bt_packet_handler handler);
extern void att_server_init(const uint8_t *table, hr_bt_att_reader read, hr_bt_att_writer write);
extern void att_server_register_packet_handler(hr_bt_packet_handler handler);
extern void hci_event_callback_set(hr_bt_packet_handler handler);
extern void le_l2cap_register_packet_handler(hr_bt_packet_handler handler);

void ble_profile_init(void)
{
    le_device_db_init();
    sm_init();
    sm_set_io_capabilities(3);
    sm_set_authentication_requirements(1);
    sm_set_encryption_key_size_range(7, 16);
    sm_set_request_security(0);
    sm_event_callback_set(hr_bt_app_sm_handler);
    att_server_init(hr_bt_app_att_table, hr_bt_app_att_read, hr_bt_app_att_write);
    att_server_register_packet_handler(hr_bt_app_packet_handler);
    hci_event_callback_set(hr_bt_app_packet_handler);
    le_l2cap_register_packet_handler(hr_bt_app_packet_handler);
    hr_bt_app_ble_configure();
}
