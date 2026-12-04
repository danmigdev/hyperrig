/* Private bridge to verified resident RTOS specializations, NOT SDK os_* aliases.
 * No initialization, task ownership, scheduling policy or runtime safety is
 * established here. Callers must supply valid live objects and task context;
 * these functions do not validate pointers or suppress resident assertions. */
#ifndef HYPERRIG_BT_AUDIO_RESIDENT_OS_H
#define HYPERRIG_BT_AUDIO_RESIDENT_OS_H

#include <stdint.h>

/* Caller-owned persistent storage. The verified PI32v2 FreeRTOS queue/semaphore
 * object is 80 bytes, aligned to 4. Never inspect, copy or reinitialize it while
 * in use. This definition is not a replacement OS implementation. */
struct hr_bt_resident_sem {
    uint32_t opaque[20];
};

typedef void (*hr_bt_resident_task_fn)(void *);

/* All register/stack descriptions below refer to the verified PI32v2 C ABI:
 * 32-bit pointers/ints; r0-r3 hold the first four arguments; further arguments
 * begin at entry [sp]. Scalar/pointer results are in r0. The implementation uses
 * named linker imports; a build must verify the frozen ELF before defining them.
 * Historical L-prefixed symbol spellings are NOT current addresses. */

/* r0=storage. Initializes count=0, maximum=255 and returns the REAL queue handle,
 * not a public os_sem_create status. No nonzero-count operation is provided. */
struct hr_bt_resident_sem *hr_bt_resident_os_create_zero(
    struct hr_bt_resident_sem *storage);

/* r0=sem, r1=timeout_ticks; real status returned unchanged: 0 success, 3 IRQ
 * rejection, 11 unsuccessful receive. Timeout 0 waits indefinitely, -1 polls,
 * positive values are ticks (100 Hz in the verified base). */
int hr_bt_resident_os_pend(struct hr_bt_resident_sem *sem, int timeout_ticks);

/* r0=sem. Post retains the resident task/ISR wake behavior but has NO usable
 * success/overflow status. Clear sets count to zero under the resident lock;
 * it has NO status and does not provide nonzero counts or wake blocked tasks. */
void hr_bt_resident_os_post_effect(struct hr_bt_resident_sem *sem);
void hr_bt_resident_os_clear_effect(struct hr_bt_resident_sem *sem);

/* r0=argv. Infinite wait only; returns real status (13 normal message, 22 receive
 * failure) and services callback messages internally. No fmt, capacity or timeout
 * argument exists in this specialization. Public SDK IR also ignores capacity.
 * The owner MUST size argv for every possible message: normal packets need
 * 1 + payload words, and the sender caps payload at 18. Callback layouts require
 * their complete SDK-defined arguments/result/semaphore words. No bounds checks
 * protect a smaller buffer; this API must not be used as a bounded receive. */
int hr_bt_resident_os_taskq_wait(int *argv);

/* r0=name, r1=type, r2=argc, r3=argv. Pass 0..18 payload words and valid argv when
 * argc>0; upper counts are truncated by the resident, not rejected. Real status
 * is preserved: 0 success, 14 missing task, 4 no queue, 21 insufficient space.
 * This function neither retries nor manufactures queue availability. */
int hr_bt_resident_os_taskq_post(const char *name, int type, int argc, int *argv);

/* r0=func, r1=priority, r2=stack_words, r3=queue_bytes, entry [sp]=name.
 * The resident task parameter is fixed to NULL; no non-NULL parameter is exposed.
 * Stack units are 32-bit words. Queue units are BYTES (a multiple of four), unlike
 * the ambiguous public header comment. Valid priority/storage/name, creation
 * context and exclusive task ownership remain the owner's responsibility.
 * Forwards the genuine creation result; does not register a task or start radio. */
int hr_bt_resident_os_task_create_null(hr_bt_resident_task_fn func,
    uint8_t priority, uint32_t stack_words, int queue_bytes, const char *name);

/* r0=func, r1=name. Uses the existing task-info table and retains its real -14
 * missing-name failure. The verified table includes btstack/btctrler, but NOT
 * btencry. Do not treat name presence as permission to start a duplicate task. */
int hr_bt_resident_os_task_create_registered_null(hr_bt_resident_task_fn func,
    const char *name);

/* No arguments; returns the resident current-TCB name, not a copied string or
 * the table-canonicalized os_current_task result. Requires initialized task
 * context and does not establish lifetime beyond that task's lifetime. */
const char *hr_bt_resident_os_current_task_name(void);

/* Distinct type prevents accidental semaphore/mutex interchange. The resident
 * recursive mutex uses the same 80-byte, 4-aligned FreeRTOS queue layout. */
struct hr_bt_resident_mutex {
    uint32_t opaque[20];
};

/* r0=storage. Initializes the genuine resident recursive mutex (queue type 4,
 * available count 1). The specialized body has NO usable status or handle result.
 * Initialize exactly once before use; zeroed storage alone is NOT initialized. */
void hr_bt_resident_os_mutex_create_effect(struct hr_bt_resident_mutex *storage);

/* r0=mutex; infinite wait only. Real result is preserved: 0 acquired, 11 failed,
 * 3 invalid context before OS initialization. After OS initialization, IRQ or
 * IRQ-disabled calls can ASSERT rather than return. No finite timeout/poll API
 * is exposed. Recursive ownership/count handling remains in the resident OS. */
int hr_bt_resident_os_mutex_wait(struct hr_bt_resident_mutex *mutex);

/* r0=mutex. Releases one recursive acquisition; has NO usable status. Requires
 * the owning task and valid acquisition depth. Invalid context may ASSERT. */
void hr_bt_resident_os_mutex_post_effect(struct hr_bt_resident_mutex *mutex);

/* r0=ticks. Nonnegative ticks only; zero yields, positive values use the resident
 * delayed-task scheduler (100 Hz in the verified base). Task context is required;
 * this is neither busy-waiting nor safe under an IRQ/spinlock critical section. */
void hr_bt_resident_os_delay_ticks(int ticks);

/* No arguments/results. These match the public two-core local_irq_* branch:
 * nested local interrupt exclusion PLUS its shared Bluetooth byte spinlock.
 * They are NOT bare CLI/STI or the distinct hardware sys_local_irq_* lock.
 * Balance on the same core; do not block/yield, migrate, or acquire a mutex while
 * held. No maximum hold-time or scheduling/lock-order safety is established. */
void hr_bt_resident_os_local_irq_disable(void);
void hr_bt_resident_os_local_irq_enable(void);

/* r0=byte count/result pointer, or r0=pointer for free. Calls the existing resident
 * dlmalloc/free and its existing arena/lock: no new heap, no effect-pool compaction
 * and no moving of still-allocated blocks. NULL/free and allocation failure pass
 * through unchanged. Free only a live allocation from this same allocator;
 * never pass effect-pool pointers. Zero-size semantics are the resident's own.
 * Task-context use only; available capacity, fragmentation and bounded latency
 * are NOT guaranteed. This API allocates no storage until explicitly called. */
void *hr_bt_resident_os_malloc(uint32_t bytes);
void hr_bt_resident_os_free(void *memory);

#endif
