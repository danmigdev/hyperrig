/* Additional private bindings to independently verified resident OS bodies.
 * These are not public SDK aliases or permission to initialize/use the OS. */
#ifndef HYPERRIG_BT_AUDIO_RESIDENT_OS_EXTRA_H
#define HYPERRIG_BT_AUDIO_RESIDENT_OS_EXTRA_H

#include "resident_os.h"

/* No arguments; genuine pointer result in r0. Uses the resident hardware-system
 * IRQ lock and task-info table to canonicalize the current TCB name, falling
 * back to that raw name when absent from the table. Distinct from
 * hr_bt_resident_os_current_task_name; no copying, registration or new storage.
 * Requires initialized task context and the existing resident task table. */
const char *hr_bt_resident_os_current_task(void);

/* r0=caller-owned storage; r0 result is the public SDK's literal zero AFTER the
 * genuine resident initialization effect returns. Zero is NOT an allocation-
 * success report: the pinned public os_mutex_create ignores the kernel handle
 * and returns zero unconditionally. Fatal/asserting initialization does not
 * become a successful return. Requires valid 80-byte, 4-aligned storage and
 * legal initialization context, exactly once before use. This distinct wrapper
 * is only for the separately proved observed-return compatibility domain. */
int hr_bt_resident_os_mutex_create_compat(struct hr_bt_resident_mutex *storage);

/* r0=initialized, caller-owned static recursive mutex. Calls the genuine queue
 * deletion body: clears queue type, unregisters the queue, and retains its real
 * static-allocation/free decision. No status is available or synthesized.
 * Use only after all users/waiters are gone and ownership is quiescent; this
 * neither waits for them nor proves teardown ordering. NULL is not supported. */
void hr_bt_resident_os_mutex_delete_effect(struct hr_bt_resident_mutex *mutex);

#endif
