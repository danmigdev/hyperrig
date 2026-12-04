/* New-host bindings. Source behavior audited against the existing application
 * callbacks; no resident Bluetooth host function or host global is reused.
 * Product providers share existing application/MIDI state. Boot/persistence
 * readiness is checked against real new-SDK and existing-store state; unproved
 * RF/calibration and Classic storage still block full integration.
 * Native tests are not installed integration or hardware evidence.
 */
#include "ble_app_product.h"
#include "ble_persistence.h"

/* Pinned SDK le/att.h; these are NEW host symbols, not L0204d45a aliases. */
extern void att_ccc_config_init(void);
extern void att_set_ccc_config(uint16_t handle, uint16_t config);
extern uint16_t att_get_ccc_config(uint16_t handle);
/* le/sm.h and the pinned sm.c.o IR (sm_bonding_decline is exported there). */
extern void sm_just_works_confirm(uint16_t connection);
extern void sm_bonding_decline(uint16_t connection);

enum {
    ATT_WRITE_NOT_PERMITTED = 3, ATT_REQUEST_NOT_SUPPORTED = 6,
    ATT_INVALID_OFFSET = 7, ATT_INSUFFICIENT_AUTHORIZATION = 8,
    ATT_INVALID_LENGTH = 13, ATT_UNLIKELY_ERROR = 14, ATT_VALUE_NOT_ALLOWED = 19
};
static struct hr_bt_app_link link;

static uint16_t read16(const uint8_t *p)
{
    return (uint16_t)(p[0] | (uint16_t)p[1] << 8);
}

static int owns(uint16_t connection)
{
    return link.active && link.connection == connection;
}

static void clear_link(uint16_t connection)
{
    struct hr_bt_app_link empty = {connection, 23, 0, 0, 0, 0, 0};
    link = empty;
    att_ccc_config_init();
}

void hr_bt_app_state_init(void)
{
    clear_link(0);
}

int hr_bt_app_editor_authorized(uint16_t connection)
{
    return owns(connection) && hr_bt_app_product_editor_authorized(connection) == 1;
}

static int midi_authorized(uint16_t connection)
{
    return owns(connection) && link.encrypted &&
        (hr_bt_app_editor_authorized(connection) || hr_bt_app_product_midi_only(connection) == 1);
}

int hr_bt_app_midi_listening(uint16_t connection)
{
    /* The existing main-loop consumer and this entry point consume ONE fresh
     * bit. A second local subscription state would not keep air.c coherent. */
    return owns(connection) ? hr_bt_app_product_midi_listening(connection) : 0;
}

int hr_bt_app_midi_kept(uint16_t connection)
{
    return owns(connection) && hr_bt_app_product_midi_kept(connection);
}

static uint16_t read_value(const uint8_t *value, uint16_t length, uint16_t offset,
                           uint8_t *buffer, uint16_t capacity)
{
    uint16_t n, i;
    /* SDK length probes request the full length, regardless of buffer capacity. */
    if (!buffer)
        return length;
    if (offset >= length)
        return 0;
    n = (uint16_t)(length - offset);
    if (n > capacity)
        n = capacity;
    for (i = 0; i < n; ++i)
        buffer[i] = value[offset + i];
    return n;
}

uint16_t hr_bt_app_att_read(uint16_t connection, uint16_t attribute, uint16_t offset,
                            uint8_t *buffer, uint16_t size)
{
    uint8_t bytes[2];
    uint16_t length, config;
    const uint8_t *name;
    if (!owns(connection))
        return 0;
    switch (attribute) {
    case 3:
        name = hr_bt_app_name(&length);
        return read_value(name, length, offset, buffer, size);
    case 11:
        bytes[0] = 1;
        return read_value(bytes, 1, offset, buffer, size);
    case 9:
    case 15:
    case 19:
        config = att_get_ccc_config(attribute);
        bytes[0] = (uint8_t)config;
        bytes[1] = (uint8_t)(config >> 8);
        return read_value(bytes, 2, offset, buffer, size);
    default:
        /* MIDI value reads are empty; static attributes belong to the server. */
        return 0;
    }
}

int hr_bt_app_att_write(uint16_t connection, uint16_t attribute, uint16_t transaction,
                        uint16_t offset, uint8_t *buffer, uint16_t size)
{
    uint16_t config, allowed, previous;
    int result;
    if (!owns(connection))
        return ATT_INSUFFICIENT_AUTHORIZATION;
    if (hr_bt_persistence_check())
        return ATT_UNLIKELY_ERROR;
    /* No prepared-write queue is implemented: never partially execute one. */
    if (transaction)
        return ATT_REQUEST_NOT_SUPPORTED;
    if (offset)
        return ATT_INVALID_OFFSET;
    if (size && !buffer)
        return ATT_INVALID_LENGTH;
    if (attribute == 6)
        return hr_bt_app_editor_receive(connection, buffer, size,
                                        hr_bt_app_editor_authorized(connection));
    if (attribute == 18) {
        if (!midi_authorized(connection))
            return ATT_INSUFFICIENT_AUTHORIZATION;
        return hr_bt_app_product_midi_write(connection, attribute, buffer, size);
    }
    if (attribute != 9 && attribute != 15 && attribute != 19)
        return ATT_WRITE_NOT_PERMITTED;
    if (size != 2)
        return ATT_INVALID_LENGTH;
    if (attribute == 19 && !midi_authorized(connection))
        return ATT_INSUFFICIENT_AUTHORIZATION;
    /* The existing only-state is tied to the application change counter. An
     * editor-CCC change would invalidate it. Deny that operation to restricted
     * controllers rather than silently promoting them to editor authority. */
    if (attribute == 9 && hr_bt_app_product_midi_only(connection) == 1)
        return ATT_INSUFFICIENT_AUTHORIZATION;
    config = read16(buffer);
    allowed = attribute == 15 ? 2 : 1;
    if (config & (uint16_t)~allowed)
        return ATT_VALUE_NOT_ALLOWED;
    previous = att_get_ccc_config(attribute);
    att_set_ccc_config(attribute, config);
    if (att_get_ccc_config(attribute) != config)
        return ATT_UNLIKELY_ERROR;
    if (attribute == 19) {
        result = hr_bt_app_product_midi_write(connection, attribute, buffer, size);
        if (result) {
            att_set_ccc_config(attribute, previous);
            return result;
        }
    }
    if (attribute == 9)
        link.editor_ccc = (uint8_t)config;
    else if (attribute == 15)
        link.service_ccc = (uint8_t)config;
    else {
        link.midi_ccc = (uint8_t)config;
    }
    result = hr_bt_app_product_event(HR_BT_APP_CCC, &link, attribute, 0, 0);
    return result ? ATT_UNLIKELY_ERROR : 0;
}

static int event_valid(uint8_t type, const uint8_t *packet, uint16_t size)
{
    return type == 4 && packet && size >= 2 && size == (uint16_t)(packet[1] + 2);
}

void hr_bt_app_packet_handler(uint8_t type, uint16_t channel, uint8_t *packet, uint16_t size)
{
    uint16_t connection, mtu, previous;
    (void)channel;
    if (!event_valid(type, packet, size))
        return;
    switch (packet[0]) {
    case 0x3e: /* LE connection complete / enhanced connection complete. */
        if (size < 3 || (packet[2] != 1 && packet[2] != 10))
            return;
        if (size < (packet[2] == 1 ? 21 : 33) || packet[3] || packet[6] != 1)
            return;
        connection = read16(packet + 4);
        /* Exactly one peripheral link; never steal a Classic/central owner. */
        if (connection > 0x0eff || link.active)
            return;
        clear_link(connection);
        link.active = 1;
        if (hr_bt_app_product_event(HR_BT_APP_CONNECTED, &link, 0, packet, size))
            clear_link(connection);
        return;
    case 5: /* Shared Classic/LE disconnection complete. */
        if (size < 6 || packet[2] || !owns(read16(packet + 3)))
            return;
        connection = link.connection;
        clear_link(connection);
        hr_bt_app_product_event(HR_BT_APP_DISCONNECTED, &link, packet[5], packet, size);
        return;
    case 8: /* Encryption change. A failure must revoke, not retain authorization. */
        if (size < 6 || !owns(read16(packet + 3)))
            return;
        link.encrypted = (uint8_t)(!packet[2] && packet[5] != 0);
        hr_bt_app_product_event(HR_BT_APP_ENCRYPTION, &link, 8, packet, size);
        return;
    case 0x30: /* Encryption key refresh complete. */
        if (size < 5 || !owns(read16(packet + 3)))
            return;
        link.encrypted = (uint8_t)(packet[2] == 0);
        hr_bt_app_product_event(HR_BT_APP_ENCRYPTION, &link, 0x30, packet, size);
        return;
    case 0xb5: /* ATT MTU exchange complete, SDK handle at 2, MTU at 4. */
        if (size < 6 || !owns(read16(packet + 2)))
            return;
        mtu = read16(packet + 4);
        if (mtu < 23 || mtu > 517)
            return;
        previous = link.mtu;
        link.mtu = mtu;
        if (hr_bt_app_product_event(HR_BT_APP_MTU, &link, mtu, packet, size))
            link.mtu = previous;
        return;
    default:
        return;
    }
}

void hr_bt_app_sm_handler(uint8_t type, uint16_t channel, uint8_t *packet, uint16_t size)
{
    struct hr_bt_app_pair_policy policy = {255, 255, 255, 255};
    uint16_t connection, effective;
    int accepted, restricted;
    (void)channel;
    /* Pinned sm_notify_client_base/process emit 16 bytes, handle 2, peer 4..10. */
    if (!event_valid(type, packet, size) || size < 16 ||
        (packet[0] != 0xd0 && packet[0] != 0xdf))
        return;
    connection = read16(packet + 2);
    if (!owns(connection))
        return;
    if (packet[0] == 0xdf) {
        hr_bt_app_product_event(HR_BT_APP_PAIR_PROCESS, &link, packet[11], packet, size);
        return;
    }
    if (hr_bt_app_pair_policy(connection, packet + 4, &policy) != 0 ||
        policy.persistent_bonds > 10 || policy.closed > 1 ||
        policy.window_open > 1 || policy.known_midi_peer > 1) {
        hr_bt_app_product_event(HR_BT_APP_POLICY_ERROR, &link, 0xffff, packet, size);
        sm_bonding_decline(connection);
        return;
    }
    restricted = policy.persistent_bonds && !policy.closed &&
        !policy.window_open && policy.known_midi_peer;
    effective = restricted ? 0 : policy.persistent_bonds;
    accepted = !policy.closed && (!effective || policy.window_open);
    if (hr_bt_app_product_event(accepted ? HR_BT_APP_PAIR_ACCEPTED : HR_BT_APP_PAIR_REJECTED,
                                &link, effective, packet, size))
        accepted = 0;
    if (accepted)
        sm_just_works_confirm(connection);
    else
        sm_bonding_decline(connection);
}
