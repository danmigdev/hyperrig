/* The port's controller as the USB host: a reset of the bus with a device on it, a control transfer, a read of a bulk endpoint, for
 * usb_host_midi.c. Not written yet: the controller in host mode, its power to the device, and when the port changes from device to host
 * are open (docs/MINI_MIDI_TRANSPORTS.md). Until they are, these answer that there is no host here, and nothing starts the host.
 * HyperRig code. */
#include <stdint.h>

int hyperrig_usb_host_reset(void);
int hyperrig_usb_host_control(unsigned address, const uint8_t *setup, uint8_t *data, unsigned size);
int hyperrig_usb_host_read(unsigned address, unsigned endpoint, uint8_t *data, unsigned size);

int hyperrig_usb_host_reset(void)
{
    return -1;
}

int hyperrig_usb_host_control(unsigned address, const uint8_t *setup, uint8_t *data, unsigned size)
{
    (void)address, (void)setup, (void)data, (void)size;
    return -1;
}

int hyperrig_usb_host_read(unsigned address, unsigned endpoint, uint8_t *data, unsigned size)
{
    (void)address, (void)endpoint, (void)data, (void)size;
    return -1;
}
