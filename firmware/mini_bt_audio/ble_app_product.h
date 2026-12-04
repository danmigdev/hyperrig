/* Product application-state integration, not a resident Bluetooth host adapter. */
#ifndef HYPERRIG_BT_AUDIO_BLE_APP_PRODUCT_H
#define HYPERRIG_BT_AUDIO_BLE_APP_PRODUCT_H
#include "ble_app.h"

/* The application uses zero as disconnected. Pinned controller alloc_link_handle
 * returns (index 0..15) OR 0x50, stored by ll_create_conn_link_post: LE handles are
 * 0x50..0x5f, never zero. The defensive rejection below is not a blocker for this
 * selected controller, and no synthetic handle translation is needed.
 */
int hr_bt_app_product_editor_authorized(uint16_t connection);
int hr_bt_app_product_midi_only(uint16_t connection);
int hr_bt_app_product_midi_write(uint16_t connection, uint16_t attribute,
                                uint8_t *bytes, uint16_t size);
int hr_bt_app_product_midi_listening(uint16_t connection);
int hr_bt_app_product_midi_kept(uint16_t connection);

/* Genuine application lock implementation is in ble_app_product_lock.c.
 * These use the existing IRQ nesting helpers and the application's byte58
 * testset/csync lock, NOT a new independent mutex. Never nest around bond_read,
 * which takes this same lock internally. Native tests supply observation locks.
 */
void hr_bt_app_product_lock(void);
void hr_bt_app_product_unlock(void);

/* Implemented by ble_app_owner.c using actual new SDK storage/MTU/command APIs.
 * open initializes live CCC/TX storage; close detaches the queue synchronously;
 * mtu sets its payload limit synchronously; visibility preserves application
 * readiness/enabled/closed/link policy. Queued HCI requests are not completion.
 * fault quarantines and records actual disable/disconnect request errors.
 * The private six-argument bridge is ble_command_bridge.c, NOT a global alias.
 * Final configure still requires the explicit radio-identity/bond-backend gates
 * declared in ble_app_owner.h. No generic TX-provider placeholders remain.
 */
int hr_bt_app_owner_open(uint16_t connection);
int hr_bt_app_owner_close(uint16_t connection);
int hr_bt_app_owner_mtu(uint16_t connection, uint16_t mtu);
int hr_bt_app_owner_visibility(void);
void hr_bt_app_owner_fault(uint16_t connection, int error);
#endif
