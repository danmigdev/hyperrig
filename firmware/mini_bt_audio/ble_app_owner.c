/* Actual pinned-SDK ATT transport ownership, not resident stack forwarding. */
#include "ble_app_owner.h"

extern uint8_t L01c26890[], L01c1f180[];
extern const int config_stack_modules, CONFIG_BTCTLER_TWS_ENABLE;
extern int ble_user_cmd_prepare(int command, int argc, ...);
extern uint16_t ble_vendor_set_default_att_mtu(uint16_t mtu);
/* Exported exact signatures verified in pinned att_send.c.o IR. */
extern int att_need_ctrl_ramsize(void);
extern uint16_t att_get_default_conn_handle(void);
extern void att_send_init(uint16_t connection, uint8_t *ram, uint16_t size, uint16_t payload);
extern void att_send_set_mtu_size(uint16_t connection, uint16_t payload);
extern uint16_t att_get_ccc_config(uint16_t attribute);
extern int console_helpers_key_window(void);
extern int hyperrig_ble_midi_only(void);

_Static_assert(sizeof(int) == 4, "SDK enum/varargs ABI");
_Static_assert(HR_BT_ATT_RAM_BYTES == HR_BT_ATT_CONTROL_BYTES + HR_BT_ATT_PAYLOAD_BYTES + HR_BT_ATT_QUEUE_BYTES,
               "Pinned SDK ATT storage geometry");
_Static_assert(HR_BT_ATT_RAM_BYTES >= 195 + HR_BT_ATT_PAYLOAD_BYTES, "SDK minimum plus send scratch");
static _Alignas(4) uint8_t att_ram[HR_BT_ATT_RAM_BYTES];
static struct hr_bt_app_owner_status owner;
static const uint8_t advertising[21] = {
    2, 1, 6, 17, 7, 0x00, 0xc7, 0xc4, 0x4e, 0xe3, 0x6c, 0x51, 0xa7,
    0x33, 0x4b, 0xe8, 0xed, 0x5a, 0x0e, 0xb8, 0x03
};
static uint8_t response[31], response_size;

static uint8_t app_byte(unsigned offset) { return ((volatile uint8_t *)L01c26890)[offset]; }
static uint16_t app_link(void) { return *(volatile uint16_t *)(L01c26890 + 82); }
static int le_handle(uint16_t connection)
{
    /* Pinned controller alloc_link_handle returns index(0..15) OR 0x50. */
    return connection >= 0x50 && connection <= 0x5f;
}
static int sdk_enabled(void) { return (config_stack_modules & 4) && !CONFIG_BTCTLER_TWS_ENABLE; }
static int ready(void) { return sdk_enabled() && owner.configured && !owner.quarantined; }
static int finish(int result) { owner.last_error = result; return result; }
static int session(void)
{
    return ready() && owner.connection && app_link() == owner.connection &&
        att_get_default_conn_handle() == owner.connection;
}
static int same(const uint8_t *a, const uint8_t *b, unsigned size)
{
    unsigned i;
    for (i = 0; i < size; ++i)
        if (a[i] != b[i]) return 0;
    return 1;
}

void hr_bt_app_owner_status(struct hr_bt_app_owner_status *status)
{
    hr_bt_app_product_lock();
    *status = owner;
    hr_bt_app_product_unlock();
}

int hr_bt_app_owner_configure(void)
{
    const uint8_t *name;
    uint16_t length, i;
    int result;
    hr_bt_app_product_lock();
    if (owner.connection || app_link() || att_get_default_conn_handle()) {
        result = finish(HR_BT_BLE_BUSY);
        hr_bt_app_product_unlock();
        return result;
    }
    owner.configured = 0;
    hr_bt_app_product_unlock();
    result = hr_bt_app_require_radio_identity();
    if (!result) result = hr_bt_app_require_bond_backend();
    if (!result && (!sdk_enabled() || att_need_ctrl_ramsize() != HR_BT_ATT_CONTROL_BYTES))
        result = HR_BT_BLE_FAILED;
    if (!result && ble_vendor_set_default_att_mtu(HR_BT_ATT_LOCAL_MTU) != HR_BT_ATT_LOCAL_MTU)
        result = HR_BT_BLE_FAILED;
    if (!result) {
        name = hr_bt_app_name(&length);
        if (!name || !length || length > 29) result = HR_BT_BLE_PARAMETER;
        else {
            if (response_size && (response_size != length + 2 || !same(response + 2, name, length)))
                result = HR_BT_BLE_PARAMETER;
            if (!result && !response_size) {
                response[0] = (uint8_t)(length + 1); response[1] = 9;
                for (i = 0; i < length; ++i) response[i + 2] = name[i];
                response_size = (uint8_t)(length + 2);
            }
            if (!result) {
                hr_bt_app_state_init();
                result = hr_bt_app_prepare_advertising();
            }
        }
    }
    hr_bt_app_product_lock();
    if (!result) {
        owner.configured = 1; owner.quarantined = 0; owner.payload = 20;
        owner.disconnect_error = owner.advertising_error = 0;
    }
    finish(result);
    hr_bt_app_product_unlock();
    if (!result) result = hr_bt_app_owner_visibility();
    return result;
}

void hr_bt_app_ble_configure(void)
{
    /* Existing six-import ABI is void. Status exposes failures; open/visibility
     * remain closed until genuine prerequisites and SDK setup have succeeded. */
    (void)hr_bt_app_owner_configure();
}

int hr_bt_app_owner_open(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    if (!ready()) result = HR_BT_BLE_NOT_RUNNING;
    else if (!le_handle(connection)) result = HR_BT_BLE_PARAMETER;
    else if (owner.connection || app_link() || att_get_default_conn_handle()) result = HR_BT_BLE_BUSY;
    else {
        /* Command7 executes att_send_init synchronously in the inspected SDK. */
        result = ble_user_cmd_prepare(7, 4, (int)connection, (void *)att_ram,
                                      (int)sizeof att_ram, HR_BT_ATT_PAYLOAD_BYTES);
        if (!result && att_get_default_conn_handle() != connection) {
            att_send_init(0, 0, 0, 0);
            result = HR_BT_BLE_FAILED;
        }
        if (!result) { owner.connection = connection; owner.payload = 20; }
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_close(uint16_t connection)
{
    int result = 0;
    hr_bt_app_product_lock();
    if (!connection || owner.connection != connection || att_get_default_conn_handle() != connection)
        result = HR_BT_BLE_PARAMETER;
    else {
        /* Exact null-init branch just detaches att_s_hdl. It does not enqueue a
         * cleanup that could fail on a full command queue. RAM remains allocated
         * for the life of the program, as in the public peripheral example. */
        att_send_init(0, 0, 0, 0);
        if (att_get_default_conn_handle()) result = HR_BT_BLE_FAILED;
        else { owner.connection = 0; owner.payload = 20; owner.quarantined = 0; }
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_mtu(uint16_t connection, uint16_t mtu)
{
    int result = 0;
    hr_bt_app_product_lock();
    if (!session() || connection != owner.connection) result = HR_BT_BLE_PARAMETER;
    else if (mtu < 23 || mtu > HR_BT_ATT_LOCAL_MTU) result = HR_BT_BLE_PARAMETER;
    else {
        /* Synchronous exported SDK setter; queueing command8 would let immediate
         * MIDI sends see the old limit and fragment one MIDI packet incorrectly. */
        att_send_set_mtu_size(connection, (uint16_t)(mtu - 3));
        owner.payload = (uint16_t)(mtu - 3);
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_visibility(void)
{
    int result, enable;
    hr_bt_app_product_lock();
    if (!ready()) result = HR_BT_BLE_NOT_RUNNING;
    else if (app_link() != owner.connection) result = HR_BT_BLE_PARAMETER;
    else {
        enable = !owner.connection && app_byte(60) && ((volatile uint8_t *)L01c1f180)[17] &&
            !(app_byte(1536) & 1) && !app_byte(61);
        result = ble_user_cmd_prepare(1, 1, enable);
        owner.advertising_error = result;
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_disconnect(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    if (!session() || connection != owner.connection) result = HR_BT_BLE_PARAMETER;
    else {
        result = ble_user_cmd_prepare(31, 2, (int)connection, 0x13);
        owner.disconnect_error = result;
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

void hr_bt_app_owner_drop(unsigned connection)
{
    if (connection <= 0xffff) {
        (void)hr_bt_app_owner_disconnect((uint16_t)connection);
        return;
    }
    hr_bt_app_product_lock();
    finish(HR_BT_BLE_PARAMETER);
    hr_bt_app_product_unlock();
}

int hr_bt_app_owner_connection_parameters(uint16_t connection)
{
    static const uint16_t parameters[4] = {12, 24, 0, 400};
    int result;
    hr_bt_app_product_lock();
    result = session() && connection == owner.connection ?
        ble_user_cmd_prepare(11, 2, (int)connection, (void *)parameters) : HR_BT_BLE_PARAMETER;
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_data_length(uint16_t connection)
{
    int result;
    hr_bt_app_product_lock();
    result = session() && connection == owner.connection ?
        ble_user_cmd_prepare(20, 3, (int)connection, 251, 2120) : HR_BT_BLE_PARAMETER;
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

void hr_bt_app_owner_fault(uint16_t connection, int error)
{
    hr_bt_app_product_lock();
    owner.quarantined = 1;
    owner.last_error = error ? error : HR_BT_BLE_FAILED;
    /* Real errors remain observable even if the command queue is full. */
    owner.advertising_error = sdk_enabled() ? ble_user_cmd_prepare(1, 1, 0) : HR_BT_BLE_NOT_RUNNING;
    owner.disconnect_error = sdk_enabled() && le_handle(connection) ?
        ble_user_cmd_prepare(31, 2, (int)connection, 0x13) : HR_BT_BLE_PARAMETER;
    hr_bt_app_product_unlock();
}

int hr_bt_app_owner_room(uint32_t *bytes)
{
    int result;
    if (!bytes || ((uintptr_t)bytes & 3)) return HR_BT_BLE_PARAMETER;
    *bytes = 0;
    hr_bt_app_product_lock();
    if (!session()) result = HR_BT_BLE_NOT_RUNNING;
    else {
        /* Explicit-connection variant, not the SDK's default-link command9. */
        result = ble_user_cmd_prepare(28, 2, (int)owner.connection, (void *)bytes);
        if (result) *bytes = 0;
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_send(uint16_t attribute, const uint8_t *bytes, uint16_t size)
{
    int result;
    hr_bt_app_product_lock();
    if (!session()) result = HR_BT_BLE_NOT_RUNNING;
    else if ((attribute != 8 && attribute != 18) || !bytes || !size || size > owner.payload)
        result = HR_BT_BLE_PARAMETER;
    else if (att_get_ccc_config((uint16_t)(attribute + 1)) != 1)
        result = HR_BT_BLE_CCC;
    else if (attribute == 18 && (!app_byte(59) ||
             (!console_helpers_key_window() && !hyperrig_ble_midi_only())))
        result = HR_BT_BLE_CCC;
    else {
        /* Command26 is synchronous: user_data_att_send copies header and bytes
         * into its cbuf before return. It is safe for the real MIDI stack buffer.
         * Type0 retains the SDK's own connection-tagged CCC verification too. */
        result = ble_user_cmd_prepare(26, 5, (int)owner.connection, (int)attribute,
                                      (void *)bytes, (int)size, 0);
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_adv_enable(unsigned enable)
{
    int result;
    if (enable > 1) return HR_BT_BLE_PARAMETER;
    if (enable) return hr_bt_app_owner_visibility();
    hr_bt_app_product_lock();
    result = ready() ? ble_user_cmd_prepare(1, 1, 0) : HR_BT_BLE_NOT_RUNNING;
    owner.advertising_error = result;
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_adv_parameters(unsigned interval, unsigned type, unsigned channels)
{
    int result;
    hr_bt_app_product_lock();
    if (!ready() || owner.connection || app_link()) result = HR_BT_BLE_NOT_RUNNING;
    else if (interval != 160 || type || channels != 7) result = HR_BT_BLE_PARAMETER;
    else {
        result = ble_user_cmd_prepare(1, 1, 0);
        if (!result) result = ble_user_cmd_prepare(2, 3, 160, 0, 7);
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}

int hr_bt_app_owner_adv_payload(unsigned command, const uint8_t *bytes, unsigned size)
{
    const uint8_t *canonical;
    unsigned expected;
    int result;
    if (command != 3 && command != 4) return HR_BT_BLE_PARAMETER;
    hr_bt_app_product_lock();
    if (!ready() || owner.connection || app_link()) result = HR_BT_BLE_NOT_RUNNING;
    else {
        canonical = command == 3 ? advertising : response;
        expected = command == 3 ? sizeof advertising : response_size;
        if (!bytes || size != expected || !same(bytes, canonical, size)) result = HR_BT_BLE_PARAMETER;
        else result = ble_user_cmd_prepare((int)command, 2, (int)size, (void *)canonical);
    }
    finish(result);
    hr_bt_app_product_unlock();
    return result;
}
