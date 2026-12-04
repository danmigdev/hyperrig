/* The selected Bluetooth graph uses only the JEDEC-ID query. */
#include <stdint.h>

extern int storage_control_control(unsigned command, void *buffer);

int norflash_ioctl(void *device, unsigned command, uintptr_t argument)
{
    (void)device;
    if (command != 100)
        return -25;
    if (argument == 0 || (argument & (sizeof(uint32_t) - 1)) != 0)
        return -22;
    return storage_control_control(command, (void *)argument);
}
