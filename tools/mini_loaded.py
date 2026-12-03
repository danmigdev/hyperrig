"""app.bin and the layout of a built MINI application as the simulator checks load them into memory. Offline."""
from __future__ import annotations

from pathlib import Path
import zlib

BASE = 0x02000120


def as_loaded(build, manifest, app):
    """app.bin and the manifest's layout as the checks load them. A product build stores its RAM image compressed
    (tools/check_mini_packed.py runs the unpacking itself): the plain image, ram-image.bin, then stands behind app.bin, where
    the layout says it is, as it stood in app.bin before."""
    layout = dict(manifest['application_layout'])
    if manifest.get('ram_pack'):
        ram = (Path(build) / 'ram-image.bin').read_bytes()
        pack = manifest['ram_pack']
        if len(ram) != layout['ram_image_size'] or len(ram) != pack['image_bytes'] or zlib.crc32(ram) != int(pack['image_crc32'], 16):
            raise ValueError('ram-image.bin does not match the packed build')
        at = (len(app) + 3) & ~3
        app = app + bytes(at - len(app)) + ram
        layout['ram_image_load'] = f'0x{BASE + at:08x}'
    return app, layout
