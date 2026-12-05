# The Bluetooth parts from the AC79 SDK

What `tools/mini_bt_sdk.py` needs, beside the SDK's libraries
(`release/ac79-sdk.lock.json`) and the C of `firmware/mini_bt_audio`, to make
the Bluetooth parts of the firmware with Bluetooth audio:

- `media_nowait.ll`: a getter of the A2DP media packets that does not wait
  (`hr_audio_sdk_get_packet_nowait`), added to the SDK's `a2dp_media_codec`
  member. It calls the SDK's own `lmp_private_get_sbc_packet` with no wait,
  and refuses when the SDK's mutual scheduling, TWS or controller info logging
  is on, which the audio path does not support;
- `startup-probe.c`: the Bluetooth start-up sequence (the stored pairings'
  preparation, then the SDK's `btstack_init`), which the application calls;
- `le-peripheral-policy.c`: the LE roles of the product, advertising and
  peripheral;
- `controller-trace-policy.c`: the controller's verbose, info and debug trace
  tags turned off (warnings, errors and critical messages stay);
- `roots.txt`: what the LTO link keeps, and with it everything it reaches;
- `registries.ld`: the SDK's registries of A2DP codecs, event handlers and SDP
  records, kept with their bounds;
- `runtime.patch`: the changes to the linked IR before it is compiled, as a
  unified diff. They make the SDK's code use the application's own services
  and data instead of a second copy:
  - the task, semaphore, queue, timer, heap, interrupt and AES-lock calls go to
    the application's services (`resident_*.c` beside this folder);
  - the controller task's queue is the application's, with room for 32 words,
    and its fine counter is the application's;
  - the AVDTP stream's configuration, start and stop reach the audio path
    (`hr_audio_avdtp_*`), and the media close is handled there;
  - the Classic visibility window of the pairing (`hr_bt_classic_window_init`,
    `hr_bt_classic_set_visibility`);
  - the radio's BR/EDR table is the application's (`L01c2030c`), in the DMA
    window, instead of a second one;
  - the product's configuration constants, as `firmware/mini_bt_audio/glue`
    defines them, made known to the compiler (log tags, stale Classic keys
    deleted, no update mode, no fixed frequency, the normal power table, the
    RX frequency offset adjustment on), and a reset on an assertion.

After the patch, `tools/mini_bt_sdk.py` defines the SDK's log and print
functions (`puts`, `printf`, `putchar`, `put_buf`, `log_print`, `printf_buf`)
empty in the module, so that the compiler leaves out their calls and the texts
they print: nothing reads the pedal's Bluetooth logs.

The patch applies to the IR of the pinned libraries only; another SDK version
needs a new one.
