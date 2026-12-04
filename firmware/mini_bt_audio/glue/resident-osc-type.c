/* The AC79 power driver osc_type field is at byte 99 of the resident
 * low-power state. The resident sleep and wake paths read the same byte. */
#include <stdint.h>

extern uint8_t L01c1fa30[];

uint8_t low_power_get_osc_type(void)
{
    return *(const volatile uint8_t *)(L01c1fa30 + 99);
}
