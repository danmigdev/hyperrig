/* Explicit single-sink/peripheral options for the pinned public AC79 controller.
 * These are product selections, not recovered historical configuration values.
 * No board clock, RF calibration, storage backend or runtime service is supplied. */
#include <stdint.h>

_Static_assert(sizeof(int) == 4, "Controller option width");

/* No voice forwarding, alternate radio test mode, or additional LE links. */
const int ESCO_FORWARD_ENABLE = 0;
const int CONFIG_INQUIRY_PAGE_OFFSET_ADJUST = 0;
const int config_multilink_support_esco_enalbe = 0;
const int config_btctler_le_master_multilink = 0;
const int config_btctler_le_slave_multilink = 0;
const int config_btctler_single_carrier_en = 0;
const uint32_t config_vendor_le_bb = 0;

/* Public normal-controller defaults, with caller-owned single-connection policy. */
const int config_btctler_role_switch_fail_disconnect = 1;
const int config_btctler_role_switch_fail_back_to_slave = 0;
const int config_bredr_afh_user = 0;
const int config_btctler_le_afh_en = 0;
const int config_btctler_le_slave_conn_update_winden = 2500;
const int config_btstask_auto_exit_sniff = 1;
const int sniff_support_reset_anchor_point = 0;
const int ble_disable_wait_enable = 1;

/* Despite its name, zero bypasses lmp_cmd_is_match_size. Keep its checks on. */
const int config_bt_security_vulnerability = 1;

/* Keep Secure Connections implementation available. Existing profile auth_req
 * remains 0x01; this does not force SC/MITM or change the pairing-window policy. */
const int config_le_sm_sub_sc_enable = 1;
