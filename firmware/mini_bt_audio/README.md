# The Bluetooth audio path

HyperRig's own C for a phone's music over Bluetooth (A2DP with SBC), from the
packets the radio hands over to the samples mixed with the guitar:

- `media.c`: the receiver of the A2DP media packets (RTP with SBC): checks the
  configuration, joins fragments, follows sequence and time, and hands one frame
  at a time to the decoder;
- `sbc.c`: one SBC frame at a time through the
  [Bluedroid decoder](../../third_party/bluedroid-sbc/README.md), with its header
  checked and its history cleared on a gap; `memory.c` gives it its memory
  operations, `freestanding/` the declarations of the C library it names;
- `feed.c`: decoder to queue, only when there is room, so that a frame is never
  decoded twice;
- `pcm.c`: the queue of stereo samples, the rate matched to the output, the
  music's level and fades, and the mix with the guitar;
- `audio_owner.c`, `audio_handoff.c`, `audio_output_hook.c`: the task that owns
  the decoding, the hand-over of samples to the output's interrupt, and the
  hook in the output that mixes them; `state_probe.c` names their state for
  the checks;
- the other files are the Bluetooth parts' side of the application (the BLE
  editor and MIDI service, stored pairings, the timers, tasks and interrupts of
  the application that the Bluetooth parts use).

`tools/mini_bt_audio.py` compiles the objects of the audio path and of the
decoder for the firmware with Bluetooth audio. [`sdk/`](sdk/README.md) and
[`glue/`](glue/README.md) are what `tools/mini_bt_sdk.py` adds to the AC79
SDK's libraries to make the Bluetooth parts, and [`unpack/`](unpack/README.md)
is the start-up's LZMA decoder. `HYPERRIG_MINI_PRODUCT_AUDIO`
selects that firmware's sizes of the packet buffer and of the sample queue.
The files of the Bluetooth parts' side are compiled with those parts.
