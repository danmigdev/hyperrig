# Feature candidates from UltraRig's issues

Historical research from November 2026. The priorities and version targets
below reflect the original survey. See the [change log](CHANGES.md) for
shipped features and the [1.5.0 cheat sheet](guide/cheat-sheet.md) for the current controls.

Read on 28 November 2026: the 298 issues of [UltraRig's tracker](https://github.com/manuaguirre9/ultrarig/issues),
opened from 24 October to 28 November 2026, with their comments. Only what people ask for is taken from them, as a
description of behaviour; how UltraRig does a thing is not looked at. Numbers in brackets are issue numbers there.

## What is in them

| | Issues |
|---|---:|
| A pedal to be supported | 142, of which 15 for the TANK-MINI |
| Check reports: installs, factory versions, pedals left in the loader (Tank-G, Tank-B, Black Box) | 67, and many of the bug reports |
| Features and behaviour | some 60, many asked more than once |

## Already in HyperRig

| Asked for | Issues | In HyperRig |
|---|---|---|
| A bass EQ with fixed points | 17 | Bass EQ, a block of the base |
| An auto wah that follows the playing | 43, 200 | Envelope Filter |
| An octave effect | 74 | Octaver |
| Harmonist-style pitch, in a key | 223, 240, 245 | Harmonizer: key, scale, two voices |
| Whammy-style: a pitch that sweeps while a switch is held and comes back when it is let go; octaves on a switch | 412, 213, 219 | Pitch Glide with Ramp while held, or Ramp on/off (0.6.0) |
| A switch that moves a knob, not only on and off (a delay's mix up) | 430 | Ramp on/off (0.6.0): one press sends the knob there, the next brings it back |
| A tape delay with darker repeats | 32 | Vintage Delay |
| Finding and loading TONE3000 captures in the editor | 94 | Browse TONE3000, Try it |
| A copy of a preset | 252 | Save as |
| A capture for each scene | 137 | 0.4.0 |
| Banks up and down from the pedal | 112, 247 | A+B, B+C |
| A bypass | 421 | The same preset again; MIDI controller 21 |
| A global EQ, an editor on the computer | 213 | Settings; the program |
| MIDI commands, an expression pedal to a knob | 82, 99 | MIDI over USB: presets, scenes, blocks, bypass, tuner, tap, volume, up to four knobs ([MANUAL](MANUAL.md#midi)) |
| Presets as loud as each other | 90 | Level volumes |
| Low cut and high cut for the room | 136 | Cab Low cut and High cut; high-pass and EQ in Settings |

## Already planned

| Asked for | Issues | Release |
|---|---|---|
| The MIDI map both ways; the switches' and MIDI's actions in one | 99, 137 | 0.7.0 |
| A large stage view: preset, scene and names readable from afar | 203, 239 | 0.7.0 |
| A MIDI controller plugged into the pedal (M-VAVE Chocolate over USB) | 82, 196, 423 | 0.8.0 |
| MIDI over Bluetooth, the pedal connecting to a controller | 99, 196 | 0.8.0 |
| Apps for Android, iPhone and iPad; Android over the cable | 198, 224, 413, 437 | 0.10.0 |
| A USB sound card: recording on a computer or a phone, backing tracks | 36, 41, 62, 118, 129, 151, 413 | 0.9.0 |
| Bluetooth audio | 62, 218 | 0.9.0 |
| Guitar or bass | 255 | 0.9.0, guitar profiles |
| macOS and Linux | 26, 50, 124, 132 | Lowest priority |

What the issues add to these plans:

- 0.8.0: two controllers at once over Bluetooth (196): how many links the chip keeps is to be checked.
- 0.9.0: Bluetooth audio that does not drop when a preset or a scene changes (414); USB audio checked across preset
  changes, where pops were reported (176); the computer's sound as the input of the chain, for re-amping (186).
- 0.10.0: on a phone a value is hard to reach by dragging (205): a number that can be typed, and fine steps.
- macOS: the pedal's MIDI port may be named "USB Composite Device" (124, 132): it is found by its USB ids, not its name.

## New candidates

In order of value for the effort. **S**: the editor only, or a small change of the firmware. **M**: a new block or
action, with its checks. **L**: a new engine, or a question to answer first.

Beside the amp some 22,700 of the 154,950 ticks of a block are left ([EFFECT_PLUGINS](EFFECT_PLUGINS.md)), and a
block takes 0.6 to 1.2 KB of flash, of some 75 KB free after 0.6.0: for new blocks the ticks are the limit, not the flash.

| # | Candidate | Issues | What | Where | Effort | Fits |
|---:|---|---|---|---|:---:|---|
| 1 | Light reverb | 92, 418, 436 | A room or a small spring of some 2,500 to 3,500 ticks (the reverbs of the base take 7,100 to 9,900), on 16-bit samples as the delays of `thirds.c`: a reverb beside a drive, a delay and a modulation | Block | M | 0.8.0 |
| 2 | Pairs in every layout | 67, 69, 177, 253, 431 | Custom keeps A+B and B+C (banks, tuner), or gives them other actions, tap and hold: toggles of blocks beside the bank navigation | Firmware, editor | M | 0.7.0 |
| 3 | Undo, earlier versions | 233, 252 | Undo and redo in the editor for the session; the program keeps the last few saved versions of each preset on the computer, and a copy of all presets each time the pedal connects | Editor | M | Any |
| 4 | A block on while held | 412 | The hold turns a block on and letting go turns it off; a ramp that turns its block on at the start and off when it is back | `ramp.c`, editor | S | 0.7.0 |
| 5 | Copy a block, duplicate a preset | 252 | Duplicate in a preset's menu; a block copied with its knobs into another preset | Editor | S | Any |
| 6 | Dual and ducking delay | 32 | One line read at two times in a ratio (a dotted eighth and a quarter); repeats held down while you play | Block | M | 0.8.0; whether the frame can read the tap tempo is to be checked |
| 7 | A short looper | 95, 240 | The base has a looper engine that the editor does not offer: what it does is to be found first. The memory gives seconds, not 20 to 30: 16 bits at a third of the rate is 32 KB a second, beside a heap of 283 KB in all | Firmware, editor | L | After a look |
| 8 | Mono synth | 72, 130, 254 | The harmonizer's listening gives the period every 128 samples: an oscillator at that pitch through a filter with an envelope, lead and bass sounds of single notes. Pads of chords are not possible | Block | L | A sound release |
| 9 | Typing a value | 205 | A knob's number can be typed, and moved in fine steps with a key | Editor | S | 0.7.0 or 0.10.0 |
| 10 | Quick EQ on stage | 136 | The global EQ and high-pass in the stage view | Editor | S | 0.7.0 |
| 11 | The IR's name on the cab block | 139 | As the amp shows its capture | Editor | S | Any |
| 12 | A capture's level from its file | 90 | A capture's file says how loud it is: when one is chosen the preset's gain follows, so another capture does not jump by 20 dB | Editor | M | With Level volumes |
| 13 | A global gate | 213 | A gate in Settings beside the high-pass, for every preset, without a block | Firmware | M | Any |
| 14 | An optical compressor | 363 | A compressor whose release follows how long and how hard it was pressed | Block | M | A sound release |
| 15 | Bass drive with blend | 55, 255 | A drive whose low end stays clean, with a blend | Block | M | 0.9.0, with the bass profile |
| 16 | The blocks for tools | 108 | Every block with its knobs and ranges in one file, made at each release from `effects.json` and the pedal's table | Build, docs | S | Any |
| 17 | Freeze | 64 | The sound held for as long as a switch is held | Block | M | After hearing whether Spectral of the base does it |
| 18 | A wah moved by the tempo | 43 | The Envelope Filter follows the playing; this one follows the tempo | Block | S | Low |

To look into before anything is promised:

- Headphones at their own volume (227), and another chain on the output than in the headphones (80): whether the
  TANK-MINI's codec gives the two outputs their own gains and channels (the AC79 SDK's audio documentation).
- Latency (76, 428): the TANK-MINI's round trip measured, with an empty chain and with the amp. A block is 128 samples,
  2.7 ms at 48 kHz; a smaller block would change the whole audio path of the base.
- Reordering the library (91): presets point to slots, so a move rewrites the presets that use it. On the Tank-G it
  is for the TYPE knob, which the TANK-MINI does not have.
- Colours of the lights for the hold and the double press (85, 253): what the lights can show beyond what they do now.

## Not for HyperRig

| Asked for | Issues | Why |
|---|---|---|
| Other pedals | 142 requests | HyperRig is for the TANK-MINI |
| Installs and factory versions of the Tank-G, Tank-B and Black Box | Most check reports | Not HyperRig's pedals |
| The full NAM A2, two captures at once, wet-dry-wet with two amps | 54, 66, 363 | Beside one A2 Lite some 22,700 ticks are left |
| Amp files of other makers (`.am3data`, `.am4data`) | 34, 152 | Formats of another maker, not published |
| IRs of reverbs and delays | 181 | A cab slot holds 85 ms; a reverb's IR is seconds long |
| Named pedals, amps and players' tones | 59, 120, 181, 187, 240, 363 | The names are their makers'. A NAM capture of a pedal, from TONE3000, is the way, within one capture a preset |
| Other languages | 60, 148 | HyperRig's interface is English only |
| The Tank-G's XLR output | 75, 80 | Not the TANK-MINI's |
| Screens of the Tank-G, Tank-B and Black Box: the tuner's note, the scene, icons, a large font | 163, 203, 234, 239, 253 | For the TANK-MINI the place is the editor's stage view (0.7.0) |
| Another chip, a touchscreen device | 52, 337 | Hardware |
| No limit of the CPU | 418, 436 | The chip's; a light reverb (1) helps |
| Faults of UltraRig 13: pops, sustain, IR uploads, Bluetooth on macOS | 42, 50, 127, 176, 211, 429 | Not this firmware; noted in case they are heard on HyperRig |

## Chosen

1. 0.7.0, control: the MIDI map both ways, the switches' and MIDI's actions in one place, the stage view; with them 2 (pairs
   in every layout), 3 (undo and earlier versions), 4 (a block on while held), 9 (typing a value) and 10 (quick EQ on stage).
2. 0.8.0: the sound, 1 (the light reverb) first, then 6 (the dual and ducking delay); the pedal as USB host; MIDI over
   Bluetooth. The looper and the synth only after a look at what the base has and what the memory allows.
3. 0.9.0 Bluetooth audio, the USB sound card and guitar profiles; 0.10.0 the apps.
4. Not placed: 5, 11, 16 (editor only, any release), 12 to 15, 17, 18.
