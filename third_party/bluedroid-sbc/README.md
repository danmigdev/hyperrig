# SBC decoder of Bluedroid

The SBC decoder that the firmware with Bluetooth audio uses for a phone's music.
These files are `3rd-party/bluedroid/decoder` of BTstack v1.6.1
(https://github.com/bluekitchen/btstack/tree/v1.6.1/3rd-party/bluedroid/decoder,
commit `2b49e57bd1fae85ac32ac1f41cdb7c794de335f6`), unchanged: `include/`,
`srce/*.c` and `srce/readsamplesjoint.inc`. [`origin.json`](origin.json) has the
SHA-256 and the Git blob of each, as that commit has them.

They are copyright The Android Open Source Project and Open Interface North
America, Inc., under the Apache License 2.0 (the notice is at the top of each
file; the licence text ships with HyperRig as `ac79-sdk-LICENSE.txt`). The
licence of BTstack itself (`third_party/btstack/LICENSE`) does not cover them.

HyperRig changes one header, `oi_bitstream.h`, in its own copy
[`firmware/mini_bt_audio/decoder`](../../firmware/mini_bt_audio/decoder/oi_bitstream.h),
which says what changed. `tools/mini_bt_audio.py` compiles the decoder.
