/* Product bindings required by the new host. No default/no-op bindings exist. */
#ifndef HYPERRIG_BT_AUDIO_BLE_PROFILE_H
#define HYPERRIG_BT_AUDIO_BLE_PROFILE_H
#include <stdint.h>

typedef void (*hr_bt_packet_handler)(uint8_t, uint16_t, uint8_t *, uint16_t);
typedef uint16_t (*hr_bt_att_reader)(uint16_t, uint16_t, uint16_t, uint8_t *, uint16_t);
typedef int (*hr_bt_att_writer)(uint16_t, uint16_t, uint16_t, uint16_t, uint8_t *, uint16_t);

/* Must preserve editor handles 1..15 and MIDI handles 16..19. Handlers must use
 * the NEW host for security, CCC/MTU and notification operations, not old state. */
extern const uint8_t hr_bt_app_att_table[];
uint16_t hr_bt_app_att_read(uint16_t connection, uint16_t attribute, uint16_t offset,
                           uint8_t *buffer, uint16_t size);
int hr_bt_app_att_write(uint16_t connection, uint16_t attribute, uint16_t transaction,
                       uint16_t offset, uint8_t *buffer, uint16_t size);
/* Validate event lengths and LE ownership before changing application link state.
 * The old disconnect handler clears that state without inspecting the handle;
 * it cannot be blindly reused where Classic events may also be delivered. */
void hr_bt_app_packet_handler(uint8_t type, uint16_t channel, uint8_t *packet, uint16_t size);
/* Pairing policy needs the preserved persistent bond count, not the SDK's
 * in-memory device-entry count. Never interpret a missing provider as no bonds. */
void hr_bt_app_sm_handler(uint8_t type, uint16_t channel, uint8_t *packet, uint16_t size);

/* Required owner policy: verified MTU/advertising/name configuration and the
 * existing pairing/authorization policy. Must not start a second host/controller. */
void hr_bt_app_ble_configure(void);

/* Called once by the SDK host after its pools/ATT globals are initialized. */
void ble_profile_init(void);
#endif
