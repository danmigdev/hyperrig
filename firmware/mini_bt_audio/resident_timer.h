#ifndef HR_BT_RESIDENT_TIMER_H
#define HR_BT_RESIDENT_TIMER_H

#include <stdint.h>

typedef void (*hr_bt_resident_timer_fn)(void *priv);

/* Private ABI for the frozen w20 preflight010-01 resident only (ELF SHA-256
 * 5fcb39492986d5e3e6e52e2309be6f0208ac08f710704003195ebe79147a4698).
 * Imports require fresh symbol/boundary/hash verification; no SDK-name aliases.
 * These use the existing system timer pool, task ownership, queue delivery,
 * and cancellation. They do not initialize or replace the resident scheduler.
 * The owning task must service its resident callback queue. Calls require the
 * same initialized RTOS/context preconditions as the SDK functions; deletion
 * can wait for an in-progress post and is not an interrupt-safe substitute.
 * Add returns the resident 16-bit ID, or zero on allocation failure, unchanged.
 * Callback and priv are forwarded unchanged, including non-NULL priv.
 * Evidence: build/runtime-timer-abi-01 (static analysis, no target execution).
 */
uint16_t hr_bt_resident_sys_timer_add(void *priv, hr_bt_resident_timer_fn callback,
    uint32_t msec);
void hr_bt_resident_sys_timer_del(uint16_t id);

/* One-shot system/task delivery, not usr_timeout interrupt delivery.
 * Like the public SDK wrapper, timeout intervals below 3 ms become 3 ms. */
uint16_t hr_bt_resident_sys_timeout_add(void *priv, hr_bt_resident_timer_fn callback,
    uint32_t msec);
void hr_bt_resident_sys_timeout_del(uint16_t id);

/* Deliberately unresolved: sys_timer_modify, sys_timer_re_run,
 * sys_timer_set_user_data, usr_timeout_add and usr_timeout_del.
 * Do not substitute system timers for user timers or manufacture statuses.
 */

#endif
