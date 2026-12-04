/* Bridge the AC79 application's SSP confirmation event to its current peer. */
typedef unsigned char u8;
typedef unsigned int u32;
struct bt_event { u8 code, args[7]; u32 value; };
/* Offsets are checked against the pinned SDK's lmp_connection and
 * lmp_simple_pair type metadata in confirmation.py before linking. */
struct ssp_capabilities { u8 io, oob, authentication; };
struct lmp_simple_pair {
    struct ssp_capabilities local;
    u8 before_remote[105];
    struct ssp_capabilities remote;
    u8 before_protocol[85];
    u8 protocol;
};
struct lmp_connection { u8 before_ssp[256]; struct lmp_simple_pair *ssp; };

extern int bt_event_notify(int source, struct bt_event *event);
extern void hr_bt_app_product_lock(void) __asm__("hr_ssp_local_hr_bt_app_product_lock");
extern void hr_bt_app_product_unlock(void) __asm__("hr_ssp_local_hr_bt_app_product_unlock");
extern volatile u8 L01c26890[], L01c1f180[];
extern u32 console_helpers_now_ms(void), console_helpers_key_left(u32);
extern struct lmp_connection *lmp_conn_for_address(const u8 *) __asm__("hr_ssp_local_lmp_conn_for_address");
extern void lmp_hci_cmd_to_conn_for_addr(const u8 *, int, ...) __asm__("hr_ssp_local_lmp_hci_cmd_to_conn_for_addr");
extern void storage_coordination_notify(int, int, int);

enum { HCI_EVENTS = 2, USER_CONFIRMATION_REQUEST = 0x33,
       CONFIRMATION_REPLY = 0x042c, CONFIRMATION_NEGATIVE_REPLY = 0x042d };

/* Product diagnostics report only the first failed condition. No peer
 * identifier, credential or confirmation number is included in the event
 * stream.
 *
 * The peer's MITM bit (remote.authentication & 1) is not a refusal reason.
 * The pedal declares NoInputNoOutput, so the association model is Just Works
 * whatever the peer asks for, and the resulting key is unauthenticated. The
 * peer that asked for MITM protection decides whether that key is enough for
 * its use (Bluetooth Core, Vol 3 Part C, 5.2.2.6, IO capability mapping).
 * Android sets the bit on every pairing started from its settings, and the
 * original firmware pairs under the same exchange. RC12 and RC13 refused here
 * with reason 5; that number stays unused so logged reasons keep one meaning.
 * Admission is still decided by the pedal's own pairing window (7, 8 and 9). */
static __attribute__((always_inline)) inline unsigned refusal_reason(const struct lmp_simple_pair *ssp)
{
    if (!ssp) return 1;
    if (ssp->local.io != 3 || ssp->local.oob || ssp->local.authentication != 2) return 2;
    if (ssp->remote.oob) return 3;
    if (ssp->remote.authentication > 5) return 4;
    if (ssp->protocol) return 6;
    if (!L01c26890[60] || !L01c1f180[17]) return 7;
    if ((L01c26890[1536] & 1) || L01c26890[61]) return 8;
    if (!console_helpers_key_left(console_helpers_now_ms())) return 9;
    return 0;
}

__attribute__((section(".bt_stack_code")))
int hr_classic_confirmation_event(int source, struct bt_event *event)
{
    if (source == HCI_EVENTS && event->code == USER_CONFIRMATION_REQUEST) {
        int decision = 2;  /* Stale event: its link has already closed. */
        unsigned reason = 0;
        hr_bt_app_product_lock();
        struct lmp_connection *link = lmp_conn_for_address(event->args);
        if (link) {
            reason = refusal_reason(link->ssp);
            decision = reason == 0;
        }
        hr_bt_app_product_unlock();
        if (decision != 2) {
            /* USER_CTRL_PAIR uses these same two HCI commands. Its deferred
             * SDK wrapper addresses the most recently connected phone; this
             * event already carries the peer whose SSP transaction is pending. */
            lmp_hci_cmd_to_conn_for_addr(event->args, 1, decision ?
                                         CONFIRMATION_REPLY : CONFIRMATION_NEGATIVE_REPLY);
        }
        storage_coordination_notify(32, -52, decision);
        if (reason) storage_coordination_notify(32, -54, reason);
    }
    return bt_event_notify(source, event);
}
