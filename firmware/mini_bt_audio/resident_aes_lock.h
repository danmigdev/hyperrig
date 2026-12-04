/* Shared AES engine lock; imports require exact existing-base ELF proof. */
#ifndef HYPERRIG_BT_AUDIO_RESIDENT_AES_LOCK_H
#define HYPERRIG_BT_AUDIO_RESIDENT_AES_LOCK_H

/* Same original lock byte and nested local-IRQ helpers as the existing AES users.
 * Nonrecursive, balanced on the same core; no allocation, scheduler or new lock
 * instance. Never sleep, yield or perform unrelated work while holding it.
 * This does not initialize AES or prove all SDK interrupt APIs equivalent. */
void hr_bt_resident_aes_lock(void);
void hr_bt_resident_aes_unlock(void);

#endif
