/* AC79 V1.2.13 power_init sets the default oscillator type to 2.
 * The Bluetooth controller is given that SDK default. */
#include <stdint.h>

uint8_t low_power_get_default_osc_type(void)
{
    return 2;
}
