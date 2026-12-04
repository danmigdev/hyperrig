/* AC79 SDK V1.2.13 WL82 clock.c and lib_btctrler_config.c defaults.
 * The firmware uses the SDK RF defaults; there is no calibration of its own. */
int clk_get_osc_cap(void)
{
    return 0;
}
const int config_fix_fre_enable = 0;
const int config_force_bt_pwr_tab_using_normal_level = 0;
const unsigned char rx_fre_offset_adjust_enable = 1;
