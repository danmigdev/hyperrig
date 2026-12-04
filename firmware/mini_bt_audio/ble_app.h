/* New-host application boundary. Required providers have no weak/default bodies. */
#ifndef HYPERRIG_BT_AUDIO_BLE_APP_H
#define HYPERRIG_BT_AUDIO_BLE_APP_H
#include "ble_profile.h"

struct hr_bt_app_link {
    uint16_t connection, mtu;
    uint8_t active, encrypted, editor_ccc, service_ccc, midi_ccc;
    /* Fresh/remembered-controller state belongs only to existing ble_midi.c. */
};

struct hr_bt_app_pair_policy {
    uint8_t persistent_bonds; /* Preserved record 113 count, valid range 0..10. */
    uint8_t closed, window_open, known_midi_peer;
};

enum hr_bt_app_event {
    HR_BT_APP_CONNECTED,
    HR_BT_APP_DISCONNECTED,
    HR_BT_APP_ENCRYPTION,
    HR_BT_APP_MTU,
    HR_BT_APP_CCC,
    HR_BT_APP_PAIR_ACCEPTED,
    HR_BT_APP_PAIR_REJECTED,
    HR_BT_APP_PAIR_PROCESS,
    HR_BT_APP_POLICY_ERROR
};

/* Implemented in ble_app_product.c using the existing APPLICATION state/helpers.
 * name preserves cached product naming; key_authorized checks the key marker
 * and generation, NOT encryption. Full editor policy uses the existing
 * console_helpers_key_window through the product authorization adapter.
 * pair_policy reads actual persistent record113 through the application helper,
 * checks marker/count/write generation, and invokes the real MIDI pairing
 * helper so its private allowlist/seen/only state remains authoritative.
 * Failed/uninitialized/changed records return an error, never a zero-bond default.
 * editor_receive invokes only the audited handle6 RX-ring branch; changing
 * commands remain gated in the real downstream dispatcher, including key-window
 * and MIDI-only policy. It never routes a CCC or another handle to that callback.
 * product_event mirrors lifecycle, RX cursors, counters, encryption, CCC, MTU,
 * pairing timers and notifications. It returns zero on success, otherwise an
 * owner fault has been raised. NEW-host TX/visibility operations are implemented
 * in ble_app_owner.c, not forwarded to the old host dispatcher.
 * Packet storage is borrowed for the synchronous call only; CCC passes NULL.
 */
const uint8_t *hr_bt_app_name(uint16_t *length);
int hr_bt_app_key_authorized(uint16_t connection);
int hr_bt_app_pair_policy(uint16_t connection, const uint8_t address[7],
                          struct hr_bt_app_pair_policy *policy);
int hr_bt_app_editor_receive(uint16_t connection, const uint8_t *bytes,
                             uint16_t length, int editor_authorized);
int hr_bt_app_product_event(enum hr_bt_app_event event,
                            const struct hr_bt_app_link *state, uint16_t value,
                            const uint8_t *packet, uint16_t length);

/* This existing product operation is separable: BLE packet decoding only calls
 * hyperrig_midi_events; it does not touch the old host. Its real product object
 * must be linked/section-collected, not a native-test stub. */
int hyperrig_ble_midi_received(const uint8_t *packet, unsigned length);

/* All callbacks MUST be serialized by the new host owner. MIDI listening/kept
 * delegate to the SAME private state used by existing scan-task and air.c calls.
 * Full cross-task scheduling and outbound command rebinding remain unqualified.
 * The selected pinned controller allocates 0x50..0x5f, not handle zero; defensive
 * rejection of zero therefore does not require a product handle-translation layer.
 */
int hr_bt_app_editor_authorized(uint16_t connection);
int hr_bt_app_midi_listening(uint16_t connection); /* 0 none, 1 active, 2 fresh */
int hr_bt_app_midi_kept(uint16_t connection);

/* Initialization only, called by the gated hr_bt_app_ble_configure implementation.
 * Resets new-host CCC/local state, not persistent bonds. The owner uses measured
 * SDK geometry 188 control + 244 scratch + 1024 queue = 1456 bytes, rather than
 * copying the old 1459-byte layout. Default connection MTU23, local MTU247.
 * Cold identity and LE persistent-store preparation live in ble_app_boot.c and
 * ble_persistence.c. RF/calibration and Classic VM backing remain unproved;
 * neither is replaced by a success default. Never start another host here.
 */
void hr_bt_app_state_init(void);

/* Proven static configuration portion only. Owner calls after new-host startup,
 * with no connection and a valid stable name. Disables advertising, sets legacy
 * advertising parameters/data/name using the new SDK, but NEVER enables it.
 * Returns SDK errors verbatim, or -95 (SDK parameter error) for invalid names.
 * Final configuration must check this result and separately implement the
 * readiness/enabled/pairing-lock visibility policy; success here is NOT closure.
 */
int hr_bt_app_prepare_advertising(void);
#endif
