/* The USB port as a sound card: the pedal's output goes to the computer as a USB Audio 1.0 input of two channels, 16 bits, 48 kHz,
 * beside the serial port of the editor and the MIDI port, so that a computer or a phone records it; and what the computer plays comes
 * into the pedal's output, mixed with its sound (step 2), as an audio interface's playback: the recording stays the pedal's alone.
 *
 * Descriptors of HyperRig's own (USB Audio 1.0: an interface association of three interfaces; an audio control interface with a
 * microphone into USB streaming, and USB streaming into a speaker; a streaming interface for each, with a setting of no endpoint and
 * one of an isochronous endpoint, IN asynchronous for the recording, OUT adaptive for the playback), put into the application's list
 * of functions after the serial port and MIDI, as midi_usb.h does it. Endpoint 3 is free in both directions: the serial port has 2,
 * MIDI 1.
 *
 * The playback: the endpoint's interrupt takes each packet of the computer (48 frames a millisecond by its clock) into a ring of its
 * own; at the end of each block, after the recording's copy, the audio task's call converts from the ring at the pedal's rate, by
 * linear interpolation, with a step of 48,000 / 48,077 corrected by how full the ring is, as a mean of some 256 blocks (so that it
 * stays near TARGET frames, 8 ms, and the pitch does not follow the beat of the computer's milliseconds against the blocks),
 * and adds it to the block, saturated; a pedal in mono gets the two channels in its one. It waits until the ring has TARGET frames,
 * and starts again so when it runs dry or over (counted). The endpoint's RXCSR is of sixteen bits as its TXCSR: isochronous is kept
 * in every write.
 *
 * The sound: the audio task, at the end of each block (L01c02b5a, where it moves its counter of blocks), calls hyperrig_uac_block,
 * which copies the block of the output ring that was just made (24 bits in 32, one channel or two) into a ring of its own, as 16 bits
 * and two channels (eight blocks, 4 KB). The endpoint's interrupt, once a millisecond, sends from there 48 or 49 frames, 48.077 a
 * millisecond on the mean: the pedal makes 48,077 samples a second, and the endpoint is asynchronous, so the computer follows the
 * pedal's clock. It reads LEAD frames (three blocks, 8 ms) behind what was made, as a mean: the lead goes up and down by half a block
 * as blocks come, by a block when the audio task is a block late. When the two clocks drift apart so that the mean is DRIFT frames off, a packet has a frame more or one less; when
 * the lead is outside the ring, it starts again there (counted). Nothing of this runs while no computer has chosen the streaming
 * setting.
 *
 * The port is the editor's and the update's way, so: off at first, and without the setting nothing of this is in the descriptors;
 * turned on from the console it is a trial, as MIDI's is (midi_usb.h): the link is restarted with it, and when the editor has not
 * come back over it within TRIAL_MS, the link is restarted without it and it is off again; a computer that does not take the
 * description within REFUSED_MS gets the link without it, until the cable was out.
 *
 * The endpoint's TXCSR is of sixteen bits, as the public SDK has it (include_lib/driver/device/usb/usb_phy.h): TxPktRdy is bit 0, the
 * direction in (TXCSRP_DIR) bit 13 and isochronous (TXCSRP_ISOCHRONOUS) bit 14, the high byte being TX_CSR2. usb_write_txcsr writes
 * all of it: each packet is made ready with the direction and isochronous as well, or the endpoint stops being isochronous after the
 * first packet (so the first trial on a pedal: Windows saw the microphone, and three packets went in all).
 * Seen on the pedal: endpoint 3 is switched on by the bit 22 of CON0 (as endpoint 1 by the bit 20), and takes both directions at once.
 *
 * UAC: the state; UAC on, UAC off: the trial, and off. The answer is UAC <port 0 off, 1 waiting, 2 on, 3 refused, 4 not turned on for this start (HRFEAT, features.c)> <streaming> <packets>
 * <frames> <starts again> <empty> <playing> <packets heard> <frames heard> <starts of the playback>. HyperRig code; the names of the application are those of firmware/ultrarig. No hardware test of
 * this code has been made. */
#include <stdint.h>

#define SOUND __attribute__((section(".ram_text")))

enum { USB = 0, EP = 3, IN = 0x80, ISO_ASYNC = 0x05, FRAME = 4, MOST = 50, PACKET = MOST * FRAME };
enum { OUT_EP = 3, ISO_ADAPTIVE = 0x09, OUT_MOST = 49, OUT_PACKET = OUT_MOST * FRAME };
enum { RX_MAXP = 19, RX_CSR1 = 20, RX_COUNT1 = 22, RX_COUNT2 = 23, RX_READY = 1, KEEP_RX = 0x9b, FLUSH_RX = 0x10, RX_ISO = 0x40 };
enum { HEARD = 1024, TARGET = 384, STEP = 65431, STEP_SPAN = 400, MEAN = 8, PLAY_COST = 2600 };    /* STEP: 48,000 / 48,077 of 2^16 */
_Static_assert((HEARD & (HEARD - 1)) == 0, "the playback's ring of a power of two");
enum { RATE = 48000, PEDAL_RATE = 48077, BLOCK = 128, RING_BLOCKS = 8, RING = RING_BLOCKS * BLOCK };
enum { LEAD = 384, DRIFT = 96, LOW = MOST, HIGH = RING - 2 * MOST };
_Static_assert((RING & (RING - 1)) == 0, "a ring of a power of two: its place stays right when the count of frames wraps");
enum { S_PRESENT = 1, S_CONFIGURED = 3, S_FUNCTIONS = 3376, S_WRITER = 540, S_TWO = 580, SLOTS = 8 };
enum { TX_CSR2 = 18, CSR2_ISO = 0x40, CSR2_MODE = 0x20, READY = 1, ACKNOWLEDGE = 0, STALL = 3 };
enum { TXCSR_SEND = READY | (CSR2_ISO | CSR2_MODE) << 8 };          /* TxPktRdy, with the direction in and isochronous kept */
enum { TRIAL_MS = 45000, REFUSED_MS = 15000, OUT_MS = 3000, ANSWER_TURNS = 20 };
enum { PORT_OFF, PORT_WAITING, PORT_ON, PORT_REFUSED, PORT_NO_MEMORY };       /* the last: USB audio is not turned on for this start */
#define CON0 (*(volatile uint32_t *)0x11800)
#define EP3_COUNT (*(volatile uint32_t *)0x11814)
#define EP3_OFF (1u << 22)

extern uint8_t L01c26890[];
extern int32_t L01c224a8[], L01c22ca8[];                  /* the output ring: four blocks of 128, left and right, 24 bits in 32 */
extern volatile uint32_t L01c1fc4c[2];
extern void storage_coordination_irq_enter(void);
extern void storage_coordination_irq_leave(void);
extern void L02005cb8(unsigned endpoint);                 /* usb_write_index */
extern void L02001ac0(unsigned reg, unsigned value);      /* musb_write */
extern void L02006af8(unsigned usb, unsigned endpoint, unsigned value);       /* usb_write_txcsr */
extern unsigned L02001b94(unsigned reg);                  /* musb_read */
extern void L02005d1c(unsigned usb, unsigned endpoint, unsigned value);       /* usb_write_rxcsr */
extern void sdk_usb_set_dma_taddr(unsigned usb, unsigned endpoint, const void *buffer);
extern void phase3_p4_usb_g_ep_config(unsigned usb, unsigned endpoint, unsigned interrupt, void *buffer);
extern void L0201c442(unsigned usb, unsigned endpoint, void (*handler)(void));
extern unsigned L0201c202(unsigned usb, unsigned interface, unsigned (*hook)(uint8_t *device, const uint8_t *request));
extern unsigned L0201c220(unsigned usb, unsigned interface, void (*hook)(void));
extern void L0201ba8a(uint8_t *device, const uint8_t *request, const void *data, unsigned size);      /* usb_set_data_payload */
extern void phase3_p4_usb_set_setup_phase(uint8_t *device, unsigned phase);
extern int phase3_p4_cdc_ready(void);
extern int link_and_print_link_pause(void);
extern void link_and_print_link_resume(int paused);
extern void bond_records_and_prints_print_b(const char *format, ...);

void hyperrig_uac_functions(void);
unsigned hyperrig_uac_describe(unsigned usb, uint8_t *to, unsigned *interface);
void hyperrig_uac_block(void);
void hyperrig_uac_sent(void);
void hyperrig_uac_heard(void);
void hyperrig_uac_turn(uint32_t now);
int hyperrig_uac_console(const char *rest);
uint32_t hyperrig_uac_cost(void);

/* The descriptors; the interface numbers are put in when they are written. */
enum { AT_IAD = 2, AT_CONTROL = 10, AT_COLLECTION = 25, AT_STREAM0 = 71, AT_STREAM1 = 80, AT_PLAY0 = 123, AT_PLAY1 = 132, CONTROL_BYTES = 52 };
static const uint8_t function[] = {
    8, 11, 0, 3, 1, 1, 0, 0,                                      /* three interfaces that belong together: audio */
    9, 4, 0, 0, 0, 1, 1, 0, 0,                                    /* audio control, no endpoint */
    10, 0x24, 1, 0x00, 0x01, CONTROL_BYTES, 0, 2, 0, 0,           /* header 1.0, two streaming interfaces */
    12, 0x24, 2, 1, 0x01, 0x02, 0, 2, 0x03, 0x00, 0, 0,           /* input terminal 1: a microphone, two channels, left and right */
    9, 0x24, 3, 2, 0x01, 0x01, 0, 1, 0,                           /* output terminal 2: USB streaming, from 1 */
    12, 0x24, 2, 3, 0x01, 0x01, 0, 2, 0x03, 0x00, 0, 0,           /* input terminal 3: USB streaming, two channels */
    9, 0x24, 3, 4, 0x01, 0x03, 0, 3, 0,                           /* output terminal 4: a speaker, from 3 */
    9, 4, 0, 0, 0, 1, 2, 0, 0,                                    /* the recording, setting 0: nothing */
    9, 4, 0, 1, 1, 1, 2, 0, 0,                                    /* the recording, setting 1: one endpoint */
    7, 0x24, 1, 2, 1, 0x01, 0x00,                                 /* from terminal 2, a frame late, PCM */
    11, 0x24, 2, 1, 2, 2, 16, 1, RATE & 0xff, RATE >> 8 & 0xff, RATE >> 16,       /* type I: two channels of two bytes, 16 bits, 48 kHz */
    9, 5, IN | EP, ISO_ASYNC, PACKET & 0xff, PACKET >> 8, 1, 0, 0,                /* isochronous, asynchronous, every frame */
    7, 0x25, 1, 0, 0, 0, 0,                                       /* no controls */
    9, 4, 0, 0, 0, 1, 2, 0, 0,                                    /* the playback, setting 0: nothing */
    9, 4, 0, 1, 1, 1, 2, 0, 0,                                    /* the playback, setting 1: one endpoint */
    7, 0x24, 1, 3, 1, 0x01, 0x00,                                 /* into terminal 3, a frame late, PCM */
    11, 0x24, 2, 1, 2, 2, 16, 1, RATE & 0xff, RATE >> 8 & 0xff, RATE >> 16,       /* type I: two channels of two bytes, 16 bits, 48 kHz */
    9, 5, OUT_EP, ISO_ADAPTIVE, OUT_PACKET & 0xff, OUT_PACKET >> 8, 1, 0, 0,     /* isochronous, adaptive, every frame */
    7, 0x25, 1, 0, 0, 0, 0                                        /* no controls */
};
_Static_assert(sizeof function == 173, "the function's descriptors");
_Static_assert(CONTROL_BYTES == 10 + 12 + 9 + 12 + 9 && AT_CONTROL == 8 + 2 && AT_COLLECTION == 8 + 9 + 8
               && AT_STREAM0 == 8 + 9 + CONTROL_BYTES + 2 && AT_STREAM1 == AT_STREAM0 + 9
               && AT_PLAY0 == AT_STREAM0 + 9 + 9 + 7 + 11 + 9 + 7 && AT_PLAY1 == AT_PLAY0 + 9, "the places of the interface numbers");

/* The rings and the endpoints' buffers are taken from the heap once, at the pedal's start, when USB audio is turned on for it
 * (features.c): a pedal that does not use it keeps their 10.4 KB for the sound. Without them the function is not offered. */
static uint32_t *ring;                                    /* RING frames: left in the low half, right in the high */
static uint8_t *packet;                                   /* PACKET + 4 bytes */
static uint32_t *heard;                                   /* HEARD of the computer's frames, as ring's */
/* The playback endpoint's buffer. The controller takes the computer's packets into two places of it in turn: the buffer itself, and
 * a place further on (seen on the pedal: with a buffer of 200 bytes, every other packet went over the ring that followed it; with
 * 404 bytes, past them). The pedal finds the second place where a packet first comes in that is not in the first. The buffer is
 * marked all through before the endpoint starts; a place read is marked again in its first two words, and the place not marked is
 * the new packet, so a packet out of step or lost is followed. */
enum { AREA = 2048, MARK = 0x5aa5a55a, PAST_FIRST = (OUT_PACKET + 7) / 8 * 8 / 4 };
static uint32_t *inbox;                                   /* AREA / 4 words */

static volatile struct {
    uint32_t made;                                        /* frames put into the ring */
    uint32_t read;                                        /* frames sent */
    uint32_t share;                                       /* thousandths of a frame owed */
    int32_t mean;                                         /* of the lead, a sixteenth of a frame */
    uint32_t packets, frames, starts, empty;
    uint8_t streaming, first;
} run;

static volatile struct {
    uint32_t came, used;                                  /* frames put into heard, frames taken from it */
    uint32_t frac;                                        /* where between used and used + 1, of 2^16 */
    int32_t mean;                                         /* of how full heard is, of 2^-MEAN frames */
    uint32_t packets, frames, starts;
    uint16_t second;                                      /* the second place in inbox, in words; 0 while not found */
    uint8_t on, primed, half;                             /* half: the place where the next packet should come, 0 or 1 */
} play;

static struct {
    uint32_t since, gone;
    volatile uint8_t offered, fresh, described;
    uint8_t wanted, refused, trial, restart, taken, interface;
} port;

static void (*const volatile interrupts_off)(void) = storage_coordination_irq_enter;
static void (*const volatile interrupts_back)(void) = storage_coordination_irq_leave;

static __attribute__((noinline)) void enter_at(unsigned endpoint)
{
    uint32_t core;
    interrupts_off();
    __asm__ volatile("%0 = cnum" : "=r"(core));
    if (!L01c1fc4c[core]++)
        __asm__ volatile("lockset" ::: "memory");
    __asm__ volatile("csync" ::: "memory");
    L02005cb8(endpoint);
}

static void enter(void)
{
    enter_at(EP);
}

static __attribute__((noinline)) void leave(void)
{
    uint32_t core;
    __asm__ volatile("csync" ::: "memory");
    __asm__ volatile("%0 = cnum" : "=r"(core));
    if (!--L01c1fc4c[core])
        __asm__ volatile("lockclr" ::: "memory");
    interrupts_back();
}

/* --- the sound --- */

static inline __attribute__((always_inline)) uint32_t sixteen(int32_t v)
{
    return (uint32_t)((v << 8) >> 16) & 0xffff;           /* the top 16 of the 24 bits */
}

static inline __attribute__((always_inline)) int32_t full_scale(int32_t v)
{
    return v > 0x7fffff ? 0x7fffff : v < -0x800000 ? -0x800000 : v;
}

/* The computer's frames into the block, at the pedal's rate. */
SOUND static void mix(int32_t *left, int32_t *right, unsigned two)
{
    uint32_t used = play.used, frac = play.frac;
    int32_t fill = (int32_t)(play.came - used), mean = play.mean, step;
    unsigned i;
    if (!play.primed) {
        if (fill < TARGET)
            return;                                       /* silence until the ring is half there */
        used = play.came - TARGET;
        frac = 0;
        mean = TARGET << MEAN;
        play.primed = 1;
        ++play.starts;
    } else if (fill < 2 || fill > HEARD - 2 * OUT_MOST) {
        play.primed = 0;                                  /* dry, or over: again from the middle when there is enough */
        return;
    }
    mean += (int32_t)(play.came - used) - (mean >> MEAN);
    step = STEP + ((mean >> MEAN) - TARGET);
    if (step > STEP + STEP_SPAN)
        step = STEP + STEP_SPAN;
    else if (step < STEP - STEP_SPAN)
        step = STEP - STEP_SPAN;
    for (i = 0; i < BLOCK; ++i) {
        uint32_t a = heard[used & (HEARD - 1)], b = heard[(used + 1) & (HEARD - 1)];
        int32_t al = (int16_t)a, ar = (int16_t)(a >> 16), bl = (int16_t)b, br = (int16_t)(b >> 16), half = (int32_t)(frac >> 1);
        int32_t l = al + (((bl - al) * half) >> 15), r = ar + (((br - ar) * half) >> 15);
        if (two) {
            left[i] = full_scale(left[i] + (l << 8));
            right[i] = full_scale(right[i] + (r << 8));
        } else
            left[i] = full_scale(left[i] + ((l + r) << 7));
        frac += (uint32_t)step;
        used += frac >> 16;
        frac &= 0xffff;
    }
    play.used = used;
    play.frac = frac;
    play.mean = mean;
}

/* From the audio task, at the end of each block: the block just made, into the recording's ring; then the computer's playback into
 * the block. */
SOUND void hyperrig_uac_block(void)
{
    unsigned slot, i, two, at;
    int32_t *left, *right;
    if (!run.streaming && !play.on)
        return;
    slot = *(volatile uint32_t *)(L01c26890 + S_WRITER) & 3;
    two = L01c26890[S_TWO + slot];
    left = L01c224a8 + BLOCK * slot;
    right = two ? L01c22ca8 + BLOCK * slot : left;
    if (run.streaming) {
        at = run.made & (RING - 1);
        for (i = 0; i < BLOCK; ++i)
            ring[at + i] = sixteen(left[i]) | sixteen(right[i]) << 16;
        __asm__ volatile("csync" ::: "memory");
        run.made += BLOCK;
    }
    if (play.on)
        mix(left, right, two);
}

/* The next packet, into the endpoint: 48 or 49 frames as the pedal's rate gives them, one more or less when the clocks drift apart;
 * silence until two blocks and a packet were made. */
static void send(void)
{
    uint32_t *to = (uint32_t *)packet;
    unsigned n, i;
    run.share += PEDAL_RATE % 1000;
    n = PEDAL_RATE / 1000 + (run.share >= 1000);
    if (run.share >= 1000)
        run.share -= 1000;
    if (run.made < LEAD + MOST) {
        for (i = 0; i < n; ++i)
            to[i] = 0;
        run.first = 1;
        ++run.empty;
    } else {
        int32_t lead = (int32_t)(run.made - run.read);
        if (run.first || lead < LOW || lead > HIGH) {
            run.first = 0;
            run.read = run.made - LEAD;                   /* the first, or outside the ring: start again behind what was made */
            run.mean = LEAD << 4;
            ++run.starts;
        } else {
            run.mean += lead - (run.mean >> 4);
            if (run.mean >> 4 > LEAD + DRIFT)
                ++n, run.mean -= 1 << 4;
            else if (run.mean >> 4 < LEAD - DRIFT)
                --n, run.mean += 1 << 4;
        }
        for (i = 0; i < n; ++i)
            to[i] = ring[(run.read + i) & (RING - 1)];
        run.read += n;
    }
    ++run.packets;
    run.frames += n;
    enter();
    sdk_usb_set_dma_taddr(USB, EP, packet);
    EP3_COUNT = n * FRAME;
    __asm__ volatile("csync" ::: "memory");
    L02006af8(USB, EP, TXCSR_SEND);
    leave();
}

/* The endpoint's interrupt: the packet before has gone. */
void hyperrig_uac_sent(void)
{
    if (run.streaming)
        send();
}

static int marked(const volatile uint32_t *place)
{
    return place[0] == MARK && place[1] == MARK;
}

static volatile uint32_t *place(unsigned h)
{
    return inbox + (h ? play.second : 0);
}

/* Where the controller put a packet that is not in the first place: the first word not marked past the first place's packet, with
 * room for a packet after it (0: none). */
static unsigned second_place(void)
{
    unsigned i;
    for (i = PAST_FIRST; i + OUT_MOST <= AREA / 4; ++i)
        if (inbox[i] != MARK)
            return i;
    return 0;
}

/* The playback endpoint's interrupt: a packet of the computer, from the place it came into, into heard; the endpoint kept
 * isochronous. */
void hyperrig_uac_heard(void)
{
    unsigned csr, n, i, at, h;
    volatile uint32_t *got;
    enter_at(OUT_EP);
    csr = L02001b94(RX_CSR1);
    if (csr & RX_READY) {
        n = (L02001b94(RX_COUNT1) | L02001b94(RX_COUNT2) << 8) / FRAME;
        if (n > OUT_MOST)
            n = OUT_MOST;
        __asm__ volatile("ssync" ::: "memory");
        if (!play.second && marked(inbox))
            play.second = (uint16_t)second_place();
        h = play.second ? play.half : 0;                  /* the place after the one read last */
        if (play.second && marked(place(h)) && !marked(place(h ^ 1)))
            h ^= 1;                                       /* out of step: the controller went on in the other */
        got = place(h);
        if (!n || marked(got))
            n = 0;                                        /* nothing new in either */
        at = play.came;
        for (i = 0; i < n; ++i)
            heard[(at + i) & (HEARD - 1)] = got[i];
        if (n) {
            got[0] = got[1] = MARK;
            play.half = h ^ 1;
        }
        __asm__ volatile("csync" ::: "memory");
        play.came = at + n;
        ++play.packets;
        play.frames += n;
        L02005d1c(USB, OUT_EP, (csr & KEEP_RX) | FLUSH_RX | RX_ISO << 8);
    }
    leave();
}

/* The ticks the audio task's copy and mix take, for the room for blocks: counted while a computer records, and while it plays. */
uint32_t hyperrig_uac_cost(void)
{
    return (run.streaming ? 400 : 0) + (play.on ? PLAY_COST : 0);
}

/* --- the descriptors and the requests, in the interrupt --- */

static void start(void)
{
    run.read = run.made;
    run.share = 0;
    run.first = 1;
    phase3_p4_usb_g_ep_config(USB, IN | EP, 1, packet);
    enter();
    L02001ac0(TX_CSR2, CSR2_ISO | CSR2_MODE);
    leave();
    CON0 &= ~EP3_OFF;
    L0201c442(USB, IN | EP, hyperrig_uac_sent);
    run.streaming = 1;
    send();
}

static void start_play(void)
{
    unsigned i;
    play.came = play.used = play.frac = 0;
    play.mean = TARGET << MEAN;
    play.primed = 0;
    play.half = 0;
    play.second = 0;
    for (i = 0; i < AREA / 4; ++i)
        inbox[i] = MARK;
    phase3_p4_usb_g_ep_config(USB, OUT_EP, 1, inbox);
    enter_at(OUT_EP);
    L02001ac0(RX_MAXP, (OUT_PACKET + 7) / 8);             /* MUSB_RXMAXP, in eights */
    L02005d1c(USB, OUT_EP, RX_ISO << 8);                  /* isochronous */
    leave();
    L0201c442(USB, OUT_EP, hyperrig_uac_heard);
    play.on = 1;
}

static void bus_reset(void)
{
    run.streaming = 0;
    play.on = 0;
}

static unsigned asked(uint8_t *device, const uint8_t *request)
{
    unsigned stream = request[4] == port.interface + 1, playing = request[4] == port.interface + 2;
    if (request[0] == 0x81 && request[1] == 10) {             /* which setting */
        uint8_t now = (stream && run.streaming) || (playing && play.on);
        L0201ba8a(device, request, &now, 1);
    } else if (request[0] == 0x81 && request[1] == 0) {       /* the state */
        static const uint8_t zero[2];
        L0201ba8a(device, request, zero, 2);
    } else if (request[0] == 0x01 && request[1] == 11 && (!request[2] || ((stream || playing) && request[2] == 1))) {
        phase3_p4_usb_set_setup_phase(device, ACKNOWLEDGE);
        if (stream && request[2])
            start();
        else if (stream)
            run.streaming = 0;
        else if (playing && request[2])
            start_play();
        else if (playing)
            play.on = 0;
    } else
        phase3_p4_usb_set_setup_phase(device, STALL);
    return 0;
}

/* Writes the function's descriptors as the application's list asks: their length, and the first free interface moved on. */
unsigned hyperrig_uac_describe(unsigned usb, uint8_t *to, unsigned *interface)
{
    unsigned i, first = *interface;
    for (i = 0; i < sizeof function; ++i)
        to[i] = function[i];
    to[AT_IAD] = first;
    to[AT_CONTROL] = first;
    to[AT_COLLECTION] = first + 1;
    to[AT_COLLECTION + 1] = first + 2;
    to[AT_STREAM0] = to[AT_STREAM1] = first + 1;
    to[AT_PLAY0] = to[AT_PLAY1] = first + 2;
    port.interface = first;
    L0201c202(usb, first, asked);
    L0201c202(usb, first + 1, asked);
    L0201c202(usb, first + 2, asked);
    L0201c220(usb, first, bus_reset);
    run.streaming = 0;
    play.on = 0;
    *interface += 3;
    port.described = port.described << 1 | 1;
    return sizeof function;
}

/* At the pedal's start, when USB audio is turned on for it (features.c): the memory of the rings and of the endpoints' buffers, and
 * the wish for the port, which is then offered as soon as the USB device starts. 1 when the memory is there. */
extern void *L0203c15c(uint32_t bytes);                   /* gives memory, or 0 */
int hyperrig_uac_memory(void)
{
    uint32_t *memory;
    if (ring)
        return 1;
    memory = L0203c15c((RING + HEARD) * 4 + AREA + (PACKET + 4 + 3) / 4 * 4);
    if (!memory)
        return 0;
    heard = memory;
    inbox = heard + HEARD;
    packet = (uint8_t *)(inbox + AREA / 4);
    ring = (uint32_t *)(packet + (PACKET + 4 + 3) / 4 * 4);
    port.wanted = 1;
    return 1;
}

/* The USB device starts: after the serial port and MIDI, the microphone, when it is wanted (from midi_usb.h). */
void hyperrig_uac_functions(void)
{
    unsigned k;
    void **list = (void **)(L01c26890 + S_FUNCTIONS);
    port.offered = port.wanted && !port.refused && ring;
    port.described = 0;
    port.fresh = 1;
    run.streaming = 0;
    play.on = 0;
    if (!port.offered)
        return;
    for (k = 1; k < SLOTS && list[k]; ++k)
        ;
    if (k < SLOTS)
        list[k] = (void *)hyperrig_uac_describe;
}

/* --- the trial, as MIDI's --- */

static void port_ask(unsigned wanted)
{
    if (!ring)                                            /* not turned on for this start: nothing to offer */
        return;
    port.refused = 0;
    port.wanted = wanted;
    port.trial = wanted > port.offered;
    port.restart = wanted != port.offered ? ANSWER_TURNS : 0;
}

static unsigned state(void)
{
    return !ring ? PORT_NO_MEMORY : port.refused ? PORT_REFUSED : !port.offered ? PORT_OFF : L01c26890[S_CONFIGURED] ? PORT_ON : PORT_WAITING;
}

/* Once in each turn of the control scan, in the main task. */
void hyperrig_uac_turn(uint32_t now)
{
    unsigned configured = L01c26890[S_CONFIGURED];
    if (port.fresh) {
        port.fresh = port.taken = 0;
        port.since = now;
    }
    if (L01c26890[S_PRESENT])
        port.gone = now;
    else {
        port.since = now;
        if (now - port.gone >= OUT_MS)
            port.refused = 0;
    }
    if (port.restart) {
        if (--port.restart)
            return;
    } else {
        if (!port.offered)
            return;
        port.taken |= configured;
        if (configured && phase3_p4_cdc_ready())
            port.trial = 0;                               /* the editor is there, over the link that has it */
        if (now - port.since < (port.trial ? TRIAL_MS : REFUSED_MS) || (!port.trial && (port.taken || port.described < 2)))
            return;
        port.refused = 1;
        if (port.trial)
            port.trial = port.wanted = 0;
    }
    link_and_print_link_resume(link_and_print_link_pause());
}

int hyperrig_uac_console(const char *rest)
{
    if (rest[0] == 'o' && rest[1] == 'n' && !rest[2])
        port_ask(1);
    else if (rest[0] == 'o' && rest[1] == 'f' && rest[2] == 'f' && !rest[3])
        port_ask(0);
    bond_records_and_prints_print_b("UAC %d %d %d %d %d %d %d %d %d %d\n", state(), run.streaming, (int)run.packets, (int)run.frames,
                                    (int)run.starts, (int)run.empty, play.on, (int)play.packets, (int)play.frames, (int)play.starts);
    return 1;
}
