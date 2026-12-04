#include "resident_timer.h"

_Static_assert(sizeof(uint16_t) == 2, "Resident timer ID width");
_Static_assert(sizeof(uint32_t) == 4, "Resident interval width");

/* ELF-verified imports only. This is os_current_task, NOT os_current_task_rom:
 * the canonical task-table name is required for system timer ownership. */
extern const char *hr_bt_resident_import_timer_current_task(void);
/* __sys_timer_add retains all five arguments: r0-r3 and the first stack word.
 * The one-shot selector is explicit, never inferred from callback data. */
extern uint16_t hr_bt_resident_import_sys_timer_add(const char *owner, void *priv,
    hr_bt_resident_timer_fn callback, uint32_t msec, int one_shot);
extern void hr_bt_resident_import_sys_timer_del(uint16_t id);

uint16_t hr_bt_resident_sys_timer_add(void *priv, hr_bt_resident_timer_fn callback,
    uint32_t msec)
{
    const char *owner = hr_bt_resident_import_timer_current_task();
    return hr_bt_resident_import_sys_timer_add(owner, priv, callback, msec, 0);
}

void hr_bt_resident_sys_timer_del(uint16_t id)
{
    hr_bt_resident_import_sys_timer_del(id);
}

uint16_t hr_bt_resident_sys_timeout_add(void *priv, hr_bt_resident_timer_fn callback,
    uint32_t msec)
{
    const char *owner;
    if (msec < 3) {
        msec = 3;
    }
    owner = hr_bt_resident_import_timer_current_task();
    return hr_bt_resident_import_sys_timer_add(owner, priv, callback, msec, 1);
}

void hr_bt_resident_sys_timeout_del(uint16_t id)
{
    hr_bt_resident_import_sys_timer_del(id);
}
