/* AC79 cpu.a p33.c.o P33_SYSTEM_RESET, using the existing P33 service. */
extern void storage_fault_masked_register(unsigned short reg, unsigned char shift,
                                          unsigned char width, unsigned char value);
void P33_SYSTEM_RESET(void)
{
    storage_fault_masked_register(160, 4, 1, 1);
}
