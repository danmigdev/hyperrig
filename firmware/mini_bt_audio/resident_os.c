#include "resident_os.h"

_Static_assert(sizeof(struct hr_bt_resident_sem) == 80, "Resident semaphore size");
_Static_assert(_Alignof(struct hr_bt_resident_sem) == 4, "Resident semaphore alignment");
_Static_assert(sizeof(int) == 4, "Resident integer width");
_Static_assert(sizeof(struct hr_bt_resident_mutex) == 80, "Resident mutex size");
_Static_assert(_Alignof(struct hr_bt_resident_mutex) == 4, "Resident mutex alignment");

/* Supplied only by an ELF-verified linker import map, never by fallback services.
 * These deliberately reduced signatures match the surviving resident bodies. */
extern struct hr_bt_resident_sem *hr_bt_resident_import_create_zero(
    struct hr_bt_resident_sem *storage);
extern int hr_bt_resident_import_pend(struct hr_bt_resident_sem *sem, int timeout_ticks);
extern void hr_bt_resident_import_post_effect(struct hr_bt_resident_sem *sem);
extern void hr_bt_resident_import_clear_effect(struct hr_bt_resident_sem *sem);
extern int hr_bt_resident_import_taskq_wait(int *argv);
extern int hr_bt_resident_import_taskq_post(const char *name, int type, int argc, int *argv);
extern int hr_bt_resident_import_task_create_null(hr_bt_resident_task_fn func,
    uint8_t priority, uint32_t stack_words, int queue_bytes, const char *name);
extern int hr_bt_resident_import_task_create_registered_null(hr_bt_resident_task_fn func,
    const char *name);
extern const char *hr_bt_resident_import_current_task_name(void);
extern void hr_bt_resident_import_mutex_create_effect(struct hr_bt_resident_mutex *storage);
extern int hr_bt_resident_import_mutex_wait(struct hr_bt_resident_mutex *mutex);
extern void hr_bt_resident_import_mutex_post_effect(struct hr_bt_resident_mutex *mutex);
extern void hr_bt_resident_import_delay_ticks(int ticks);
extern void hr_bt_resident_import_local_irq_disable(void);
extern void hr_bt_resident_import_local_irq_enable(void);
extern void *hr_bt_resident_import_malloc(uint32_t bytes);
extern void hr_bt_resident_import_free(void *memory);

struct hr_bt_resident_sem *hr_bt_resident_os_create_zero(struct hr_bt_resident_sem *storage)
{
    return hr_bt_resident_import_create_zero(storage);
}

int hr_bt_resident_os_pend(struct hr_bt_resident_sem *sem, int timeout_ticks)
{
    return hr_bt_resident_import_pend(sem, timeout_ticks);
}

void hr_bt_resident_os_post_effect(struct hr_bt_resident_sem *sem)
{
    hr_bt_resident_import_post_effect(sem);
}

void hr_bt_resident_os_clear_effect(struct hr_bt_resident_sem *sem)
{
    hr_bt_resident_import_clear_effect(sem);
}

int hr_bt_resident_os_taskq_wait(int *argv)
{
    return hr_bt_resident_import_taskq_wait(argv);
}

int hr_bt_resident_os_taskq_post(const char *name, int type, int argc, int *argv)
{
    return hr_bt_resident_import_taskq_post(name, type, argc, argv);
}

int hr_bt_resident_os_task_create_null(hr_bt_resident_task_fn func,
    uint8_t priority, uint32_t stack_words, int queue_bytes, const char *name)
{
    return hr_bt_resident_import_task_create_null(func, priority, stack_words, queue_bytes, name);
}

int hr_bt_resident_os_task_create_registered_null(hr_bt_resident_task_fn func, const char *name)
{
    return hr_bt_resident_import_task_create_registered_null(func, name);
}

const char *hr_bt_resident_os_current_task_name(void)
{
    return hr_bt_resident_import_current_task_name();
}

void hr_bt_resident_os_mutex_create_effect(struct hr_bt_resident_mutex *storage)
{
    hr_bt_resident_import_mutex_create_effect(storage);
}

int hr_bt_resident_os_mutex_wait(struct hr_bt_resident_mutex *mutex)
{
    return hr_bt_resident_import_mutex_wait(mutex);
}

void hr_bt_resident_os_mutex_post_effect(struct hr_bt_resident_mutex *mutex)
{
    hr_bt_resident_import_mutex_post_effect(mutex);
}

void hr_bt_resident_os_delay_ticks(int ticks)
{
    hr_bt_resident_import_delay_ticks(ticks);
}

void hr_bt_resident_os_local_irq_disable(void)
{
    hr_bt_resident_import_local_irq_disable();
}

void hr_bt_resident_os_local_irq_enable(void)
{
    hr_bt_resident_import_local_irq_enable();
}

void *hr_bt_resident_os_malloc(uint32_t bytes)
{
    return hr_bt_resident_import_malloc(bytes);
}

void hr_bt_resident_os_free(void *memory)
{
    hr_bt_resident_import_free(memory);
}
