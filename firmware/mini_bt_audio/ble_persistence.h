/* Actual application-backed LE syscfg storage; no in-memory bond-count substitute. */
#ifndef HYPERRIG_BT_AUDIO_BLE_PERSISTENCE_H
#define HYPERRIG_BT_AUDIO_BLE_PERSISTENCE_H
#include "ble_app_owner.h"

/* Must succeed BEFORE btstack_init/sm_init. Existing application settings load
 * must already have completed. Valid records are preserved; an absent/corrupt
 * identity or metadata record is NOT interpreted as a fresh no-bonds store. */
int hr_bt_persistence_prepare(void);
int hr_bt_persistence_error(void);
/* Active ingress guard: catches external/legacy metadata changes and cache drift. */
int hr_bt_persistence_check(void);
/* SDK public scalar ABI (u16 IDs/lengths), not the old unsigned helper ABI. */
int syscfg_read(uint16_t record, void *bytes, uint16_t length);
int syscfg_write(uint16_t record, void *bytes, uint16_t length);

/* Private replacement for the old list-clear operation inside the original
 * forget flow, AFTER its disconnect wait and with application reset-block61 set.
 * It uses the new SDK list cache and the existing deferred application store.
 * Original outer forget cleanup/notifications still belong to the application.
 * NOT a drop-in ignored-return call replacement: the original handler proceeds
 * to raw cache clearing even after its disconnect wait times out. Integration
 * MUST test this result and skip that outer raw cleanup on failure; replacing
 * only its old call instruction without a failure branch is insufficient.
 */
int hr_bt_persistence_forget_ble(void);

/* Actual Classic database_file.c VM ABI, documented here to prevent a false
 * syscfg alias. btstack_main installs bt_vm_interface() at base index62; its
 * databases span records62..71,72..81,82, each32 bytes. None is provided by the
 * existing application BLE cache (109:34,113:14,114..118:52). The Classic provider
 * bt_vm_interface remains genuinely UNDEFINED until a real persistent extent
 * and its store semantics are proved. Returning NULL is unsafe: the SDK wrapper
 * then reports requested read/write lengths without doing I/O.
 */
struct hr_bt_classic_vm_interface {
    int (*open)(unsigned record, unsigned record_size);
    int (*read)(void *bytes, unsigned size);
    int (*write)(void *bytes, unsigned size);
    int (*seek)(unsigned offset, unsigned origin);
    int (*close)(void);
};
/* open must return0 on failure (negative is treated as success by this SDK);
 * read/write must return actual bytes, seek must honor the real record extent.
 * No body, empty-file emulation, invented record remapping, or success defaults.
 */
void *bt_vm_interface(void);
#endif
