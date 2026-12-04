/* AC79 SDK V1.2.13 WL82 power_hw.c defines both hooks without side effects.
 * The controller IR declares low_power_on with an unused integer result. */
void low_power_on(void)
{
}
void low_power_reset_osc_type(unsigned char type)
{
    (void)type;
}
