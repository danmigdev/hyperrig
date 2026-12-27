"""Check the Bluetooth controller settings and the BLE profile offline."""
import re
import unittest

from bt_native import BT, check_native

SOURCE = BT / 'controller_options.c'
VALUES = {
    'ESCO_FORWARD_ENABLE': 0, 'CONFIG_INQUIRY_PAGE_OFFSET_ADJUST': 0,
    'config_multilink_support_esco_enalbe': 0, 'config_btctler_le_master_multilink': 0,
    'config_btctler_le_slave_multilink': 0, 'config_btctler_single_carrier_en': 0,
    'config_vendor_le_bb': 0, 'config_btctler_role_switch_fail_disconnect': 1,
    'config_btctler_role_switch_fail_back_to_slave': 0, 'config_bredr_afh_user': 0,
    'config_btctler_le_afh_en': 0, 'config_btctler_le_slave_conn_update_winden': 2500,
    'config_btstask_auto_exit_sniff': 1, 'sniff_support_reset_anchor_point': 0,
    'ble_disable_wait_enable': 1, 'config_bt_security_vulnerability': 1,
    'config_le_sm_sub_sc_enable': 1,
}


class ControllerOptions(unittest.TestCase):
    def test_native_values_and_widths(self):
        declarations, checks = [], []
        for name, value in VALUES.items():
            kind = 'uint32_t' if name == 'config_vendor_le_bb' else 'int'
            declarations.append(f'extern const {kind} {name};')
            checks.append(f'assert(sizeof({name}) == 4 && {name} == {value});')
        harness = '#include <assert.h>\n#include <stdint.h>\n' + '\n'.join(declarations)
        harness += '\nint main(void) {\n' + '\n'.join(checks) + '\nreturn 0;\n}\n'
        check_native(self, harness, [SOURCE])

    def test_no_hidden_board_storage_or_update_policy(self):
        text = SOURCE.read_text(encoding='utf-8')
        names = re.findall(r'^const (?:int|uint32_t) ([A-Za-z0-9_]+)\s*=', text, re.M)
        self.assertEqual(set(names), set(VALUES))
        self.assertEqual(len(names), len(VALUES))
        self.assertNotRegex(text, r'(?m)^\s*(?:int|void)\s+\w+\s*\(', 'Configuration must not supply fake runtime services')

    def test_security_and_existing_profile_policy(self):
        self.assertEqual(VALUES['config_bt_security_vulnerability'], 1)
        self.assertEqual(VALUES['config_le_sm_sub_sc_enable'], 1)
        profile = (SOURCE.parent / 'ble_profile.c').read_text(encoding='utf-8')
        self.assertIn('sm_set_io_capabilities(3);', profile)
        self.assertIn('sm_set_authentication_requirements(1);', profile)
        self.assertIn('sm_set_encryption_key_size_range(7, 16);', profile)


if __name__ == '__main__':
    unittest.main()
