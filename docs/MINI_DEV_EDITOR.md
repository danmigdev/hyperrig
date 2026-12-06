# The editor's page

[`tools/build_mini_dev_editor.py`](../tools/build_mini_dev_editor.py) makes the editor of one build of
the firmware: a page of files, which [the desktop program](DESKTOP_EDITOR.md) shows.

```
python -B tools/build_mini_dev_editor.py --output build/hyperrig-editor-NN --area build/release-parts/firmware
```

It starts from a sealed base, the editor of MINI v4 (which is UltraRig's, changed), and changes it by
exact texts that must each be found once. What HyperRig adds is in `app/mini`:

| File | What |
| --- | --- |
| `mini-profile-fx.js` | The policy of the base: which command may be sent, from what the pedal has answered |
| `mini-dev-rules.js` | The forms a build from source permits |
| `product-ui.js`, `product-ui.css` | The save line, names, replacing a block, footswitch choices, import of all presets, messages, one size for every control |
| `product-try.js`, `.css` | Trying a preset, a capture or a cab IR without saving |
| `product-presetfile.js` | The strict reading of a preset file from somebody else |
| `product-share.js` | Browse Patchstorage, in the desktop program |
| `effects.json` | The [effects from the id 40 on](EFFECT_PLUGINS.md): name, group, picture, words and tips |
| `product-parametric.js`, `product-amp-knobs.js` | Captures that keep knobs: their conversion, and the amp's panel ([PARAMETRIC_NAM.md](PARAMETRIC_NAM.md)) |
| `product-midi.js` | MIDI, in the settings |
| `product-tone3000.js`, `.css` | Browse TONE3000 |
| `product-globals.js`, `.css` | The settings for every preset, and the calibration of the input |
| `product-options.js` | HyperRig's own settings for every preset: the input's low-pass, and a preset when the switch is pressed |
| `product-loudness.js`, `product-loudness-ui.js`, `.css` | The same volume for every preset ([MINI_LOUDNESS.md](MINI_LOUDNESS.md)) |

## Which pedal it may change

After `PING` the page asks `HRID`. Only the build it was made for is changed: another build, or a
firmware without `HRID`, is only read, and the policy refuses every change. The page says so in plain
words, and in the desktop program it offers the update. A pedal with a newer HyperRig is told apart,
and no update is offered for it.

## What it permits

| Commands | Rules |
| --- | --- |
| `GAIN PLOAD PSAVE SNAP SNAPSAVE FXP FXE` | For blocks, presets and scenes the pedal reported |
| `FXA FXR FXM FXL FXOS FXMIX FXXO` | The chain: sixteen blocks in all and ten in a section, as in the firmware |
| `FXC` | Another block in the place of one: for the preset and the block the pedal reported last, which the pedal compares again |
| `AMP AMPX AMPEQ STW` | The amp, its place, its controls; mono or stereo |
| `BPM TUNER` | 40 to 300 BPM; a reference of 415 to 466 Hz |
| `PNEW PNAME PDEL PCOLOR SNAPNAME SNAPDEL` | For presets and scenes the pedal reported |
| `FSA FSMODE FSPRESS FSLED LEDCFG FSDO GSAVE KNOB` | Footswitches, lights, the wheel; `GSAVE` keeps them |
| `MIDI` | The port and its settings, each within what the firmware knows ([MINI_MIDI.md](MINI_MIDI.md)); not `MIDI >` |
| `IRBEGIN IRB IREND ISAVE ILOAD IDEL IREAD FXIR` | Cab IRs: one upload at a time, its pieces within what it announced |
| `LDBEGIN LDB LDEND CSAVE CLOAD CDEL CREAD CTRIM AUDIO` | NAM captures of architecture A2; the page converts a `.nam` itself |
| `GEQ HPF LIM SPILL GLIDE SPUR` | The settings for every preset, once the pedal has said them; `GSAVE` keeps them |
| `HRSET` | HyperRig's own settings for every preset: a preset at the press, and the input's low-pass within its steps; `GSAVE` keeps them |
| `CALIB start`, `CALIB stop` | Listening to the input, for a suggestion of the input trim |
| `HRLV REC RECD INJBEGIN INJB` | The measure of loudness, in the sizes it needs, and output gains into presets the pedal reported |

`HRLV 02`, `PSAVE`, `SNAPSAVE`, `PNAME`, `PDEL`, `PCOLOR`, `SNAPNAME`, `SNAPDEL`, `CSAVE`, `CDEL`, `CTRIM` of a
slot, `ISAVE`, `IDEL`, `FSDO` with `hold`, and `GSAVE` write the pedal's flash, in the records the
firmware keeps for them; the others change memory. Over Bluetooth an editor of a product build allows
what it allows over USB, less `REC`, `RECD`, `INJBEGIN` and `INJB`, which the firmware keeps to the cable;
on the build it was made for it asks for the pedal's key over USB (`BLE key`), shows it over Bluetooth
(`AUTH`) and says `HRBYE` before it disconnects; over either link it may open the pedal's minute for letting
another device in (`BLE pair`) and make it forget every phone and computer (`BLE forget`), which over Bluetooth
the pedal takes only from a device that has its key. Firmware update, `CALIB sens`, `NOISE`, and `REC` and `INJ`
beyond what the measure of loudness needs, stay blocked.

A chain without a capture is shown as one and uses both sections of the firmware, where a block sounds
the same ([MINI_PRODUCT.md](MINI_PRODUCT.md)). The second one, which is the one in stereo, has the last
ten; the first one has what there is more, and nothing in a chain of ten. A split, and drives with
oversampling side by side, are not divided. The page finds the meeting of the sections for each change
(`hrArrange`), sends the moves in an order that no section overflows, and refuses before it sends
anything what no place of it allows: a split that is too large, a capture with more than ten blocks on
a side. A file without a capture is taken as it is when it fits, and otherwise read the same way.

The policy keeps its own picture of the pedal. It notices a preset that a footswitch chose in `LVL`,
which the page polls, and reads the chain and the scenes again before it permits a change. What is
refused is said in words one can act on, and the reason is in the log of the desktop program.

## Trying without saving

One try at a time: loading, playing, then kept or back; an error or a disconnection leads to a state
of its own, from which it goes back or out. What plays is read first: the preset, the scene, the
chain with every knob, volume, tone, tempo, stereo, capture and cab IR. Back loads the stored preset,
chooses the scene, the capture and the IR, sends what differs, and reads and compares again; what is
still different is said. What could not come back is asked before: blocks that differ from the stored
preset, scenes of a preset without a slot, a capture or a cab IR without a slot.

- Nothing is stored before Keep. The commands that write are refused to the rest of the page while a
  sound is tried. A preset loads with none chosen on the pedal, so `SNAPSAVE` stays in its memory, and
  it is sent only while the tuner mutes the pedal: no switch chooses a preset then, the first press
  closes the tuner, as the simulator shows, and the loading stops. Names of scenes and the colour are
  sent by Keep.
- Uploads are `LDBEGIN`..`LDEND` and `IRBEGIN`..`IREND` without `CSAVE` and `ISAVE`. A firmware before
  the one of this page did not play an uploaded IR in blocks that were there.
- The output goes from -30 dB in steps of 2 dB to the preset's own, at most 0 dB or the volume that
  was there; it stops at -3 dB under full scale in `LVL`, when the limiter works, or at a clip.
- A preset from a file is read strictly: numbers and names in their form, within limits, everything
  else dropped; names reach a command only as plain letters, and only when they are kept.

## The settings for every preset

The words are UltraRig's; the rules permit exactly what the firmware takes as it is written.

| Word | Permitted | The firmware answers | At first |
| --- | --- | --- | --- |
| `GEQ band dB` | 0 to 4, -12 to 12 | `GEQ a b c d e` | Flat |
| `HPF hz` | 0 (off), 20 to 120 in steps of 5 | `HPF hz=` | 55 |
| `LIM on ceiling release` | 0 or 1; -200 to 0, tenths of dB; 10 to 2000 ms | `LIM on= thr= rel= lat=48 samples=` | On, -0.3 dB, 100 ms |
| `SPILL 0/1`, `SPUR 0/1` | Tails that ring out; the pedal's own whine | `SPILL n tails=`, `SPUR n learned=...` | On |
| `GLIDE ms 0/1` | 0 to 170; the knobs of a scene glide | `GLIDE ms= blocks= snap=` | 42, on |
| `MAP`, `MAP k =<16 hex digits>`, `MAP last` | MIDI's map of the player's own: 24 entries of eight bytes (the kind of message 1 to 3, the channel or 0, the number, the value or 255, an action's kind and three bytes); `MAP last` the last message that came, for learning. Kept by `GSAVE` in HyperRig's own record | `MAP k <16 hex digits>` for each entry that is not empty, then `MAP end`; `MAP last <status> <a> <b> <count>` | None |
| `PREC n head`, `PREC n`, `PREC n begin <length> <checksum>`, `PREC n +<hex>`, `PREC n end` | A stored preset of the thirty read and written whole, as the store keeps it: its head and payload, in lines of 64 bytes; written through the store when it came whole and its checksum is right | `PREC n <length> <checksum>`, the record's lines and `PREC end`; `PREC n begin`, `PREC n <bytes so far>`, `PREC n ok` or `PREC n bad` | None |
| `HRSET`, `HRSET press=<0 or 1>`, `HRSET lpf=<Hz>` | HyperRig's own settings for every preset (`product-options.js`): a preset of the Presets layout at the press, and the input's low-pass, 0 for off or 3000 to 12000 in steps of 500. Kept by `GSAVE` in HyperRig's own record | `HRSET press=<0 or 1> lpf=<Hz>` | 0 and 0 |
| `PAIRS =<24 hex digits>` | The pairs A+B and B+C in Custom: A+B tap, A+B hold, B+C tap, B+C hold, three bytes each, an action as `FSA` takes it (kinds 0 to 10), 22 and 23 the next bank and the bank before, or 25 the next guitar. Kept by `GSAVE` in HyperRig's own record (preset 11A) | `PAIRS <24 hex digits>` | None |
| `TILES`, `TILES =<up to 128 hex digits>` | The stage view's rows as the editor sets them (product-stage.js): the version 1, then for each row its kind (1 the bank, 2 the switches, 3 a setlist, 4 the scenes, 5 the player's own tiles, 6 nothing), a count and its items (a preset each, or an action of three bytes as `PAIRS` has). The firmware keeps the bytes and does not read them; `TILES =` keeps none. Kept by `GSAVE` in HyperRig's own record (preset 11A) | `TILES <hex>`, or `TILES none` | None: the switches above, the bank below |
| `RAMP =<36 hex digits>` | The ramps of A, B and C, six bytes each: the kind of block (with 128 added, the ramp switches its block on while it moves), the knob from 0, the target (two bytes, the low first), rise and fall in steps of 50 ms. Used by `FSA f 1 11 0 255`, the hold of a switch, let through for the long press only, and by `FSA f 0 12 0 255`, the same ramp on and off, for the tap only. `FSA f 1 13 kind n` (or `place 255`), for the long press only, needs no setting: a block on while the switch is held | `RAMP <36 hex digits> <the ramps that move, a bit each>` | None |
| `CALIB start`, `stop` | | `CALIB running= win= ... suggest= trim= slot=`, and a line every 3 s | |

- **Where they are.** Input, high-pass, whine, input gain, blocks, amp, blocks, EQ, limiter, output
  gain. No preset and no scene has them, and the footswitch's bypass, which switches blocks off,
  leaves them.
- **The EQ** is a low shelf at 100 Hz, bells of Q 0.9 at 400, 1200 and 3200 Hz and a high shelf at
  7 kHz. A band at 0 dB is not computed. It is mono: with a band in use, stereo is paused. The firmware
  counts 580 ticks for a band (55 more for the first) of about 22,700 that blocks share, and
  takes a band also when there is no room: the editor looks at the room first. It has no switch: the
  editor's *Off* writes five zeros and keeps the values on the computer.
- **The limiter** holds the output under its ceiling, 48 samples later (1 ms).
- **Storing.** They change memory at once. `GSAVE` writes one page of 128 bytes with the footswitches
  and the rest, 30 to the sector at `0xFE000`; then the sector is erased and the last page written
  again. With the power cut in that moment the firmware starts with its first settings.
- **`CALIB`** measures the input after the high-pass, for readings of three seconds, and plays and
  changes nothing. `suggest` is the trim that brings the loudest reading, with the preset's input gain,
  to the level the capture is meant for (-18 dB, or what it says of itself). It ends after three minutes
  or with the audio. `CALIB sens` is a number about the input of UltraRig's pedals, and has no part
  in it.

[`tools/check_mini_globals.py`](../tools/check_mini_globals.py) runs the built firmware in the simulator
for every line of these, and compares the rules and the simulated pedal of the page check with it.

## Checks

[`tools/check_mini_dev_editor.py`](../tools/check_mini_dev_editor.py) uses the page in an isolated
browser without a window, with a simulated pedal that answers with lines recorded from a pedal and
refuses in a chain what the firmware refuses: the chain, replacing a block, scenes, presets, files, the footswitches, the
libraries, the size of every control, another build. [`tools/check_mini_try.py`](../tools/check_mini_try.py) adds the tries, and runs by itself too.
`tests/test_mini_dev_editor.py` tests the policy, `tests/test_preset_sharing.py` the reading of a file. Neither is a test of a pedal, and the page
claims none: `hardware_verified` is false in its profile.
