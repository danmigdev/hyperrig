/* Required Notice: Copyright (c) 2026 Manuel Aguirre (https://polyformproject.org/licenses/noncommercial/1.0.0)
 * See third_party/ultrarig/LICENSE.md and NOTICE.md. Bodies of JieLi AC79 SDK origin are under the Apache
 * License 2.0 (third_party/ac79-sdk/LICENSE); docs/PROVENANCE.md gives the origin of each function.
 *
 * Application-state compatibility only. Offset evidence is from the exact
 * licensed callbacks, not the SDK host's globals. MIDI private state remains
 * owned by the existing product implementation and its main-loop consumers.
 */
#include "ble_app_product.h"
#include "ble_persistence.h"

extern uint8_t L01c26890[];
extern void console_helpers_ble_name(void);
extern uint32_t console_helpers_now_ms(void);
extern uint32_t console_helpers_key_left(uint32_t now);
extern int console_helpers_key_window(void);
extern int bond_records_and_prints_bond_read(unsigned record, void *bytes, unsigned size);
extern void storage_coordination_notify(unsigned type, int event, unsigned value);
extern void boundary_hooks_activity_note(void);
extern int boundary_hooks_att_write(unsigned, unsigned, unsigned, unsigned, const uint8_t *, unsigned);
extern int hyperrig_att_write(unsigned, unsigned, unsigned, unsigned, const uint8_t *, unsigned);
extern int hyperrig_ble_midi_listening(void);
extern int hyperrig_ble_midi_kept(void);
extern int hyperrig_ble_midi_only(void);
extern void hyperrig_air_turn(uint32_t now);
extern unsigned hyperrig_ble_midi_pairing(const uint8_t *, unsigned);

enum {
    NAME_LENGTH = 56, ENCRYPTED = 59, EDITOR_CCC = 62, SERVICE_CCC = 63,
    READY = 64, LINK = 82, MTU = 84, BONDS_LOADED = 1228, BOND_WRITES = 1236,
    KEY_PRESENT = 1252, KEY_CHANGES = 1256, CHANGES = 1260, BOND_CHANGES = 1272,
    RX_DROP = 1276, RX_HEAD = 1280, RX_TAIL = 1284, CONNECTS = 1288,
    PAIR_TIMER = 1292, RX_BYTES = 1296, RX_LOST = 1300,
    PAIR_DENIED = 1308, BOND_ADDS = 1312, RECONNECTS = 1316,
    KEY_MISSES = 1320, PAIR_FAILURES = 1324, WINDOW = 1532, CLOSED = 1536,
    NAME = 2072
};
static uint8_t byte(unsigned at) { return ((volatile uint8_t *)L01c26890)[at]; }
static uint16_t half(unsigned at) { return *(volatile uint16_t *)(L01c26890 + at); }
static uint32_t word(unsigned at) { return *(volatile uint32_t *)(L01c26890 + at); }
static void put_byte(unsigned at, uint8_t v) { ((volatile uint8_t *)L01c26890)[at] = v; }
static void put_half(unsigned at, uint16_t v) { *(volatile uint16_t *)(L01c26890 + at) = v; }
static void put_word(unsigned at, uint32_t v) { *(volatile uint32_t *)(L01c26890 + at) = v; }
static void increment(unsigned at) { put_word(at, word(at) + 1); }
static int owns(uint16_t connection) { return connection && half(LINK) == connection; }

const uint8_t *hr_bt_app_name(uint16_t *length)
{
    hr_bt_app_product_lock();
    /* Name -> address -> ID hash, plus formatter: application-only dependencies. */
    console_helpers_ble_name();
    *length = byte(NAME_LENGTH);
    hr_bt_app_product_unlock();
    return L01c26890 + NAME;
}

int hr_bt_app_key_authorized(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    result = owns(connection) && byte(KEY_PRESENT) && word(KEY_CHANGES) == word(CHANGES);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_product_editor_authorized(uint16_t connection)
{
    int result;
    if (hr_bt_persistence_error()) return 0;
    hr_bt_app_product_lock();
    /* The real key-window helper includes MIDI-only suppression; do not replace
     * its complete policy with an encrypted-bit test. */
    result = owns(connection) && console_helpers_key_window();
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_product_midi_only(uint16_t connection)
{
    int result;
    if (hr_bt_persistence_error()) return 0;
    hr_bt_app_product_lock();
    result = owns(connection) && hyperrig_ble_midi_only();
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_pair_policy(uint16_t connection, const uint8_t address[7],
                          struct hr_bt_app_pair_policy *policy)
{
    uint8_t record[14], packet[11];
    uint32_t generation, changes;
    unsigned i, effective;
    int read_size;
    if (hr_bt_persistence_check()) return -1;
    hr_bt_app_product_lock();
    if (!owns(connection) || !byte(BONDS_LOADED)) {
        hr_bt_app_product_unlock();
        return -1;
    }
    generation = word(BOND_WRITES);
    changes = word(CHANGES);
    hr_bt_app_product_unlock();
    /* This application helper reads the preserved persistent-record image and
     * takes the SAME lock itself. Never nest it within product_lock. */
    read_size = bond_records_and_prints_bond_read(113, record, sizeof record);
    hr_bt_app_product_lock();
    if (read_size != 14 || record[0] != 7 || record[2] > 10 ||
        !owns(connection) || generation != word(BOND_WRITES) || changes != word(CHANGES)) {
        hr_bt_app_product_unlock();
        return -1;
    }
    packet[0] = 0xd0; packet[1] = 9;
    packet[2] = (uint8_t)connection; packet[3] = (uint8_t)(connection >> 8);
    for (i = 0; i < 7; ++i)
        packet[4 + i] = address[i];
    policy->persistent_bonds = record[2];
    policy->closed = byte(CLOSED) != 0;
    policy->window_open = console_helpers_key_left(console_helpers_now_ms()) != 0;
    /* This is the real existing allowlist/seen/only state, not a second list. */
    effective = hyperrig_ble_midi_pairing(packet, record[2]);
    policy->known_midi_peer = record[2] && !effective && !policy->closed && !policy->window_open;
    hr_bt_app_product_unlock();
    return 0;
}

int hr_bt_app_editor_receive(uint16_t connection, const uint8_t *bytes,
                             uint16_t length, int editor_authorized)
{
    int result;
    (void)editor_authorized;
    if (hr_bt_persistence_error()) return 14;
    hr_bt_app_product_lock();
    if (!owns(connection)) {
        hr_bt_app_product_unlock();
        return 8;
    }
    /* Exact handle6 path only: RX ring/drop/byte counters; no host calls.
     * Execution/authorization remains in the real downstream line dispatcher,
     * whose key-window state is shared above. Do not gate key/public ingress. */
    result = boundary_hooks_att_write(connection, 6, 0, 0, bytes, length);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_product_midi_write(uint16_t connection, uint16_t attribute,
                                uint8_t *bytes, uint16_t size)
{
    int result;
    if (attribute != 18 && attribute != 19)
        return 3;
    if (hr_bt_persistence_error()) return 14;
    hr_bt_app_product_lock();
    if (!owns(connection)) {
        hr_bt_app_product_unlock();
        return 8;
    }
    /* MIDI ingress takes the existing global USB-MIDI queue lock. Do not hold
     * the application byte lock across that separate lock domain. Callback
     * ownership is serialized; the original function rechecks authorization. */
    if (attribute == 18) {
        hr_bt_app_product_unlock();
        return hyperrig_att_write(connection, 18, 0, 0, bytes, size);
    }
    /* Exact branch19 never falls through to the resident ATT callback. It keeps
     * private ble/seen/only state coherent with listening/kept/turn. */
    result = hyperrig_att_write(connection, 19, 0, 0, bytes, size);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_product_midi_listening(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    result = owns(connection) ? hyperrig_ble_midi_listening() : 0;
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_product_midi_kept(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    result = owns(connection) && hyperrig_ble_midi_kept();
    hr_bt_app_product_unlock();
    return result;
}

static int owner_result(uint16_t connection, int result)
{
    if (result)
        hr_bt_app_owner_fault(connection, result);
    return result;
}

int hr_bt_app_product_event(enum hr_bt_app_event event, const struct hr_bt_app_link *state,
                           uint16_t value, const uint8_t *packet, uint16_t length)
{
    uint16_t connection = state->connection;
    uint8_t off[2] = {0, 0}, record[14];
    int result = 0, count;
    (void)packet; (void)length;
    if (event == HR_BT_APP_CONNECTED) {
        hr_bt_app_product_lock();
        result = !connection || half(LINK) != 0;
        hr_bt_app_product_unlock();
        if (result)
            return owner_result(connection, -1);
        result = hr_bt_app_owner_open(connection);
        if (result)
            return owner_result(connection, result);
    } else if (event == HR_BT_APP_DISCONNECTED) {
        result = hr_bt_app_owner_close(connection);
    } else if (event == HR_BT_APP_MTU) {
        result = hr_bt_app_owner_mtu(connection, state->mtu);
        if (result)
            return owner_result(connection, result);
    }
    /* Bond reads take the application lock themselves. Unknown counts are
     * explicitly represented as 0xffff in the diagnostic, never as no bonds. */
    count = -1;
    if (event == HR_BT_APP_PAIR_PROCESS && byte(BONDS_LOADED) &&
        bond_records_and_prints_bond_read(113, record, sizeof record) == sizeof record &&
        record[0] == 7 && record[2] <= 10)
        count = record[2];
    hr_bt_app_product_lock();
    if (event != HR_BT_APP_CONNECTED && !owns(connection)) {
        hr_bt_app_product_unlock();
        return owner_result(connection, -1);
    }
    boundary_hooks_activity_note();
    switch (event) {
    case HR_BT_APP_CONNECTED:
        put_half(LINK, connection); put_half(MTU, 23);
        put_byte(ENCRYPTED, 0); put_byte(EDITOR_CCC, 0); put_byte(SERVICE_CCC, 0);
        put_byte(RX_DROP, 0); put_word(RX_TAIL, word(RX_HEAD));
        increment(CONNECTS); increment(CHANGES); put_word(PAIR_TIMER, 0); put_byte(READY, 1);
        /* Clear product subscription before a reused numerical handle is visible
         * to the main-loop MIDI consumers. No new-host call in handle19 path. */
        hyperrig_att_write(connection, 19, 0, 0, off, 2);
        break;
    case HR_BT_APP_DISCONNECTED:
        hyperrig_att_write(connection, 19, 0, 0, off, 2);
        put_half(LINK, 0); put_byte(ENCRYPTED, 0);
        put_byte(EDITOR_CCC, 0); put_byte(SERVICE_CCC, 0); put_byte(RX_DROP, 0);
        put_half(MTU, 0); put_word(RX_TAIL, word(RX_HEAD));
        put_word(PAIR_TIMER, 0); increment(CHANGES);
        /* Both guarded no-link paths reset private consumer state without a
         * host command. Do not rely on a scan observing zero between reused
         * connection handles: it might miss the entire disconnected interval. */
        hyperrig_ble_midi_listening();
        hyperrig_air_turn(console_helpers_now_ms());
        break;
    case HR_BT_APP_ENCRYPTION:
        put_byte(ENCRYPTED, state->encrypted);
        if (value == 8) put_word(PAIR_TIMER, 0);
        break;
    case HR_BT_APP_MTU:
        put_half(MTU, state->mtu);
        break;
    case HR_BT_APP_CCC:
        if (value == 9) { put_byte(EDITOR_CCC, state->editor_ccc); increment(CHANGES); }
        else if (value == 15) put_byte(SERVICE_CCC, state->service_ccc);
        /* MIDI CCC/learning already went through the genuine handle19 branch. */
        break;
    case HR_BT_APP_PAIR_ACCEPTED:
    case HR_BT_APP_PAIR_REJECTED:
        if (event == HR_BT_APP_PAIR_REJECTED) increment(PAIR_DENIED);
        break;
    case HR_BT_APP_PAIR_PROCESS:
        if (value == 1) { increment(RECONNECTS); put_word(PAIR_TIMER, console_helpers_now_ms() | 1); }
        else if (value == 2) { increment(KEY_MISSES); put_word(PAIR_TIMER, 0); }
        else if (value == 3 || value == 4 || value == 5 || value == 17) increment(PAIR_FAILURES);
        else if (value == 16) { increment(BOND_ADDS); put_byte(WINDOW, 0); increment(BOND_CHANGES); }
        break;
    case HR_BT_APP_POLICY_ERROR:
        increment(PAIR_DENIED);
        break;
    }
    hr_bt_app_product_unlock();
    if (event == HR_BT_APP_PAIR_ACCEPTED || event == HR_BT_APP_PAIR_REJECTED)
        storage_coordination_notify(32, -6, ((unsigned)value << 8) | (event == HR_BT_APP_PAIR_ACCEPTED));
    else if (event == HR_BT_APP_PAIR_PROCESS)
        storage_coordination_notify(32, -5, ((unsigned)(count < 0 ? 0xffff : count) << 8) | value);
    else if (event == HR_BT_APP_POLICY_ERROR)
        storage_coordination_notify(32, -6, 0xffff00);
    if (event == HR_BT_APP_DISCONNECTED && !result)
        result = hr_bt_app_owner_visibility();
    return owner_result(connection, result);
}
