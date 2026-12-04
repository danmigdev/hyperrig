/* AC79 power_hw.c registration operations on the resident power list. */
#include <stddef.h>
#include <stdint.h>

struct low_power_registration {
    struct low_power_registration *next;
    struct low_power_registration *prev;
    void *context;
    uint8_t sleeping;
    const void *operations;
};

_Static_assert(sizeof(struct low_power_registration) == 20, "resident registration size");
_Static_assert(offsetof(struct low_power_registration, operations) == 16, "resident callback offset");

extern struct low_power_registration L01c1fa30;
extern void phase3_p11_low_power_hw_unsleep_lock(void);
extern void phase3_p11_low_power_hw_unsleep_unlock(void);
extern void hr_bt_resident_os_local_irq_disable(void);
extern void hr_bt_resident_os_local_irq_enable(void);
extern void *hr_bt_resident_os_malloc(uint32_t size);
extern void hr_bt_resident_os_free(void *memory);
extern void P33_SYSTEM_RESET(void);

void *low_power_get(void *context, const void *operations)
{
    struct low_power_registration *entry = hr_bt_resident_os_malloc(sizeof(*entry));
    if (entry == NULL) {
        P33_SYSTEM_RESET();
        for (;;) {
        }
    }
    entry->context = context;
    entry->sleeping = 0;
    entry->operations = operations;
    phase3_p11_low_power_hw_unsleep_lock();
    hr_bt_resident_os_local_irq_disable();
    struct low_power_registration *head = &L01c1fa30;
    struct low_power_registration *prev = head->prev;
    entry->prev = prev;
    entry->next = head;
    prev->next = entry;
    head->prev = entry;
    hr_bt_resident_os_local_irq_enable();
    phase3_p11_low_power_hw_unsleep_unlock();
    return entry;
}

void low_power_put(void *registration)
{
    struct low_power_registration *entry = registration;
    phase3_p11_low_power_hw_unsleep_lock();
    hr_bt_resident_os_local_irq_disable();
    entry->prev->next = entry->next;
    entry->next->prev = entry->prev;
    hr_bt_resident_os_local_irq_enable();
    phase3_p11_low_power_hw_unsleep_unlock();
    hr_bt_resident_os_free(entry);
}
