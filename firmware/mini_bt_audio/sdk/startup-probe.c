/* The Bluetooth start-up sequence, the root of the LTO link (tools/mini_bt_sdk.py). */
extern int hr_bt_app_boot_prepare(void);
extern int btstack_init(void);
int hr_bt_combined_startup_probe(void) {
    int result = hr_bt_app_boot_prepare();
    return result ? result : btstack_init();
}
