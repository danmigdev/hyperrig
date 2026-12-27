"""GPIO metadata only. No line request, line value access, watch or configuration.

The two ioctl numbers/layouts are the Linux GPIO uAPI shared by ARM32/AArch64.
Consumer/name strings are never emitted. Unknown chip labels are redacted.
Run through diagnose.sh as an ordinary user; no dependency outside Python stdlib.
"""
import errno
import glob
import json
import os
import re
import stat
import struct
import sys

CHIP_INFO = 0x8044B401  # _IOR(0xb4, 1, struct gpiochip_info[68])
LINE_INFO_V2 = 0xC100B405  # _IOWR(0xb4, 5, struct gpio_v2_line_info[256])
TARGETS = (17, 27)
MAX_CHIPS, MAX_LINES = 16, 256


def error_name(exc):
    # Error text may include a path/user name; only a fixed errno label is kept.
    return errno.errorcode.get(exc.errno, 'UNKNOWN_ERROR')


def read_model():
    try:
        with open('/proc/device-tree/model', 'rb') as stream:
            raw = stream.read(128).split(b'\0', 1)[0]
    except OSError as exc:
        return {'status': error_name(exc), 'is_pi3': False}
    text = raw.decode('ascii', errors='replace')
    # Product model/revision only; arbitrary DT content is not collected.
    if re.fullmatch(r'Raspberry Pi 3 Model (?:A|B)(?: Plus)? Rev [0-9.]+', text):
        return {'status': 'ok', 'is_pi3': True, 'model': text}
    return {'status': 'other_model_redacted', 'is_pi3': False}


def inspect_chip(path, ioctl):
    if not re.fullmatch(r'/dev/gpiochip[0-9]+', path):
        raise ValueError('non-canonical GPIO chip path')
    item = {'node': path.rsplit('/', 1)[1], 'line_requests': False}
    fd = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
        if not stat.S_ISCHR(os.fstat(fd).st_mode):
            item['status'] = 'not_character_device'
            return item
        chip = bytearray(68)
        ioctl(fd, CHIP_INFO, chip, True)
        label = bytes(chip[32:64]).split(b'\0', 1)[0]
        lines = struct.unpack_from('=I', chip, 64)[0]
        item.update(status='ok', line_count=lines,
                    controller='pinctrl-bcm2835' if label == b'pinctrl-bcm2835' else 'other_redacted',
                    metadata_only=True, gpio_v2='unknown', used_offsets=[], targets={})
        if not 0 < lines <= MAX_LINES:
            item['status'] = 'line_count_outside_diagnostic_limit'
            return item
        for offset in range(lines):
            info = bytearray(256)
            struct.pack_into('=I', info, 64, offset)
            try:
                ioctl(fd, LINE_INFO_V2, info, True)
            except OSError as exc:
                item.update(status='line_metadata_unavailable', gpio_v2=error_name(exc),
                            first_unread_offset=offset)
                break
            returned_offset, attrs, flags = struct.unpack_from('=IIQ', info, 64)
            if returned_offset != offset or attrs > 10:
                item['status'] = 'unexpected_line_metadata'
                break
            item['gpio_v2'] = 'supported_metadata'
            if flags & 1:
                item['used_offsets'].append(offset)
            if offset in TARGETS:
                name = bytes(info[:32]).split(b'\0', 1)[0]
                item['targets'][str(offset)] = {
                    'used': bool(flags & 1), 'input': bool(flags & 4), 'output': bool(flags & 8),
                    'name_matches_expected_or_empty': name in (b'', ('GPIO%d' % offset).encode('ascii')),
                }
        item['occupation_snapshot_atomic'] = False
        item['request_permission_or_electrical_readiness_proven'] = False
    except OSError as exc:
        item['status'] = error_name(exc)
    finally:
        if fd is not None:
            os.close(fd)
    return item


def main():
    result = {'schema': 'hyperrig-pi3-gpio-metadata-1', 'line_requests': False,
              'consumer_names_collected': False, 'serials_collected': False}
    if len(sys.argv) != 1 or not hasattr(os, 'geteuid') or os.geteuid() == 0:
        result['status'] = 'ordinary_user_without_arguments_required'
    elif not sys.platform.startswith('linux') or sys.byteorder != 'little':
        result['status'] = 'unsupported_platform'
    else:
        result['model'] = read_model()
        machine = os.uname().machine
        if not result['model']['is_pi3']:
            result['status'] = 'GPIO_not_opened_model_unconfirmed'
        elif machine not in ('armv6l', 'armv7l', 'armv8l', 'aarch64'):
            result['status'] = 'GPIO_not_opened_architecture_unconfirmed'
        else:
            import fcntl
            paths = sorted(p for p in glob.glob('/dev/gpiochip*')
                           if re.fullmatch(r'/dev/gpiochip[0-9]+', p))
            result['chips'] = [inspect_chip(p, fcntl.ioctl) for p in paths[:MAX_CHIPS]]
            result['chip_list_truncated'] = len(paths) > MAX_CHIPS
            result['status'] = 'metadata_complete' if paths else 'no_gpio_character_devices'
    print('gpio_metadata_json=' + json.dumps(result, sort_keys=True, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
