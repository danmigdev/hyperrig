/* Narrow controller selections from the pinned public AC79 configuration.
 * Passive configuration only; no RF, clocks, pins, pools or controller startup.
 * Unknown LE roles, host security options and RAM policy remain unresolved. */
#include <stdint.h>

_Static_assert(sizeof(int) == 4, "Controller configuration requires 32-bit int");

/* Controller bits differ from the host stack: Classic bit 0, LE bit 1. */
const int config_btctler_modules = (1 << 0) | (1 << 1);
int config_btctler_mode = 1; /* BT_NORMAL; preserve the public writable type. */
int config_btctler_hci_standard = 0;

/* Non-emitter, non-TWS music sink policy, matching the public defaults. */
const int config_bt_function = 0;
const int config_btctler_le_tws = 0;
const int CONFIG_BTCTLER_TWS_ENABLE = 0;
const int CONFIG_BTCTLER_FAST_CONNECT_ENABLE = 0;
const int CONFIG_WIFI_DETECT_ENABLE = 0;

/* The new Classic path is a single music sink, not an emitter, voice headset
 * or laboratory RF-test interface. Keep name/passkey authentication support. */
const int CONFIG_BREDR_INQUIRY = 0;
const int CONFIG_ESCO_MUX_RX_BULK_ENABLE = 0;
const int CONFIG_LMP_MASTER_ESCO_ENABLE = 0;
const int CONFIG_LMP_NAME_REQ_ENABLE = 1;
const int CONFIG_LMP_PASSKEY_ENABLE = 1;
const int CONFIG_TEST_DUT_CODE = 0;
const int CONFIG_TEST_FCC_CODE = 0;
const int CONFIG_TEST_DUT_ONLY_BOX_CODE = 0;
const int config_btctler_dual_a2dp = 0;
unsigned char config_btctler_bredr_master = 0;

/* Preserve the verified existing encryption/DLE mask and LE buffer geometry.
 * These are not the public demo's encryption-only/27-byte defaults. */
const uint64_t config_btctler_le_features = UINT64_C(0x21);
const int config_btctler_le_hw_nums = 1;
const int config_btctler_le_rx_nums = 5;
const int config_btctler_le_acl_packet_length = 251;
const int config_btctler_le_acl_total_nums = 5;

/* The existing host initializes one 1240-byte HCI item and one 128-byte GATT
 * client item, at the matching LE-pool offsets, with a one-element pool loop. */
const int config_le_hci_connection_num = 1;
const int config_le_gatt_client_num = 1;

/* The retained product interface needs one ATT server and security-manager
 * support. Secure Connections subfeature selection is a separate open gate. */
const int config_le_gatt_server_num = 1;
const int config_le_sm_support_enable = 1;
