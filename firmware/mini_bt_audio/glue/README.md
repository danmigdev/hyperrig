# What joins the SDK's Bluetooth parts to the application

Small sources that `tools/mini_bt_sdk.py` links with the SDK's Bluetooth parts,
each giving them something the SDK's own platform code would give, from the
application or from the SDK's defaults:

- `sdk-*.c`: values and hooks as the AC79 SDK V1.2.13 sets them (its required
  log tags, the clock and RF defaults, the default oscillator type, the
  coexistence log tag, the power hooks);
- `resident-*.c`: the same services taken from the application: the P33
  reset, the timer operations, the flash id, the oscillator type, the power
  registration, the Classic pairing store, the RF start-up, and a bounded
  trace of the Bluetooth parts' diagnostics in RAM;
- `classic-update-policy.c`: stale Classic keys deleted on the SDK's failure
  paths, and no Classic Bluetooth update transport;
- `classic-pairing-window.c`: the window in which a phone can pair, opened by
  holding A and B;
- `audio-avdtp-capture.c`, `audio-avdtp-receiver.c`: the AVDTP stream's
  configuration and its start and stop, handed to the audio path;
- `acl-pools.s`: the radio's ACL buffer pools, at the SDK demo's sizes;
  `tools/mini_bt_runtime.py` sets the product's.
