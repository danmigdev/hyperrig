/* Independently proven cold identity/configuration steps; no radio startup. */
#include "ble_app_boot.h"
extern uint8_t L01c26890[], L01c3743c[];
extern int storage_control_control(unsigned command, void *buffer);
extern void lib_make_ble_address(uint8_t *ble, uint8_t *application_address);
extern int le_controller_set_mac(void *address);
extern int le_controller_get_mac(void *address);
extern void set_ll_hci_param_config(int type, int value);
extern struct hr_bt_app_ll_policy *ll_hci_param_config_get(void);
extern void bt_max_pwr_set(uint8_t power, uint8_t page, uint8_t inquiry, uint8_t ble);
extern void lmp_hci_write_local_address(const uint8_t *address);
extern void lmp_hci_read_local_address(uint8_t *address);
extern void lmp_hci_write_local_name(const char *name);
/* Read-only pinned SDK ABI: seven byte fields precede its 32-byte local name.
 * Writes use the genuine SDK setter, never this byte view. */
extern uint8_t gbredr_local_dev[];

_Static_assert(sizeof(struct hr_bt_app_ll_policy) == 1, "Pinned public LE policy ABI");
static struct {
    uint8_t phase, name_size, identity[16], address[6], ble_address[6], name[24];
    int error;
} boot;
enum { COLD, PREPARING, PREPARED, PROFILE, FAILED };

static int same(const uint8_t *a, const uint8_t *b, unsigned size)
{
    unsigned i;
    for (i = 0; i < size; ++i) if (a[i] != b[i]) return 0;
    return 1;
}
static int stopped(void)
{
    return !*(volatile uint16_t *)(L01c26890 + 82) && !((volatile uint8_t *)L01c26890)[60];
}
static int fail(int error)
{
    hr_bt_app_product_lock(); boot.error = error; boot.phase = FAILED; hr_bt_app_product_unlock();
    return error;
}
int hr_bt_app_boot_error(void)
{
    int error;
    hr_bt_app_product_lock(); error = boot.error; hr_bt_app_product_unlock();
    return error;
}
int hr_bt_app_boot_prepare(void)
{
    const uint8_t *name;
    struct hr_bt_app_ll_policy *policy;
    uint8_t actual[6];
    uint16_t length;
    unsigned i;
    int result;
    hr_bt_app_product_lock();
    if (boot.phase != COLD || !stopped()) {
        hr_bt_app_product_unlock(); return HR_BT_BLE_BUSY;
    }
    boot.phase = PREPARING;
    hr_bt_app_product_unlock();
    /* The application ID is the existing flash identity cache. Command402 is
     * its genuine getter. Requiring initialized geometry/JEDEC state ensures
     * this path copies the cache, rather than starting flash identification. */
    if (!((volatile uint8_t *)L01c3743c)[16] ||
        !*(volatile uint32_t *)(L01c3743c + 24) || !*(volatile uint32_t *)(L01c3743c + 28))
        return fail(HR_BT_BLE_NOT_RUNNING);
    result = storage_control_control(402, boot.identity);
    if (result) return fail(result);
    for (i = 0; i < 16; ++i)
        if (((volatile uint8_t *)L01c3743c)[i] != boot.identity[i]) return fail(HR_BT_BLE_FAILED);
    result = hr_bt_persistence_prepare();
    if (result) return fail(result);
    /* This calls the actual application name/address/ID helpers. Do not copy
     * the untransformed application hash address into the BLE public field. */
    name = hr_bt_app_name(&length);
    if (!name || !length || length > 23) return fail(HR_BT_BLE_PARAMETER);
    hr_bt_app_product_lock();
    if (!((volatile uint8_t *)L01c26890)[1204] || !stopped()) {
        hr_bt_app_product_unlock(); return fail(HR_BT_BLE_NOT_RUNNING);
    }
    for (i = 0; i < 6; ++i) boot.address[i] = ((volatile uint8_t *)L01c26890)[1584 + i];
    for (i = 0; i < length; ++i) boot.name[i] = name[i];
    boot.name[length] = 0; boot.name_size = (uint8_t)length;
    hr_bt_app_product_unlock();
    /* Genuine new SDK two-pointer ABI. Existing L0204d4fc is a one-pointer
     * specialization using application+1584; it is NOT a public-ABI alias.
     * Both use the same verified CRC16 derivation, retaining bytes3..5. */
    /* The Classic address setter also accumulates an address-derived seed;
     * call it exactly once in cold preparation, never in the readiness check. */
    lmp_hci_write_local_address(boot.address);
    lmp_hci_write_local_name((const char *)boot.name);
    lmp_hci_read_local_address(actual);
    if (!same(actual, boot.address, 6) || !same(gbredr_local_dev + 7, boot.name, length + 1))
        return fail(HR_BT_BLE_FAILED);
    lib_make_ble_address(boot.ble_address, boot.address);
    result = le_controller_set_mac(boot.ble_address);
    if (result) return fail(result);
    result = le_controller_get_mac(actual);
    if (result || !same(actual, boot.ble_address, 6)) return fail(result ? result : HR_BT_BLE_FAILED);
    /* This getter returns static SDK policy storage, so this is a cold data
     * setter, not a queued host command or a controller-start operation. */
    policy = ll_hci_param_config_get();
    if (!policy) return fail(HR_BT_BLE_FAILED);
    set_ll_hci_param_config(0, 0);
    if (policy->own_address_type) return fail(HR_BT_BLE_FAILED);
    /* Existing L02041ab0 stores 0x6666. New SDK packs these four arguments into
     * that exact word. Preserve that input only; RF equivalence is still gated. */
    bt_max_pwr_set(6, 6, 6, 6);
    hr_bt_app_product_lock(); boot.phase = PREPARED; hr_bt_app_product_unlock();
    return 0;
}

int hr_bt_app_require_radio_identity(void)
{
    struct hr_bt_app_ll_policy *policy;
    uint8_t actual[6];
    unsigned i;
    int result;
    hr_bt_app_product_lock();
    result = boot.phase == PREPARED || boot.phase == PROFILE ? 0 :
        boot.error ? boot.error : HR_BT_BLE_NOT_RUNNING;
    if (!result) {
        boot.phase = PROFILE;
        if (*(volatile uint16_t *)(L01c26890 + 82) ||
            ((volatile uint8_t *)L01c26890)[56] != boot.name_size)
            result = HR_BT_BLE_BUSY;
        for (i = 0; !result && i < 16; ++i)
            if (((volatile uint8_t *)L01c3743c)[i] != boot.identity[i]) result = HR_BT_BLE_FAILED;
        for (i = 0; !result && i < 6; ++i)
            if (((volatile uint8_t *)L01c26890)[1584 + i] != boot.address[i]) result = HR_BT_BLE_FAILED;
        for (i = 0; !result && i < boot.name_size; ++i)
            if (((volatile uint8_t *)L01c26890)[2072 + i] != boot.name[i]) result = HR_BT_BLE_FAILED;
    }
    hr_bt_app_product_unlock();
    if (result) return result;
    /* Profile time is READBACK ONLY: do not overwrite identity on a running
     * controller or redo cold preparation after its globals were initialized. */
    lmp_hci_read_local_address(actual);
    if (!same(actual, boot.address, 6) || !same(gbredr_local_dev + 7, boot.name, boot.name_size + 1))
        return fail(HR_BT_BLE_FAILED);
    result = le_controller_get_mac(actual);
    if (result || !same(actual, boot.ble_address, 6)) return fail(result ? result : HR_BT_BLE_FAILED);
    policy = ll_hci_param_config_get();
    if (!policy || policy->own_address_type) return fail(HR_BT_BLE_FAILED);
    result = hr_bt_app_require_rf_calibration();
    if (result) return fail(result);
    return 0;
}
