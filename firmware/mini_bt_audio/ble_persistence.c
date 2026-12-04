/* Required Notice: Copyright (c) 2026 Manuel Aguirre (https://polyformproject.org/licenses/noncommercial/1.0.0)
 * See third_party/ultrarig/LICENSE.md and NOTICE.md. Bodies of JieLi AC79 SDK origin are under the Apache
 * License 2.0 (third_party/ac79-sdk/LICENSE); docs/PROVENANCE.md gives the origin of each function.
 *
 * Bridge the NEW SDK's exact syscfg ABI to the actual existing application
 * record image. The application's write helper stages the record, stamps its
 * write generation/time, and the original main task later flushes the image.
 * A returned byte count is staged acceptance, not a synchronous flash commit.
 */
#include "ble_persistence.h"
extern uint8_t L01c26890[];
/* Only the old persistent metadata compatibility cache, NOT host/SM state. */
extern uint8_t L01c202e8[14];
extern int bond_records_and_prints_bond_read(unsigned, void *, unsigned);
extern int bond_records_and_prints_bond_write(unsigned, const void *, unsigned);
extern const int config_le_sm_support_enable;
extern uint16_t ble_list_get_count(void);
extern void ble_list_config_reset(uint8_t capacity, uint8_t cover);
extern uint8_t ble_list_clear_all(void);
extern void hyperrig_ble_midi_forget(void);

static struct {
    uint8_t prepared, active, sdk_seen, identity_read, metadata_read, key_reads;
    int error;
    uint8_t metadata[14];
} store;

static uint8_t app_byte(unsigned offset) { return ((volatile uint8_t *)L01c26890)[offset]; }
static uint16_t app_half(unsigned offset) { return *(volatile uint16_t *)(L01c26890 + offset); }
static uint32_t app_word(unsigned offset) { return *(volatile uint32_t *)(L01c26890 + offset); }
static int equal(const uint8_t *a, const uint8_t *b, unsigned length)
{
    unsigned i;
    for (i = 0; i < length; ++i) if (a[i] != b[i]) return 0;
    return 1;
}
static int erased(const uint8_t *bytes, unsigned length)
{
    unsigned i;
    for (i = 0; i < length; ++i) if (bytes[i] != 255) return 0;
    return 1;
}
static unsigned record_size(uint16_t record)
{
    if (record == 109) return 34;
    if (record == 113) return 14;
    if (record >= 114 && record <= 118) return 52;
    return 0;
}
static int record_read(uint16_t record, void *bytes, unsigned length)
{
    /* Do not trigger the helper's lazy slots_clear path before settings_load. */
    if (!app_byte(1228)) return HR_BT_BLE_NOT_RUNNING;
    return bond_records_and_prints_bond_read(record, bytes, length);
}
static int fail(int error)
{
    struct hr_bt_app_owner_status owner;
    int active;
    hr_bt_app_product_lock();
    active = !store.error && store.active;
    if (!store.error) store.error = error;
    hr_bt_app_product_unlock();
    if (active) {
        hr_bt_app_owner_status(&owner);
        hr_bt_app_owner_fault(owner.connection, error);
    }
    return error;
}
int hr_bt_persistence_error(void)
{
    int error;
    hr_bt_app_product_lock(); error = store.error; hr_bt_app_product_unlock();
    return error;
}
static int metadata_valid(const uint8_t metadata[14])
{
    unsigned i, ranks = 0, count = 0;
    /* Existing cache has FIVE key slots, not the SDK demo's default ten. */
    if (metadata[0] != 7 || (metadata[1] & 63) != 0x15 || metadata[2] > 5)
        return 0;
    for (i = 0; i < 10; ++i) {
        unsigned rank = metadata[4 + i];
        if (rank == 255) continue;
        if (i >= 5 || rank >= 5 || (ranks & (1u << rank))) return 0;
        ranks |= 1u << rank; ++count;
    }
    return count == metadata[2] && ranks == ((1u << count) - 1);
}
static void mirror_metadata(const uint8_t metadata[14])
{
    unsigned i;
    /* Caller holds byte58. Old application count readers inspect byte2 only;
     * publish it after the other persistent metadata fields. */
    for (i = 0; i < 14; ++i)
        if (i != 2) ((volatile uint8_t *)L01c202e8)[i] = metadata[i];
    ((volatile uint8_t *)L01c202e8)[2] = metadata[2];
}
static int validate_store(uint8_t metadata[14])
{
    uint8_t identity[34], key[52];
    uint16_t mask, after_mask;
    uint32_t generation;
    unsigned i;
    int result;
    hr_bt_app_product_lock();
    if (!app_byte(1228) || app_half(82)) {
        hr_bt_app_product_unlock(); return HR_BT_BLE_NOT_RUNNING;
    }
    mask = app_half(6592); generation = app_word(1236);
    hr_bt_app_product_unlock();
    if ((mask & 3) != 3) return HR_BT_BLE_FAILED;
    result = record_read(109, identity, sizeof identity);
    if (result != 34) return result < 0 ? result : HR_BT_BLE_FAILED;
    if (identity[0] != 0xa1 || identity[1] != 0x55) return HR_BT_BLE_FAILED;
    result = record_read(113, metadata, 14);
    if (result != 14) return result < 0 ? result : HR_BT_BLE_FAILED;
    if (!metadata_valid(metadata)) return HR_BT_BLE_FAILED;
    for (i = 0; i < 5; ++i) {
        if (!(mask & (4u << i))) {
            if (metadata[4 + i] != 255) return HR_BT_BLE_FAILED;
            continue;
        }
        result = record_read((uint16_t)(114 + i), key, sizeof key);
        if (result != 52) return result < 0 ? result : HR_BT_BLE_FAILED;
        if ((key[38] & 15) == 10) {
            if (metadata[4 + i] == 255) return HR_BT_BLE_FAILED;
        } else if (metadata[4 + i] != 255 || !erased(key, sizeof key)) return HR_BT_BLE_FAILED;
    }
    hr_bt_app_product_lock();
    after_mask = app_half(6592);
    result = generation == app_word(1236) && mask == after_mask && !app_half(82) ? 0 : HR_BT_BLE_BUSY;
    hr_bt_app_product_unlock();
    return result;
}
int hr_bt_persistence_prepare(void)
{
    uint8_t metadata[14];
    unsigned i;
    int result;
    hr_bt_app_product_lock();
    if (store.prepared || store.sdk_seen || store.active) {
        hr_bt_app_product_unlock(); return HR_BT_BLE_BUSY;
    }
    store.error = 0;
    hr_bt_app_product_unlock();
    result = validate_store(metadata);
    if (result) return fail(result);
    hr_bt_app_product_lock();
    for (i = 0; i < 14; ++i) store.metadata[i] = metadata[i];
    mirror_metadata(metadata);
    store.prepared = 1;
    hr_bt_app_product_unlock();
    return 0;
}
static int begin_access(void)
{
    uint8_t current[14];
    int error;
    hr_bt_app_product_lock();
    store.sdk_seen = 1;
    error = store.error ? store.error : store.prepared ? 0 : HR_BT_BLE_NOT_RUNNING;
    hr_bt_app_product_unlock();
    if (error) return fail(error);
    error = record_read(113, current, sizeof current);
    if (error != 14) return fail(error < 0 ? error : HR_BT_BLE_FAILED);
    hr_bt_app_product_lock();
    error = equal(current, store.metadata, 14) ? 0 : HR_BT_BLE_FAILED;
    hr_bt_app_product_unlock();
    /* Detect un-rebound legacy clears/metadata writers rather than keeping a
     * stale new-SDK cache alive. The private forget path below avoids this. */
    return error ? fail(error) : 0;
}
int syscfg_read(uint16_t record, void *bytes, uint16_t length)
{
    int result, absent = 0;
    unsigned index;
    if (!bytes || !record_size(record) || length != record_size(record)) return fail(HR_BT_BLE_PARAMETER);
    result = begin_access();
    if (result) return result;
    if (record >= 114) {
        index = record - 114;
        hr_bt_app_product_lock();
        absent = !(app_half(6592) & (4u << index)) && store.metadata[4 + index] == 255;
        hr_bt_app_product_unlock();
    }
    result = record_read(record, bytes, length);
    if (result != length && !(absent && result == -1))
        return fail(result < 0 ? result : HR_BT_BLE_FAILED);
    hr_bt_app_product_lock();
    if (record == 109) store.identity_read = 1;
    else if (record == 113) store.metadata_read = 1;
    else store.key_reads |= (uint8_t)(1u << (record - 114));
    hr_bt_app_product_unlock();
    /* Missing UNUSED key slots are genuine absence, not missing metadata/bonds.
     * Return the actual helper result so get_list_exist_item sees no item. */
    return result;
}
int syscfg_write(uint16_t record, void *bytes, uint16_t length)
{
    const uint8_t *input = bytes;
    uint8_t previous[52], verify[52];
    unsigned i;
    int result, active, observed;
    if (!bytes || !record_size(record) || length != record_size(record)) return fail(HR_BT_BLE_PARAMETER);
    result = begin_access();
    if (result) return result;
    if ((record == 109 && (input[0] != 0xa1 || input[1] != 0x55)) ||
        (record == 113 && !metadata_valid(input)) ||
        (record >= 114 && (input[38] & 15) != 10 && !erased(input, length)))
        return fail(HR_BT_BLE_PARAMETER);
    hr_bt_app_product_lock(); active = store.active; hr_bt_app_product_unlock();
    if (!active) {
        observed = record_read(record, previous, length);
        if (observed != length) return fail(observed < 0 ? observed : HR_BT_BLE_FAILED);
        /* Block SM initialization's destructive repair/default-key path. */
        if (!equal(previous, input, length)) return fail(HR_BT_BLE_FAILED);
    }
    result = bond_records_and_prints_bond_write(record, bytes, length);
    if (result != length) return fail(result < 0 ? result : HR_BT_BLE_FAILED);
    observed = record_read(record, verify, length);
    if (observed != length) return fail(observed < 0 ? observed : HR_BT_BLE_FAILED);
    if (!equal(verify, input, length)) return fail(HR_BT_BLE_FAILED);
    if (record == 113) {
        hr_bt_app_product_lock();
        for (i = 0; i < 14; ++i) store.metadata[i] = input[i];
        mirror_metadata(input);
        hr_bt_app_product_unlock();
    }
    return result;
}
int hr_bt_app_require_bond_backend(void)
{
    uint8_t metadata[14];
    int result;
    hr_bt_app_product_lock();
    result = store.error ? store.error : store.prepared && store.identity_read && store.metadata_read &&
             store.key_reads == 31 && config_le_sm_support_enable ? 0 : HR_BT_BLE_NOT_RUNNING;
    hr_bt_app_product_unlock();
    if (result) return result;
    result = validate_store(metadata);
    if (result) return fail(result);
    /* This is the NEW persistent-list cache, not le_device_db_count. Preflight
     * has proved capacity5/cover1 and matching keys, so reset cannot erase a
     * capacity-mismatched store. Its identical metadata write is still real I/O. */
    if (ble_list_get_count() != metadata[2]) return fail(HR_BT_BLE_FAILED);
    ble_list_config_reset(5, 1);
    result = hr_bt_persistence_error();
    if (result) return result;
    if (ble_list_get_count() != metadata[2]) return fail(HR_BT_BLE_FAILED);
    hr_bt_app_product_lock(); store.active = 1; hr_bt_app_product_unlock();
    return 0;
}
int hr_bt_persistence_check(void)
{
    uint8_t expected[14], actual[14];
    unsigned i;
    int result;
    hr_bt_app_product_lock();
    result = store.error ? store.error : store.active && config_le_sm_support_enable ? 0 : HR_BT_BLE_NOT_RUNNING;
    for (i = 0; i < 14; ++i) expected[i] = store.metadata[i];
    hr_bt_app_product_unlock();
    if (result) return result;
    result = record_read(113, actual, 14);
    if (result != 14) return fail(result < 0 ? result : HR_BT_BLE_FAILED);
    if (!equal(actual, expected, 14) || ble_list_get_count() != expected[2]) return fail(HR_BT_BLE_FAILED);
    return 0;
}

int hr_bt_persistence_forget_ble(void)
{
    struct hr_bt_app_owner_status owner;
    uint8_t metadata[14];
    int result;
    hr_bt_app_owner_status(&owner);
    hr_bt_app_product_lock();
    result = store.active && !store.error && !owner.connection && !app_half(82) && app_byte(61) ?
        0 : HR_BT_BLE_BUSY;
    hr_bt_app_product_unlock();
    if (result) return result;
    if (!ble_list_clear_all()) return fail(HR_BT_BLE_FAILED);
    result = hr_bt_persistence_error();
    if (result) return result;
    if (record_read(113, metadata, 14) != 14 || !metadata_valid(metadata) || metadata[2] || ble_list_get_count())
        return fail(HR_BT_BLE_FAILED);
    hyperrig_ble_midi_forget();
    return 0;
}
