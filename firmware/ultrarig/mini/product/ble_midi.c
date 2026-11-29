/* MIDI over Bluetooth Low Energy: the pedal as a Bluetooth MIDI device, beside the editor's link.
 *
 * The service of MIDI over Bluetooth Low Energy (03B80E5A-EDE8-4B33-A751-6CE34EC4C700) has one characteristic
 * (7772E5DB-3868-4112-A1A9-F2669D106BF3) that a device writes without an answer and that the other reads by notifications. A packet of
 * it is a head (bit 7 set, bit 6 clear, then the high bits of a time) and MIDI: a byte of time (bit 7 set) before each status byte, data
 * bytes after it, messages of the same status without it after a byte of time or straight after the data of the one before; SysEx may
 * go on into the next packet, which then begins with its data.
 *
 * In: the times are passed over: the bytes of MIDI are given to midi.c as events of one byte each (USB-MIDI's code 15), which it does
 * as it does a stream of bytes: running status, real time anywhere, SysEx passed over. When its row is full, what is left of a packet
 * is lost: Bluetooth has no way to make the other device wait.
 *
 * The table. The application gives its attribute server a table of the editor's service (L02035224, btstack's form: the size, the
 * flags, the handle, the UUID and the value of each attribute, until a size of 0). In the product build it gets this one: the
 * application's fifteen attributes as they are, byte for byte, so that the editor's handles stay; then the MIDI service at 16, its
 * characteristic at 17 and 18 (read, write without an answer, notify), and the characteristic's subscription at 19. Both are read and
 * written only on an encrypted link (the flags of the application's pairing characteristic at 11): a controller that reads or
 * subscribes is asked to pair, which the pedal lets happen in the minute after A and B were held. And whatever comes, MIDI is taken
 * from, and sent to, only a link that the pedal takes changes from (paired, or that showed the key), as the editor's changes are, or
 * one that was let in again as a controller (below). The two callbacks of the table do 18 and 19 here and give every other handle to
 * the application's.
 *
 * Controllers that pair each time. Many controllers do not bond: they ask to pair at every connection, and outside the minute the
 * application refuses them (it lets a device pair when none is bonded, or in the minute). So a device that subscribes on a link that
 * the pedal takes changes from, after it paired on it, is remembered by its address, the four newest, in HyperRig's record (own.c,
 * section C, written by the pedal in the turn after it learnt one). When one of them asks to pair outside the minute, the
 * application's handler is told that nobody is bonded, and lets it (hyperrig_ble_midi_pairing, a product option of
 * boundary_hooks_sm_handler). That link is for MIDI only: console_helpers_key_window says 0 for it (a product option at its start),
 * so nothing of the editor's that changes something is taken from it, and it cannot have the pedal's key without the minute; once
 * it shows the key it is an editor's link like any other. Forget phones and computers forgets the controllers too (a product option
 * of bond_records_and_prints_bond_reset).
 *
 * Kept. The application ends a link that has not shown the editor's key after 15 s (30 s when it is encrypted), and air.c one on
 * which no line of the editor came for 90 s. A link that has subscribed to MIDI stays (hyperrig_ble_midi_kept, a product option of
 * that rule in the main task, and air.c): a controller says nothing to the editor's service.
 *
 * Out: what midi.c sends over the cable goes as notifications of 18 too, when a link that is in has subscribed: a head and a byte of
 * time (milliseconds, thirteen bits), each message after a byte of time, in pieces of what the link takes (its MTU less 3). A link that
 * has just subscribed gets the whole state, as a device on the cable does.
 *
 * The advertisement has the MIDI service's UUID (hyperrig_ble_midi_service), where a controller looks for it; the editor finds the
 * pedal by its name.
 *
 * Not here: the pedal connecting to a controller as central. Written from the Specification for MIDI over Bluetooth Low Energy 1.0,
 * the Bluetooth Core Specification and btstack's form of the table. HyperRig code; no hardware test of it has been made.
 * tools/check_mini_transports.py gives it packets, reads and writes of the table, and takes its notifications. */
#include <stdint.h>

enum { PACKET = 64, TIME, STATUS };
enum { MIDI_VALUE = 18, MIDI_SUBSCRIPTION = 19, LINK = 82, MTU = 84 };
enum { SEND = 10, ROOM = 9, ROOM_WANTED = 96 };          /* the stack's commands; the room for a packet of sixteen events */
enum { EVENT_BYTES = 0x7affe7e0 };                       /* how many bytes the event of each code has, two bits each (midi.c) */
enum { CHANGES = 1260, KNOWN = 4, ADDRESS = 7 };         /* the application's count of connections, their ends and keys shown */
enum { ENCRYPTED = 59, CLOSED = 1536 };                  /* the link is encrypted; Bluetooth lets no device pair */

extern uint8_t L01c26890[];                               /* the application's state: the link's handle at LINK, its MTU at MTU */
int hyperrig_midi_events(const uint8_t *events, unsigned bytes);          /* midi_usb.h */
int console_helpers_key_window(void);                     /* whether the pedal takes changes from the link */
uint32_t console_helpers_now_ms(void);
uint32_t console_helpers_key_left(uint32_t now);          /* how long the minute for letting a device in still runs, 0 when it does not */
const uint8_t *hyperrig_own_section(unsigned letter, unsigned *length);                 /* own.c */
int hyperrig_own_section_keep(unsigned letter, const uint8_t *bytes, unsigned length);
int att_read_att_read(unsigned link, unsigned handle, unsigned offset, uint8_t *buffer, unsigned size);
int boundary_hooks_att_write(unsigned link, unsigned handle, unsigned mode, unsigned offset, const uint8_t *buffer, unsigned size);
int L0204c744(unsigned command, unsigned count, unsigned a, const void *b, unsigned c, unsigned d);     /* the stack's commands */

int hyperrig_ble_midi_received(const uint8_t *packet, unsigned length);
int hyperrig_att_read(unsigned link, unsigned handle, unsigned offset, uint8_t *buffer, unsigned size);
int hyperrig_att_write(unsigned link, unsigned handle, unsigned mode, unsigned offset, const uint8_t *buffer, unsigned size);
int hyperrig_ble_midi_listening(void);
int hyperrig_ble_midi_room(void);
unsigned hyperrig_ble_midi_send(const uint8_t *events, unsigned bytes, uint32_t ms);
unsigned hyperrig_ble_midi_pairing(const uint8_t *packet, unsigned bonded);
int hyperrig_ble_midi_only(void);
int hyperrig_ble_midi_kept(void);
void hyperrig_ble_midi_forget(void);
void hyperrig_ble_midi_read(void);
unsigned hyperrig_ble_midi_put(uint8_t *to, unsigned room);
void hyperrig_ble_midi_turn(void);

/* The service's UUID, as the advertisement and the table carry it (least significant byte first). */
const uint8_t hyperrig_ble_midi_service[16] = {
    0x00, 0xc7, 0xc4, 0x4e, 0xe3, 0x6c, 0x51, 0xa7, 0x33, 0x4b, 0xe8, 0xed, 0x5a, 0x0e, 0xb8, 0x03,
};

const uint8_t hyperrig_att_table[] = {
    /* 1 to 15: the application's table (L02035224), byte for byte: GAP, the editor's service, its pairing characteristic, GATT */
    0x0a, 0x00, 0x02, 0x00, 0x01, 0x00, 0x00, 0x28, 0x00, 0x18, 0x0d, 0x00, 0x02, 0x00, 0x02, 0x00,
    0x03, 0x28, 0x02, 0x03, 0x00, 0x00, 0x2a, 0x08, 0x00, 0x02, 0x01, 0x03, 0x00, 0x00, 0x2a, 0x18,
    0x00, 0x02, 0x00, 0x04, 0x00, 0x00, 0x28, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0, 0x93,
    0xf3, 0xa3, 0xb5, 0x01, 0x00, 0x40, 0x6e, 0x1b, 0x00, 0x02, 0x00, 0x05, 0x00, 0x03, 0x28, 0x0c,
    0x06, 0x00, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0, 0x93, 0xf3, 0xa3, 0xb5, 0x02, 0x00,
    0x40, 0x6e, 0x16, 0x00, 0x0c, 0x03, 0x06, 0x00, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0,
    0x93, 0xf3, 0xa3, 0xb5, 0x02, 0x00, 0x40, 0x6e, 0x1b, 0x00, 0x02, 0x00, 0x07, 0x00, 0x03, 0x28,
    0x10, 0x08, 0x00, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0, 0x93, 0xf3, 0xa3, 0xb5, 0x03,
    0x00, 0x40, 0x6e, 0x16, 0x00, 0x10, 0x02, 0x08, 0x00, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9,
    0xe0, 0x93, 0xf3, 0xa3, 0xb5, 0x03, 0x00, 0x40, 0x6e, 0x0a, 0x00, 0x0a, 0x01, 0x09, 0x00, 0x02,
    0x29, 0x00, 0x00, 0x1b, 0x00, 0x02, 0x00, 0x0a, 0x00, 0x03, 0x28, 0x02, 0x0b, 0x00, 0x9e, 0xca,
    0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0, 0x93, 0xf3, 0xa3, 0xb5, 0x04, 0x00, 0x40, 0x6e, 0x16, 0x00,
    0x02, 0x63, 0x0b, 0x00, 0x9e, 0xca, 0xdc, 0x24, 0x0e, 0xe5, 0xa9, 0xe0, 0x93, 0xf3, 0xa3, 0xb5,
    0x04, 0x00, 0x40, 0x6e, 0x0a, 0x00, 0x02, 0x00, 0x0c, 0x00, 0x00, 0x28, 0x01, 0x18, 0x0d, 0x00,
    0x02, 0x00, 0x0d, 0x00, 0x03, 0x28, 0x20, 0x0e, 0x00, 0x05, 0x2a, 0x0c, 0x00, 0x20, 0x00, 0x0e,
    0x00, 0x05, 0x2a, 0x01, 0x00, 0xff, 0xff, 0x0a, 0x00, 0x0a, 0x01, 0x0f, 0x00, 0x02, 0x29, 0x00,
    0x00,
    /* 16: the MIDI service */
    0x18, 0x00, 0x02, 0x00, 0x10, 0x00, 0x00, 0x28,
    0x00, 0xc7, 0xc4, 0x4e, 0xe3, 0x6c, 0x51, 0xa7, 0x33, 0x4b, 0xe8, 0xed, 0x5a, 0x0e, 0xb8, 0x03,
    /* 17: its characteristic: read, write without an answer, notify; the value at 18 */
    0x1b, 0x00, 0x02, 0x00, 0x11, 0x00, 0x03, 0x28, 0x16, 0x12, 0x00,
    0xf3, 0x6b, 0x10, 0x9d, 0x66, 0xf2, 0xa9, 0xa1, 0x12, 0x41, 0x68, 0x38, 0xdb, 0xe5, 0x72, 0x77,
    /* 18: the value: dynamic, on an encrypted link (0x6000, as 11) */
    0x16, 0x00, 0x16, 0x63, 0x12, 0x00,
    0xf3, 0x6b, 0x10, 0x9d, 0x66, 0xf2, 0xa9, 0xa1, 0x12, 0x41, 0x68, 0x38, 0xdb, 0xe5, 0x72, 0x77,
    /* 19: its subscription, on an encrypted link */
    0x0a, 0x00, 0x0a, 0x61, 0x13, 0x00, 0x02, 0x29, 0x00, 0x00,
    /* the end */
    0x00, 0x00,
};

static volatile struct {
    uint16_t link;                                        /* the link that subscribed */
    uint8_t subscribed, fresh;                            /* fresh: it has not had the whole state yet */
} ble;

/* The controllers that were let in, newest first, each an address as the stack gives it (its type, then six bytes). Read from HyperRig's
 * record and changed in the control scan's turn; the stack's task only reads them. */
static struct {
    uint8_t address[KNOWN][ADDRESS];
    uint8_t count, read, keep;                            /* keep: changed, and to be written into the record */
} known;

/* From the stack's task to the turn: the last device that asked to pair, on which link and connection, whether it is to be learnt, and
 * Forget phones and computers. And the link that was let in again as a controller, MIDI only. */
static volatile struct {
    uint32_t changes;
    uint16_t link;
    uint8_t address[ADDRESS];
    uint8_t learn, forget;
} seen;
static volatile struct {
    uint32_t changes;
    uint16_t link;
} only;

static unsigned link_now(void)
{
    return L01c26890[LINK] | L01c26890[LINK + 1] << 8;
}

/* The application counts each connection, each end of one and each showing of the key: the same count is the same link as it was. */
static uint32_t changes(void)
{
    return *(volatile uint32_t *)(L01c26890 + CHANGES);
}

/* Where an address is in the list, or -1. */
static int place_of(const volatile uint8_t *address)
{
    unsigned k, i;
    for (k = 0; k < known.count && k < KNOWN; ++k) {
        for (i = 0; i < ADDRESS && known.address[k][i] == address[i]; ++i)
            ;
        if (i == ADDRESS)
            return (int)k;
    }
    return -1;
}

/* A packet that was written to the characteristic: the bytes of MIDI that were given to midi.c. */
int hyperrig_ble_midi_received(const uint8_t *packet, unsigned length)
{
    uint8_t events[PACKET];
    unsigned k, n = 0, given = 0, state = TIME;
    if (length < 2 || (packet[0] & 0xc0) != 0x80)
        return 0;                                         /* no head: not a packet of MIDI */
    for (k = 1; k < length; ++k) {
        unsigned b = packet[k];
        if (b & 0x80 && state == TIME) {
            state = STATUS;                               /* a byte of time */
            continue;
        }
        state = TIME;                                     /* a status byte after its time, or a data byte */
        events[n] = 15;
        events[n + 1] = b;
        events[n + 2] = events[n + 3] = 0;
        n += 4;
        if (n == PACKET) {
            if (!hyperrig_midi_events(events, n))
                return given;
            given += n / 4;
            n = 0;
        }
    }
    if (n && hyperrig_midi_events(events, n))
        given += n / 4;
    return given;
}

/* The table's reads. buffer 0 asks for the length. The value answers nothing, as the specification says; the subscription its two
 * bytes. */
int hyperrig_att_read(unsigned link, unsigned handle, unsigned offset, uint8_t *buffer, unsigned size)
{
    if (handle == MIDI_VALUE)
        return 0;
    if (handle == MIDI_SUBSCRIPTION) {
        if (buffer && size >= 2 && !offset) {
            buffer[0] = ble.subscribed && ble.link == link;
            buffer[1] = 0;
        }
        return offset ? 0 : 2;
    }
    return att_read_att_read(link, handle, offset, buffer, size);
}

/* The table's writes: MIDI in from a link that is in, a subscription, and the application's own for every other handle. */
int hyperrig_att_write(unsigned link, unsigned handle, unsigned mode, unsigned offset, const uint8_t *buffer, unsigned size)
{
    if (handle == MIDI_VALUE) {
        if (link == link_now() && (console_helpers_key_window() || hyperrig_ble_midi_only()))
            hyperrig_ble_midi_received(buffer, size);
        return 0;
    }
    if (handle == MIDI_SUBSCRIPTION) {
        ble.link = (uint16_t)link;
        ble.subscribed = size >= 1 && !offset && (buffer[0] & 1);
        ble.fresh = ble.subscribed;
        if (ble.subscribed && link == link_now() && link == seen.link && changes() == seen.changes && console_helpers_key_window())
            seen.learn = 1;                               /* it paired on this link and is in: a controller to know again */
        return 0;
    }
    return boundary_hooks_att_write(link, handle, mode, offset, buffer, size);
}

/* For midi.c, once in a turn: 0 nobody listens over Bluetooth; 1 a link that is in has subscribed; 2 it has just done so, and wants
 * the whole state. A link that is gone, or another one, has no subscription. */
int hyperrig_ble_midi_listening(void)
{
    unsigned link = link_now();
    if (!link || link != ble.link) {
        ble.subscribed = ble.fresh = 0;
        return 0;
    }
    if (!ble.subscribed || !(console_helpers_key_window() || hyperrig_ble_midi_only()))
        return 0;
    if (ble.fresh) {
        ble.fresh = 0;
        return 2;
    }
    return 1;
}

/* Whether the stack has room for the notifications of a packet of events. */
int hyperrig_ble_midi_room(void)
{
    uint32_t room = 0;
    L0204c744(ROOM, 1, (unsigned)(uintptr_t)&room, 0, 0, 0);
    return room >= ROOM_WANTED;
}

/* Events of USB-MIDI as midi.c sends them over the cable, as notifications of the characteristic. The bytes that went. */
unsigned hyperrig_ble_midi_send(const uint8_t *events, unsigned bytes, uint32_t ms)
{
    uint8_t piece[64];
    unsigned mtu = L01c26890[MTU] | L01c26890[MTU + 1] << 8, most = mtu >= 24 ? mtu - 3 : 20, k, n = 0, sent = 0;
    if (most > sizeof piece)
        most = sizeof piece;
    for (k = 0; k + 4 <= bytes; k += 4) {
        unsigned code = events[k] & 15, size = EVENT_BYTES >> 2 * code & 3, i;
        if (!size)
            continue;
        if (n && n + 1 + size > most) {
            if (L0204c744(SEND, 4, MIDI_VALUE, piece, n, 0))
                return sent;
            sent += n;
            n = 0;
        }
        if (!n)
            piece[n++] = 0x80 | (ms >> 7 & 0x3f);        /* the head: the high bits of the time */
        piece[n++] = 0x80 | (ms & 0x7f);                  /* the time of the message */
        for (i = 1; i <= size; ++i)
            piece[n++] = events[k + i];
    }
    if (n && !L0204c744(SEND, 4, MIDI_VALUE, piece, n, 0))
        sent += n;
    return sent;
}

/* The stack asks whether a device may pair (SM_EVENT_JUST_WORKS_REQUEST: the event, its length, the link, the address's type, the
 * address), in the application's handler, which then goes by the count of bonded devices given back here: it lets the device pair
 * when none is bonded, or in the minute. Outside the minute a controller that is known is let pair as if none were (0), and its link
 * is for MIDI only. */
unsigned hyperrig_ble_midi_pairing(const uint8_t *packet, unsigned bonded)
{
    unsigned link = packet[2] | packet[3] << 8, i;
    seen.link = (uint16_t)link;
    seen.changes = changes();
    for (i = 0; i < ADDRESS; ++i)
        seen.address[i] = packet[4 + i];
    if (!bonded || L01c26890[CLOSED] || console_helpers_key_left(console_helpers_now_ms()) || place_of(seen.address) < 0)
        return bonded;
    only.changes = seen.changes;
    only.link = (uint16_t)link;
    return 0;
}

/* For console_helpers_key_window: 1 when the link is one that was let in again as a controller, has paired (it is encrypted), and has
 * not shown the key since. */
int hyperrig_ble_midi_only(void)
{
    unsigned link = link_now();
    return link && link == only.link && changes() == only.changes && L01c26890[ENCRYPTED];
}

/* For the application's rule in the main task and for air.c: the link has subscribed to MIDI, and is kept. */
int hyperrig_ble_midi_kept(void)
{
    unsigned link = link_now();
    return link && link == ble.link && ble.subscribed;
}

/* Forget phones and computers (bond_records_and_prints_bond_reset): the controllers too, in the next turn. */
void hyperrig_ble_midi_forget(void)
{
    only.link = 0;
    seen.forget = 1;
}

/* The controllers from HyperRig's record, the first time. */
void hyperrig_ble_midi_read(void)
{
    const uint8_t *kept;
    unsigned n, k, i;
    if (known.read)
        return;
    known.read = 1;
    kept = hyperrig_own_section('C', &n);
    known.count = 0;
    for (k = 0; kept && k < KNOWN && (k + 1) * ADDRESS <= n; ++k) {
        for (i = 0; i < ADDRESS; ++i)
            known.address[k][i] = kept[k * ADDRESS + i];
        known.count = (uint8_t)(k + 1);
    }
}

/* Section C of HyperRig's record: the controllers, newest first. */
unsigned hyperrig_ble_midi_put(uint8_t *to, unsigned room)
{
    unsigned n, i;
    hyperrig_ble_midi_read();
    n = known.count * ADDRESS;
    if (room < n)
        return 0;
    for (i = 0; i < n; ++i)
        to[i] = known.address[i / ADDRESS][i % ADDRESS];
    return n;
}

/* The device that has just subscribed goes first; the oldest goes when there are more than KNOWN. */
static void learn(const volatile uint8_t *address)
{
    int at = place_of(address);
    unsigned k, i;
    if (!at)
        return;                                           /* the newest already */
    if (at < 0) {
        at = known.count < KNOWN ? known.count : KNOWN - 1;
        known.count = (uint8_t)(at + 1);
    }
    for (k = (unsigned)at; k; --k)
        for (i = 0; i < ADDRESS; ++i)
            known.address[k][i] = known.address[k - 1][i];
    for (i = 0; i < ADDRESS; ++i)
        known.address[0][i] = address[i];
    known.keep = 1;
}

/* Once in each turn of the control scan (hyperrig.c): the controllers read the first time, one learnt, all forgotten, and written into
 * HyperRig's record when they changed. Without a record of HyperRig's in 11A yet, they go with the next GSAVE. */
void hyperrig_ble_midi_turn(void)
{
    uint8_t bytes[KNOWN * ADDRESS];
    hyperrig_ble_midi_read();
    if (seen.learn) {
        seen.learn = 0;
        learn(seen.address);
    }
    if (seen.forget) {
        seen.forget = 0;
        known.keep = known.count != 0;
        known.count = 0;
    }
    if (!known.keep)
        return;
    known.keep = 0;
    hyperrig_own_section_keep('C', bytes, hyperrig_ble_midi_put(bytes, sizeof bytes));
}
