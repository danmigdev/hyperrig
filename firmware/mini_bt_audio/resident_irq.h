#ifndef HYPERRIG_BT_RESIDENT_IRQ_H
#define HYPERRIG_BT_RESIDENT_IRQ_H

#include <stdint.h>

typedef void (*hr_bt_resident_irq_handler)(void);

/* Private consumer-compatible boundaries, not public bare-IRQ implementation
 * identities. Balanced calls on CPU0/CPU1 share the resident nesting state.
 * These must not be used to replace local_irq_* byte-spinlock services. */
void hr_bt_resident_irq_local_disable(void);
void hr_bt_resident_irq_local_enable(void);
void hr_bt_resident_irq_system_disable(void);
void hr_bt_resident_irq_system_enable(void);
int hr_bt_resident_irq_disabled(void);
/* Conservative boundary: only zero/nonzero observations are compatible. */
int hr_bt_resident_irq_in_context_bool(void);
/* Exact low-byte result from pinned public init.c. Numeric SDK consumers may
 * use this distinct boundary only after the adapter freshly verifies that source.
 * CONFIG_IPMASK_ENABLE-on critical-section behavior remains unsupported. */
int hr_bt_resident_irq_in_context_exact(void);

/* No irq_info_table override. The derived-call adapter admits only the existing
 * IRQ29/40/41/45 callbacks, priority 2, CPU0. It neither owns nor starts them. */
void hr_bt_resident_irq_request_no_override(uint8_t index, uint8_t priority,
    hr_bt_resident_irq_handler handler, uint8_t cpu_id);
/* The real resident body clears both core banks and has an index-only ABI.
 * Public unrequest_irq ignores cpu_id; only CPU0 selected callers are adapted. */
void hr_bt_resident_irq_unrequest_index(uint8_t index);

#endif
