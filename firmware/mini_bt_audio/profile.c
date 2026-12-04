/* Owned minimal SDK profile selection for a single music sink plus existing BLE.
 * Names/types and SDP layout follow the pinned AC79 public bt_profile_config.c
 * and btstack/bt_profile_config.h. This is configuration, NOT controller/OS init.
 * No hands-free, HID, serial, network, emitter or vendor app-control profile is enabled.
 * Public reference/licence records are kept in the local A2DP configuration study. */
#include <stddef.h>
#include <stdint.h>

_Static_assert(sizeof(int) == 4 && sizeof(void *) == 4, "AC79 profile ABI is 32-bit");

/* The host-stack mask differs from the controller mask: CLASSIC=bit 0, LE=bit 2. */
const int config_stack_modules = (1 << 0) | (1 << 2);
const int CONFIG_BTSTACK_BIG_FLASH_ENABLE = 1; /* Retain the public SDK default. */
const int CONFIG_BTSTACK_SUPPORT_AAC = 0;
const int config_rcsp_stack_enable = 0;

uint8_t a2dp_profile_support = 1;
uint8_t acp_profile_support = 0;
uint8_t hfp_profile_support = 0;
uint8_t hfp_ag_profile_support = 0;
uint8_t spp_profile_support = 0;
uint8_t spp_up_profile_support = 0;
uint8_t hid_profile_support = 0;
uint8_t pbap_profile_support = 0;
uint8_t pan_profile_support = 0;
uint8_t hcrp_profile_support = 0;
uint8_t opp_profile_support = 0;
uint8_t bip_profile_support = 0;

const uint8_t hid_conn_depend_on_dev_company = 1;
const uint8_t sdp_get_remote_pnp_info = 0;
const uint8_t pbg_support_enable = 0;
const uint8_t adt_profile_support = 0;
const uint8_t more_hfp_cmd_support = 0;
const uint8_t a2dp_mutual_support = 0;
const uint8_t more_addr_reconnect_support = 0;
const uint8_t more_avctp_cmd_support = 0;
const uint8_t hci_inquiry_support = 0;
const uint8_t btstack_emitter_support = 0;

struct hr_bt_sdp_item {
    void *offset_item;
    uint32_t service_record_handle;
    uint8_t *service_record;
};
_Static_assert(sizeof(struct hr_bt_sdp_item) == 12, "SDK SDP item size");
_Static_assert(offsetof(struct hr_bt_sdp_item, service_record_handle) == 4, "SDK SDP handle offset");
_Static_assert(offsetof(struct hr_bt_sdp_item, service_record) == 8, "SDK SDP record offset");

/* The actual service bytes must come from the SDK, not a fabricated registry.
 * The final linker must retain .sdp_record_item and define its begin/end symbols. */
extern const uint8_t sdp_a2dp_service_data[];
const struct hr_bt_sdp_item a2dp_sdp_record_item
    __attribute__((section(".sdp_record_item"), used)) = {
        0, UINT32_C(0x00010001), (uint8_t *)sdp_a2dp_service_data
    };
