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

Required Notice: Copyright (c) 2026 Manuel Aguirre (https://polyformproject.org/licenses/noncommercial/1.0.0)
