/* Public SDK aes_hw lock sequence, sharing the existing application's AES lock.
 * No duplicated writable lock or IRQ nesting state is introduced. */
#include "resident_aes_lock.h"
#include <stdint.h>

extern volatile uint8_t hr_bt_resident_import_aes_lock_byte;
extern void hr_bt_resident_import_aes_irq_enter(void);
extern void hr_bt_resident_import_aes_irq_leave(void);

#ifdef HYPERRIG_BT_AES_NATIVE_TEST
/* Native-only observation/model hooks; never provided in a target link. */
extern void hr_bt_test_aes_acquire(volatile uint8_t *byte);
extern void hr_bt_test_aes_release(volatile uint8_t *byte);
#endif

void hr_bt_resident_aes_lock(void)
{
    hr_bt_resident_import_aes_irq_enter();
#ifdef HYPERRIG_BT_AES_NATIVE_TEST
    hr_bt_test_aes_acquire(&hr_bt_resident_import_aes_lock_byte);
#else
    __asm__ volatile("csync" ::: "memory");
    __asm__ volatile("1:\n\ttestset b[%0]\n\tifeq goto 1b" ::
                     "r"(&hr_bt_resident_import_aes_lock_byte) : "memory");
    __asm__ volatile("csync" ::: "memory");
#endif
}

void hr_bt_resident_aes_unlock(void)
{
#ifdef HYPERRIG_BT_AES_NATIVE_TEST
    hr_bt_test_aes_release(&hr_bt_resident_import_aes_lock_byte);
#else
    __asm__ volatile("csync" ::: "memory");
    hr_bt_resident_import_aes_lock_byte = 0;
#endif
    hr_bt_resident_import_aes_irq_leave();
}
