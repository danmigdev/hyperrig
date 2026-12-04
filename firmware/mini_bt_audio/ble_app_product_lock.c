/* Exact application byte58 lock protocol, not a Bluetooth host lock. */
#include "ble_app_product.h"
extern uint8_t L01c26890[];
extern void storage_coordination_irq_enter(void);
extern void storage_coordination_irq_leave(void);

__attribute__((noinline)) void hr_bt_app_product_lock(void)
{
    storage_coordination_irq_enter();
    __asm__ volatile("csync\n.Lhr_ble_lock_%=:\n"
                     "testset b[%0]\nifeq goto .Lhr_ble_lock_%=\ncsync"
                     : : "r" (L01c26890 + 58) : "memory");
}

void hr_bt_app_product_unlock(void)
{
    __asm__ volatile("csync" : : : "memory");
    *(volatile uint8_t *)(L01c26890 + 58) = 0;
    storage_coordination_irq_leave();
}
