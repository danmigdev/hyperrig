#include "resident_os_extra.h"

_Static_assert(sizeof(struct hr_bt_resident_mutex) == 80, "Resident mutex size");
_Static_assert(_Alignof(struct hr_bt_resident_mutex) == 4, "Resident mutex alignment");

/* The canonical-name import is shared with the existing timer proof, not with
 * the raw-TCB-name bridge. Link only with the frozen-ELF verified import map. */
extern const char *hr_bt_resident_import_timer_current_task(void);
extern void hr_bt_resident_import_mutex_delete_effect(struct hr_bt_resident_mutex *mutex);

const char *hr_bt_resident_os_current_task(void)
{
    return hr_bt_resident_import_timer_current_task();
}

int hr_bt_resident_os_mutex_create_compat(struct hr_bt_resident_mutex *storage)
{
    /* Public SDK contract: perform initialization, then return literal zero;
     * this value does not describe the kernel allocation/initialization result. */
    hr_bt_resident_os_mutex_create_effect(storage);
    return 0;
}

void hr_bt_resident_os_mutex_delete_effect(struct hr_bt_resident_mutex *mutex)
{
    hr_bt_resident_import_mutex_delete_effect(mutex);
}
