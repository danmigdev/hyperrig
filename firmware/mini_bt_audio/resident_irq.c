#include "resident_irq.h"

_Static_assert(sizeof(int) == 4, "Resident integer width");
_Static_assert(sizeof(uint8_t) == 1, "Resident IRQ argument width");
#ifndef HYPERRIG_BT_IRQ_NATIVE_TEST
_Static_assert(sizeof(hr_bt_resident_irq_handler) == 4, "Resident callback width");
#endif

/* Resolved only from the frozen ELF's verified symbols. No private counter,
 * lock byte, fallback import, or independent IRQ registration owner exists. */
extern void hr_bt_resident_import_irq_enter(void);
extern void hr_bt_resident_import_irq_leave(void);
extern int hr_bt_resident_import_irq_disabled(void);
extern volatile unsigned int hr_bt_resident_import_irq_cpu_lock_count[2];
extern void hr_bt_resident_import_irq_register(uint8_t index, uint8_t priority,
    hr_bt_resident_irq_handler handler, uint8_t cpu_id);
extern void hr_bt_resident_import_irq_unregister(uint8_t index);

#ifdef HYPERRIG_BT_IRQ_NATIVE_TEST
extern unsigned int hr_bt_irq_test_core(void);
extern unsigned int hr_bt_irq_test_icfg(void);
extern void hr_bt_irq_test_sync(void);
extern void hr_bt_irq_test_lock(void);
extern void hr_bt_irq_test_unlock(void);
#define core_id() hr_bt_irq_test_core()
#define read_icfg() hr_bt_irq_test_icfg()
#define sync() hr_bt_irq_test_sync()
#define lock() hr_bt_irq_test_lock()
#define unlock() hr_bt_irq_test_unlock()
#else
static unsigned int core_id(void)
{
    unsigned int value;
    __asm__ volatile("%0 = cnum" : "=r"(value) :: "memory");
    return value;
}
static unsigned int read_icfg(void)
{
    unsigned int value;
    __asm__ volatile("%0 = icfg" : "=r"(value) :: "memory");
    return value;
}
#define sync() __asm__ volatile("csync" ::: "memory")
#define lock() __asm__ volatile("lockset" ::: "memory")
#define unlock() __asm__ volatile("lockclr" ::: "memory")
#endif

/* Materialize symbol addresses: direct calls/gotos have limited reach between
 * flash and RAM. This compiler constraint creates no writable pointer table. */
#define import_address(pointer) __asm__ volatile("" : "+r"(pointer))

void hr_bt_resident_irq_local_disable(void)
{
    void (*enter)(void) = hr_bt_resident_import_irq_enter;
    import_address(enter);
    enter();
}

void hr_bt_resident_irq_local_enable(void)
{
    void (*leave)(void) = hr_bt_resident_import_irq_leave;
    import_address(leave);
    leave();
}

/* The existing product's enter/leave protocol: local IRQ nesting first,
 * the original per-core hardware-lock nesting next, then a barrier. */
void hr_bt_resident_irq_system_disable(void)
{
    void (*enter)(void) = hr_bt_resident_import_irq_enter;
    import_address(enter);
    enter();
    if (!hr_bt_resident_import_irq_cpu_lock_count[core_id()]++)
        lock();
    sync();
}

void hr_bt_resident_irq_system_enable(void)
{
    sync();
    if (!--hr_bt_resident_import_irq_cpu_lock_count[core_id()])
        unlock();
    void (*leave)(void) = hr_bt_resident_import_irq_leave;
    import_address(leave);
    leave();
}

int hr_bt_resident_irq_disabled(void)
{
    int (*disabled)(void) = hr_bt_resident_import_irq_disabled;
    import_address(disabled);
    return disabled();
}

int hr_bt_resident_irq_in_context_bool(void)
{
    /* Retain the conservative observation boundary for callers whose proof
     * does not include the freshly verified public numeric implementation. */
    return (read_icfg() & 255u) != 0;
}

int hr_bt_resident_irq_in_context_exact(void)
{
    /* Pinned public apps/common/system/init.c: cpu_in_irq returns flag & 0xff,
     * not a normalized boolean. Numeric adaptation is separately proof-gated. */
    return (int)(read_icfg() & 255u);
}

void hr_bt_resident_irq_request_no_override(uint8_t index, uint8_t priority,
    hr_bt_resident_irq_handler handler, uint8_t cpu_id)
{
    void (*request)(uint8_t, uint8_t, hr_bt_resident_irq_handler, uint8_t) =
        hr_bt_resident_import_irq_register;
    import_address(request);
    request(index, priority, handler, cpu_id);
}

void hr_bt_resident_irq_unrequest_index(uint8_t index)
{
    void (*unrequest)(uint8_t) = hr_bt_resident_import_irq_unregister;
    import_address(unrequest);
    unrequest(index);
}
