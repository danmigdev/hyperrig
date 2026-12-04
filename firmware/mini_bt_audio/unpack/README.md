# The start-up's LZMA decoder

The firmware with Bluetooth audio stores its RAM image as LZMA (method 4 of the
head that `mini/product/unpack.c` reads; `tools/mini_bt_pack.py` makes the
stream). This is the decoder the start-up runs from the flash, in place of
`mini/product/unpack.c`, before anything of the RAM image is used:

- `boot-decoder.c`, `LzmaDec.h`, `7zTypes.h`, `Compiler.h`, `Precomp.h`: the LZMA
  decoder of the LZMA SDK 25.01 by Igor Pavlov (https://www.7-zip.org/sdk.html),
  public domain, changed for HyperRig. `boot-decoder.c` is `LzmaDec.c` up to
  `LzmaDec_DecodeToBuf`, which the start-up does not use. The changes: the
  dictionary is the image being decoded, which never wraps, and a match that
  reaches before its start reads the firmware's flash bytes before the stream
  (the preset dictionary the encoder was given): `boot_previous`, and the
  `seedEnd`/`seedSize` fields in `CLzmaDec`. The file headers are the SDK's.
- `boot_lzma.c`: one call that decodes a whole image with the stream's
  settings (lc 3, lp 1, pb 1, 1 MiB) and the caller's scratch memory.
- `packed_boot.c`: `hyperrig_unpack_ram`, what the start-up calls: it checks the
  head and the stream's place in the flash, pauses the flash's watchdog for the
  length of the decoding, decodes, undoes the filter of the code's call and
  branch targets, and checks the image's CRC-32. A nonzero answer sends the
  pedal to the ROM's update mode, as `mini/product/unpack.c` does.
- `errno.h`, `string.h`: the declarations the decoder names, for a
  freestanding build.

`tools/mini_bt_pack.py` compiles them (`-Oz -DZ7_LZMA_SIZE_OPT`) into one
object, which the link takes as `c/unpack.o`.
