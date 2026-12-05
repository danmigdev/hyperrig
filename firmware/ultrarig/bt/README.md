# The application of the firmware with Bluetooth audio

The application tree of the TANK-MINI firmware that plays a phone's music over
Bluetooth (HyperRig 1.1.0 and later): `flash.s` with `flash/`, `ram.s` with
`ram/`, laid out as the [tree of the other targets](../README.md), from which it
is derived. It differs from that tree where the Bluetooth parts need room or
other placement:

- form hints are left out where a shorter form fits, and code that the MINI
  product does not reach is left out, so that the Bluetooth parts fit in flash;
- the stored captures, the I2S buffers, the settings store and the audio link
  are changed for the audio path;
- in `ram.s` the first 4,196 bytes of the BSS have their own section,
  `.bss.bredr_exchange`, which the link script places, with the radio's ACL
  buffers, in the 16-bit window that the radio's DMA reaches.

It is assembled for the MINI product only (`TARGET_MINI`, `MINI_PRODUCT`):

    python -B tools/mini_bt_app.py build/bt-app-NN

writes `flash.o` and `ram.o`. [`exports.json`](exports.json) lists the
application symbols that become global, because the Bluetooth parts or the
product code call them. The other targets (MINI v4, the G) keep assembling the
tree beside this one, which this tree does not change.

The rest is for the link of the whole firmware
(`tools/build_mini_bt_image.py`):

- `app.ld` and `append.ld`: its link scripts. They place all of the Bluetooth
  parts' code and constants behind the appended code, in flash, as the SDK's own
  layout does for a chip without SDRAM, and only their data in the RAM image
  and the BSS; the decoder's objects (`sdk/objectNNN.o`) as
  `tools/mini_sdk_objects.py` places them, the radio's buffers with
  `.bss.bredr_exchange` in its DMA window, and name the tables kept once
  (`tools/mini_bt_share.py`). A flash write runs with interrupts masked and the
  other core parked in RAM, so no code runs from flash meanwhile;
- [`imports.json`](imports.json): the application's functions and data that
  the Bluetooth parts call by their own names, each an application symbol
  (and an offset);
- `ring.c`: the ring of the split capture worker that this tree's capture code
  calls. The capture runs in tiles of `HR_TILE` frames (64), with the scratch
  that joins a ring's two ends in the cache RAM;
- `music_core.c`: the music's decoding on the second core. That core's worker
  (`flash/0201abc8_flash_helpers.s`, `ram/01c04588_capture_async.s`) calls it
  between its jobs, which it time-stamps for that, and the first core only
  passes the packets on (`firmware/mini_bt_audio/audio_owner.c`).

Required Notice: Copyright (c) 2026 Manuel Aguirre (https://polyformproject.org/licenses/noncommercial/1.0.0)
