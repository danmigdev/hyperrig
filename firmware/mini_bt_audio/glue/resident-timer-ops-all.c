/* AC79 system.a timer.c operations on the resident timer list. */
#include <stdint.h>
#include <stddef.h>

struct timer_node {
    struct timer_node *next;
    struct timer_node *prev;
};
struct system_timer {
    struct timer_node entry;
    void (*callback)(void *);
    void *context;
    uint32_t owner;
    uint32_t deadline;
    uint32_t period_and_flags;
    uint16_t id;
};
_Static_assert(offsetof(struct system_timer, id) == 28, "resident timer ID offset");
_Static_assert(offsetof(struct system_timer, deadline) == 20, "resident deadline offset");

extern struct timer_node L01c1f22c;
extern uint8_t L01c26890[];
extern void storage_coordination_irq_enter(void);
extern void storage_coordination_irq_leave(void);
extern uint32_t L02041866(void);
extern void L020403ee(void *sem);
extern uint32_t phase3_p13_get_min_precesion(void);
extern void phase3_p13_timer1_run(uint32_t period);

static void lock_timers(void)
{
    storage_coordination_irq_enter();
    __asm__ volatile("csync\n1: testset b[%0]\nifeq goto 1b\ncsync"
                     :: "r"(L01c26890 + 70) : "memory");
}

static void unlock_timers(void)
{
    __asm__ volatile("csync" ::: "memory");
    *(volatile uint8_t *)(L01c26890 + 70) = 0;
    storage_coordination_irq_leave();

}

static struct system_timer *find_timer(uint16_t id)
{
    for (struct timer_node *node = L01c1f22c.next; node != &L01c1f22c; node = node->next) {
        struct system_timer *timer = (struct system_timer *)node;
        if (timer->id == id)
            return timer;
    }
    return NULL;
}

void sys_timer_re_run(uint16_t id)
{
    lock_timers();
    struct system_timer *timer = find_timer(id);
    if (timer != NULL)
        timer->deadline = L02041866() + (timer->period_and_flags & 0x00ffffffu);
    unlock_timers();
    L020403ee(L01c26890 + 3908);
}

int sys_timer_modify(uint16_t id, uint32_t period)
{
    lock_timers();
    uint32_t precision = phase3_p13_get_min_precesion();
    struct system_timer *timer = find_timer(id);
    if (timer != NULL) {
        timer->period_and_flags = (timer->period_and_flags & 0xff000000u) | (period & 0x00ffffffu);
        timer->deadline = L02041866() + period;
    }
    if (precision > period)
        phase3_p13_timer1_run(period);
    unlock_timers();
    L020403ee(L01c26890 + 3908);
    return 0;
}

/* The pinned SDK disables SYS_TMR debug output. The timer ISR owns removal. */
void usr_timer_del(uint16_t id)
{
    struct timer_node *heads = (struct timer_node *)(L01c26890 + 1876);
    lock_timers();
    for (unsigned i = 0; i < 2; ++i) {
        struct timer_node *head = &heads[i];
        for (struct timer_node *node = head->next; node != head; node = node->next) {
            struct system_timer *timer = (struct system_timer *)node;
            if (timer->id == id) {
                timer->period_and_flags |= 1u << 24;
                break;
            }
        }
    }
    unlock_timers();
}
