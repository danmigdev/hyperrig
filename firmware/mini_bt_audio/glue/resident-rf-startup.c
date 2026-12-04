#include "ble_app_owner.h"

extern void L02041abe(void);

static volatile unsigned char rf_calibrated;

int wf_rf_common_init(void)
{
    if (!rf_calibrated) {
        L02041abe();
        rf_calibrated = 1;
    }

    /* This image starts only Bluetooth. The SDK's nonzero result
     * selects the Wi-Fi coexistence continuation. */
    return 0;
}

int hr_bt_app_require_rf_calibration(void)
{
    return rf_calibrated ? 0 : HR_BT_BLE_FAILED;
}
