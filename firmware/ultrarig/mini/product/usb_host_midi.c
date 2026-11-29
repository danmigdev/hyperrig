/* The pedal as the USB host of a MIDI controller (a pedalboard of switches, a keyboard): what of it does not depend on the controller
 * of the port.
 *
 * A controller of the class of USB-MIDI 1.0 has a MIDI streaming interface (class 1, subclass 3) with a bulk endpoint in, on which it
 * sends events of four bytes: the cable and the code of the event, then up to three bytes of MIDI. The host finds the controller
 * (a reset of the bus, its device descriptor, an address), reads its configuration, finds that interface, chooses the configuration
 * and its setting, and then asks the endpoint in for what it has, in each turn. What comes is given to midi.c as the cable's events
 * are (hyperrig_midi_events): the cable of each is taken as the pedal's one, so a controller with several ports acts on all of them,
 * and midi.c does with them what it does with those of a computer. When the row of midi.c is full, the packet waits here and nothing
 * more is asked of the controller: it keeps what it has.
 *
 * Below this are three things that only the port's controller in host mode can do: a reset of the bus with a device on it, a control
 * transfer, and a read of a bulk endpoint. They are left to the code that drives the port as host; until there is such code they answer
 * that there is no host here, and nothing starts this: the port stays the device it always was.
 *
 * Written here from the USB 2.0 specification (chapter 9: requests and descriptors) and the USB Device Class Definition for MIDI
 * Devices 1.0. HyperRig code; no hardware test of it has been made. tools/check_mini_transports.py runs it with a simulated controller. */
#include <stdint.h>

enum { IDLE, FIND, DEVICE, ADDRESS, HEAD, WHOLE, CHOOSE, LISTEN, NOT_MIDI, GONE };
enum { ADDRESS_OF_IT = 1, TRIES = 3, AGAIN_MS = 1000, BUFFER = 320, PACKET = 64 };
enum { GET_DESCRIPTOR = 6, SET_ADDRESS = 5, SET_CONFIGURATION = 9, SET_INTERFACE = 11 };

int hyperrig_midi_events(const uint8_t *events, unsigned bytes);          /* midi_usb.h */

/* The port's controller as host (usb_host_port.c). Each answers less than zero when there is no host or no device. */
int hyperrig_usb_host_reset(void);                                        /* 1: a device is there, after a reset of the bus */
int hyperrig_usb_host_control(unsigned address, const uint8_t *setup, uint8_t *data, unsigned size);     /* bytes of the data stage */
int hyperrig_usb_host_read(unsigned address, unsigned endpoint, uint8_t *data, unsigned size);           /* bytes; 0: nothing yet */

struct usb_midi_port {
    uint8_t interface, setting, in, out;                  /* in and out: the endpoints' addresses, 0 for none */
    uint16_t in_size, out_size;
};

int hyperrig_usb_midi_find(const uint8_t *d, unsigned length, struct usb_midi_port *port);
int hyperrig_usb_midi_received(const uint8_t *data, unsigned length);
void hyperrig_usb_host_start(void);
void hyperrig_usb_host_stop(void);
int hyperrig_usb_host_turn(uint32_t ms);

static struct {
    uint8_t state, tries, configuration;
    uint32_t since;                                       /* when it gave up */
    uint16_t length, waiting;                             /* the configuration's; bytes of a packet that wait for room in midi.c */
    struct usb_midi_port port;
    uint8_t buffer[BUFFER] __attribute__((aligned(4)));
} host;

/* The first MIDI streaming interface of a configuration with a bulk or interrupt endpoint in: 1, and where it is; 0 without one. A
 * descriptor that is too short or goes past the end ends the reading. */
int hyperrig_usb_midi_find(const uint8_t *d, unsigned length, struct usb_midi_port *port)
{
    unsigned at = 0, midi = 0;
    port->interface = port->setting = port->in = port->out = 0;
    port->in_size = port->out_size = 0;
    while (at + 2 <= length) {
        unsigned n = d[at], type = d[at + 1];
        if (n < 2 || at + n > length)
            break;
        if (type == 4 && n >= 9) {                        /* an interface */
            if (port->in)
                return 1;
            midi = d[at + 5] == 1 && d[at + 6] == 3;
            if (midi) {
                port->interface = d[at + 2];
                port->setting = d[at + 3];
                port->out = 0;
                port->out_size = 0;
            }
        } else if (type == 5 && n >= 7 && midi && d[at + 3] & 2) {      /* a bulk or interrupt endpoint of it */
            unsigned address = d[at + 2], size = (d[at + 4] | d[at + 5] << 8) & 0x7ff;
            if (address & 0x80 && !port->in) {
                port->in = address;
                port->in_size = size;
            } else if (!(address & 0x80) && !port->out) {
                port->out = address;
                port->out_size = size;
            }
        }
        at += n;
    }
    return port->in != 0;
}

/* What a read of the endpoint in gave: events of four bytes, at most a packet of them. Events of nothing (code 0) are passed over, the
 * cable of the others made the pedal's one. 1 when midi.c took them, 0 when its row is full. */
int hyperrig_usb_midi_received(const uint8_t *data, unsigned length)
{
    uint8_t events[PACKET];
    unsigned k, n = 0;
    for (k = 0; k + 4 <= length && n < PACKET; k += 4) {
        if (!(data[k] & 15))
            continue;
        events[n] = data[k] & 15;
        events[n + 1] = data[k + 1];
        events[n + 2] = data[k + 2];
        events[n + 3] = data[k + 3];
        n += 4;
    }
    return !n || hyperrig_midi_events(events, n);
}

void hyperrig_usb_host_start(void)
{
    host.state = FIND;
    host.tries = 0;
    host.waiting = 0;
}

void hyperrig_usb_host_stop(void)
{
    host.state = IDLE;
}

static int request(unsigned address, unsigned type, unsigned code, unsigned value, unsigned index, unsigned length)
{
    uint8_t setup[8];
    setup[0] = type;
    setup[1] = code;
    setup[2] = value;
    setup[3] = value >> 8;
    setup[4] = index;
    setup[5] = index >> 8;
    setup[6] = length;
    setup[7] = length >> 8;
    return hyperrig_usb_host_control(address, setup, host.buffer, length);
}

/* A step that did not go: again, up to TRIES times, from the reset of the bus; then again after AGAIN_MS. */
static void again(uint32_t ms)
{
    host.state = ++host.tries < TRIES ? FIND : GONE;
    host.since = ms;
}

/* One step in each turn of the control scan, while the port is host; the state after it. */
int hyperrig_usb_host_turn(uint32_t ms)
{
    int n;
    switch (host.state) {
    case GONE:
        if (ms - host.since >= AGAIN_MS) {
            host.tries = 0;
            host.state = FIND;
        }
        break;
    case FIND:
        if (hyperrig_usb_host_reset() > 0)
            host.state = DEVICE;
        else
            again(ms);
        break;
    case DEVICE:                                          /* its device descriptor, at the address of a new device */
        n = request(0, 0x80, GET_DESCRIPTOR, 0x100, 0, 18);
        if (n >= 8 && host.buffer[1] == 1)
            host.state = ADDRESS;
        else
            again(ms);
        break;
    case ADDRESS:
        if (request(0, 0x00, SET_ADDRESS, ADDRESS_OF_IT, 0, 0) >= 0)
            host.state = HEAD;
        else
            again(ms);
        break;
    case HEAD:                                            /* the first configuration's head: how long it is */
        n = request(ADDRESS_OF_IT, 0x80, GET_DESCRIPTOR, 0x200, 0, 9);
        if (n >= 9 && host.buffer[1] == 2) {
            host.length = host.buffer[2] | host.buffer[3] << 8;
            host.length = host.length < BUFFER ? host.length : BUFFER;
            host.configuration = host.buffer[5];
            host.state = WHOLE;
        } else
            again(ms);
        break;
    case WHOLE:
        n = request(ADDRESS_OF_IT, 0x80, GET_DESCRIPTOR, 0x200, 0, host.length);
        if (n < 9)
            again(ms);
        else
            host.state = hyperrig_usb_midi_find(host.buffer, n, &host.port) ? CHOOSE : NOT_MIDI;
        break;
    case CHOOSE:
        if (request(ADDRESS_OF_IT, 0x00, SET_CONFIGURATION, host.configuration, 0, 0) < 0 ||
            (host.port.setting && request(ADDRESS_OF_IT, 0x01, SET_INTERFACE, host.port.setting, host.port.interface, 0) < 0))
            again(ms);
        else
            host.state = LISTEN;
        break;
    case LISTEN:
        if (!host.waiting) {
            unsigned size = host.port.in_size && host.port.in_size < PACKET ? host.port.in_size : PACKET;
            n = hyperrig_usb_host_read(ADDRESS_OF_IT, host.port.in & 15, host.buffer, size);
            if (n < 0) {
                host.tries = 0;
                host.state = FIND;                        /* taken out, or it stopped: found again when it is back */
                break;
            }
            host.waiting = n;
        }
        if (host.waiting && hyperrig_usb_midi_received(host.buffer, host.waiting))
            host.waiting = 0;
        break;
    default:
        break;
    }
    return host.state;
}
