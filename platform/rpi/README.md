# HyperRig for Raspberry Pi

For installation and playing, see the [Pi 4 and Pisound guide](../../docs/guide/raspberry-pi.md).
For packaging, see the [release build](../../docs/RELEASE_BUILD.md#hyperrig-for-a-raspberry-pi).
This page describes the service, its test programs and the hardware checks.
The installed service runs the pedal application. The standalone rig and loop tools below
have their own file formats and test coverage.

## What is here

- `core/hrcore.c`: a small layer around HyperRig's own effects (the ids from 40 on). The effects themselves are not copied:
  the build takes the files of the pedal's firmware as they are (`firmware/ultrarig/mini/product`: `effects.c`, the `fx_*.c`
  of its list, `thirds.c`, `harmonizer.c`), so the pedal and the Pi have one source. `hrcore.c` gives that code the little it
  reads of the pedal's application (the count of blocks, the tap tempo, the tuner's A, the names of shared parameters) and
  an interface for a program: make a block, set a parameter by its name, run it on samples.
- `core/hrrig.c`: a **rig**, what stands between the sound card's inputs and its outputs. A rig is one or two **lines**. A
  line takes one of the two input channels, trims it, runs its own blocks one after the other, and is placed in the two
  outputs at its level; the lines are added, then come the output gain and the limiter. One line from the left input to
  both outputs is the ordinary rig. Two lines are two instruments at once, each with its own chain: a guitar on one channel
  of a stereo input and a microphone on the other.
- `core/hrcab.c`: a cab block. The impulse response of a WAV file, up to 16,384 taps (a third of a second), convolved in
  partitions of one block, so that its length costs little and it adds no delay; a low cut and a high cut of 12 dB an octave
  behind it. A file at another rate than 48 kHz is resampled, and then the cab comes 8 samples later.
- `core/hrlimit.c`: the limiter at the output. Nothing passes its ceiling; what is under the ceiling goes out as it came, a
  millisecond later. Both outputs get the same gain.
- `core/hrpedal.c`: the pedal's whole sound path, as the pedal's application has it: its sound task with the chain of its own
  effects, the capture, and what stands behind them. It is not written again: `tools/lift_base_pedal.py` turns the
  application's code, as it was built for the pedal, into C that does the same arithmetic step for step, and `hrpedal.c` runs
  that C on a copy of the pedal's memory, block for block, as the pedal's converter and its system drive it: the sound task
  and the task that helps it with the capture are two contexts that take turns. `tools/hr_pedal.c` runs it over a WAV file
  and says what a block costs. `make PEDAL=FOLDER pedal` builds it, with the folder that the tool wrote; the C in that folder
  is large, is not kept in Git and keeps the application's licence and notice. It is a program of its own, apart from the
  rig below.
  One thing of the pedal is not code: the last stage of the capture's network is given by the application to an accelerator
  of the pedal's chip, which writes its results into the pedal's memory by itself. Without it the amp gives a constant and
  no sound, on any machine but a pedal. The application has a word that says whether the accelerator takes the stage;
  `hrpedal.c` puts 0 there, and the application does the stage itself, in the half of its work that the pedal's second
  processor does: the same samples, 64 frames sooner than through the accelerator. (Were the word left, `hrpedal.c` would do
  the stage where the application hands it over, with the application's own software form of it, `capture_live_head`: that
  was compared too, sample for sample.) The second processor's half is done here behind each block of the sound task.
  The same chip does a transform (the real transform of 256 to 2,048 points and back) for two effects of the base
  application (`pitchpro`, `spectral`) and for the cab block. The cab block has it in software as well and takes that way
  when a word it reads as it is made says so: `hrpedal.c` puts 0 there. For the two effects, which have no other way,
  `hrpedal.c` does the transform where the application starts it (`ir_processing_start`, `HR_PEDAL_TRANSFORM`) with
  `core/hrfft.c`, at once, so the application's wait for it finds nothing running.
- `core/hrfast.c`: the four functions of the application where nine tenths of a block's time are, the layers of the capture's
  network, with the network's head and HyperRig's copy of words that the capture uses, as C of the machine's own instead of
  their translation. `lift_base_pedal.py` leaves them out of the translated C (`lift_listing.py --native`) and writes the
  translation of each beside it. `make ... FAST_CHECK=N pedal` builds a program that does the first N calls of each both ways
  on the same memory and compares every byte of the pedal's RAM and every register; that is how the file is checked. On a
  machine with NEON a layer sums, bends and puts out four samples at once. The effects' pieces begin there too, for reading
  more than for speed (every effect costs 1 to 32 microseconds a block on the Pi, the capture's network about 220): the
  reverbs' three all-pass filters in a row (`diffusion_kernels_all_pass_cascade`), the filter that splits a sample in two
  (`filter_kernels_split_filter`, the most called of the effects' pieces), the change of rate with its one-pole filter
  (`resampling_kernels_resample`) and the eight lines of the reverbs mixed, with the filter against a constant behind
  them (`line_mixers_line_mix`), first-order sections in a row (`filter_kernels_section_cascade`), a one-pole filter and
  a ring reader's step (`rate_leaves_one_pole`, `rate_leaves_read_rate`), the effects' change of rate by two with a
  half-band filter of four or five pairs of taps (`effect_resampling_down4`, `_up4`, `_down5`, `_up5`, one hand-written
  form for both), and the block's own steps that every block goes through (its peak,
  its shifts and gains, the clip to 24 bits, the converter's words, the copy of words, the listener's tap:
  `block_leaves_*`, `block_gain_*`, `block_shift_shift_left`, `pattern_removal_*`, `ram_callbacks_convert`,
  `dsp_stage_copy`, `audio_task_tap`), a ring's writer (`rate_leaves_ring_write`), the mix of two streams
  (`dsp_stage_mix`), a biquad that carries its remainder (`biquad_residual`), the input's two high-pass stages
  (`switched_high_pass_cascade`) and the limiter's look-ahead (`dsp_dynamics_processing_kernel`: a ring of eight gains,
  a fast attack, a slow release, the gain glided across each 16 samples 48 samples late), each the same to the bit. A piece that calls another function makes the call as the pedal
  does: with the caller's registers, at the stack's place, and with the address it returns to in this build, which
  `lift_base_pedal.py` writes into the table (`HR_PEDAL_BACK_*`); the check of a piece goes around the check of the pieces it
  calls. In the standard application a layer writes each
  output a second time below a mark of its ring, in the one with Bluetooth audio it does not: `lift_base_pedal.py` reads which
  from the translation and puts it in the table (`HR_PEDAL_LAYER_MIRROR`), and `hrfast.c` refuses a pedal folder without it.
- **The application's main task** runs in `hrpedal.c` as a third task, where the translation has it (`HR_PEDAL_MAIN`):
  from the switch-on it does the pedal's own start (the kept settings, the processor's speed it decides on, its decision of
  when to start the sound, the preset it was left with, the playing mode), then its loop, a turn every 10 ms or more: the
  control scan with HyperRig's turn, the tuner, the measures, the settings and the flash kept, the pending changes of a
  block, what the pedal tells by itself. It rests at the system's delay; the blocks count its ticks. What it reaches of a
  pedal's hardware reads as on a pedal nobody touches: the switches' pins released (their bits set, as the pull-ups hold
  them), the converter of the wheel and the battery reading nothing, no USB and no Bluetooth (`lift_base_pedal.py`,
  `NO_HARDWARE`). The processor's clock is not set: `hrpedal.c` keeps what the application keeps of setting it, and the
  pedal's counter goes on at the rate the application chose (`MAIN_OWN`). The image's mode word is put back to 0 first:
  the image is the checks' simulated pedal's, whose panel check has it at 1. Its turns are compared with the simulator by
  `tools/lift_check_main.py` through `tools/hr_main_try.c` (below).
- `core/hrtune.c`: a tuner of the Pi's own, for a translation without the main task, whose `TUNE` would hear nothing (the
  tuner's work is in the main task's loop). `hrpedal.c` then keeps the input in `hrtune.c`'s rings, and while the
  application's tuner is open (`HR_PEDAL_TUNER_OPEN`) answers `TUNE` itself, in the pedal's words, with the application's
  reference of A (`HR_PEDAL_TUNER_REF`): YIN's period at 12 kHz, found again at 48 kHz to a fraction of a sample, and the
  level as the pedal's tuner reckons it (tenths of a dB of the largest sample). Its notes are within a cent on tones of the
  six open strings (`tests/test_rpi_tune.py`); its counts (`n`, `ons`) are its own. With the main task the pedal's own
  tuner answers (1 kHz reads as B5 +24.0 cents there, its own estimate). The application mutes the output while its tuner
  is open, as on a pedal.
- `tools/hr_main_try.c` (`make ... main-try`): the main task turn by turn, with the pedal's memory, flash and registers
  written just before and just after the turns asked for; `tools/lift_check_main.py BUILD FOLDER` runs each of those turns
  again in the checks' simulator from the same state and compares memory, flash, registers and what was sent. A turn in
  which the main task waits for the sound is not compared (the simulator has no sound there).
- `tools/hr_fast_try.c` (`make ... fast-try`): `hrfast.c` against the translation on records it makes up, every call both
  ways, where runs over sound never go: counts that are no multiple of four, rings that wrap within a call, every kind of
  mirror mark, shift counts up to 255, values that do not fit, filters whose outputs lie over their inputs, positions and
  steps of any size, gains that overflow 32 bits, and data that a
  call writes while it reads them (where `hrfast.c` goes sample by sample, as the pedal does). `hr_fast_try [TRIALS [SEED]]` stops at the first difference and says
  where it is.
- `tools/hr_service.c`: HyperRig on a Raspberry Pi as a program.
  - **The pedal.** It is switched on as a pedal is (`hr_pedal_switch_on`): its kept settings are loaded and it plays the
    preset it was left with. `--flash FILE` is the pedal's flash chip, where presets, captures, cab responses and settings
    are kept from one run to the next.
  - **The console.** It listens on a TCP port (5155), takes what an editor sends line by line, gives each line to the pedal's
    own console (`hr_pedal_line`) and sends back what the pedal answers. An editor has to show the Pi's key first
    (`core/hrkey.c`): the service greets a connection with a number it never used, and lets the pedal's lines through after
    the mark that only the key makes of that number; the key itself does not go over the network. That keeps other machines
    of the network from the pedal; it hides nothing of what is said afterwards. `--open` leaves the key out, for a trial.
    One editor has the console at a time.
  - **The sound before a line.** A line of the console is done between two blocks and gives way when the next block is
    due: the translated C looks at one word where each function begins, a thread of the service sets it shortly before
    the card has its next block, the block goes by, and the line goes on. Where the application itself keeps the sound
    out (its locks, its pause of the sound) a line does not give way, as on a pedal.
  - **The sound card.** With a build that has ALSA (`ALSA=1`) the card's input goes through the pedal's sound path to the
    card's two outputs, block for block of 128 frames at 48 kHz, always: the service has no way to turn its sound off. With
    which card (the Pisound, as installed) and from which of its two inputs is said to the service itself and kept in its own
    file (`--settings FILE`). A card that is not there, or that fails and is let go, is tried again every two seconds, and
    the service goes on without it meanwhile and says why. `--mute` sends silence out, for a trial started by hand.
  - **MIDI in and out.** What comes in at a chosen MIDI device is given to the pedal as its console takes it, so presets,
    scenes and controllers work as over the pedal's own port. What the pedal sends (its preset, scene, bypass, blocks, tuner
    and the player's own map) goes out at the same device's output, when it has one: the pedal's Bluetooth MIDI link, which
    `midi.c` tells beside its cable, is the Pi's MIDI output here (`hrpedal.c`, `lift_base_pedal.py`, `MIDI_LINK`). It
    gets the whole state when it opens.
  - **The control's turn.** Every 10 ms between two lines the service gives the pedal's main task its turn
    (`hr_pedal_turn`), as a pedal's system does: the control scan with HyperRig's own turn (the switches' ramps, the input's
    low-pass and the tone's changes as they glide, MIDI, the end of a level, the cab's cuts as they glide, the volume), the
    tuner and the rest of the loop. The volume is the MIDI volume's alone, as on a pedal whose wheel was never read. With a
    translation of before the main task the service runs the parts of HyperRig's turn that need none of the pedal's
    hardware instead (`lift_base_pedal.py`, `TURN`).
  - **The service's own lines** begin with `HRPI ` and are not the pedal's: `HRPI sound [card=hw:NAME]
    [input=left|right|stereo]` (it refuses on, off and mute), `HRPI cards`, `HRPI midi [hw:NAME|off]`, `HRPI midis`, `HRPI about`, `HRPI pair`. One line answers each. A
    connection that answers the greeting with `HRPS` in place of `HRPI` asks only those, and is taken while an editor has
    the console: the desktop program reads and sets the Pi's sound that way. What takes long (the lists of devices, the
    opening of a MIDI device, the writing of the settings' file) is done by a thread of its own, not the sound's.
  - **Input trim.** When `HRPI about` advertises `inputtrim=1`, the connected line accepts `HRPI inputtrim [DB]`
    and answers `HRPI inputtrim DB`. Omit DB to read it. Integer dB from −30 through +12 are saved per instrument
    in `inputtrim1` and `inputtrim2`, default 0. Both channels of a shared stereo rig follow line 1.
    Gain ramps over one block before the first copy and clamps to signed 24-bit samples. `HRPI inputpeak`
    answers `HRPI inputpeak RAW TRIMMED` with peak magnitudes from 0 to 8388608 since the previous read,
    taking the maximum over both sides in stereo. Each read resets both holds for that line.
  - **Another device.** `HRPI pair`, from an editor that is in, opens a minute and gives a code of six digits; a device that
    answers the greeting with `HRPC CODE` in that minute is given the key, once (three wrong codes end the minute). A phone
    then needs neither the 64 digits of the key nor the desktop program's copy of it. The key goes over the network that
    once, as the pedal gives its own in its pairing minute.
  - **Found on the network.** A datagram `HRPI?` to the same port is answered with whether a key is asked for, the port, the
    version and the machine's name; the desktop program asks every network the computer is in.
  - **A web view.** The Android app has no plain connections: it reaches the same on the next port (5156) with a WebSocket at
    `/hyperrig` (`core/hrws.c`), in frames: the greeting, the mark, the lines, the answers. Only the app's own pages are taken
    there; a page of another site that tries is refused before the greeting.
  `make PEDAL=FOLDER service` builds it; `tools/hr_ask.py HOST [--key FILE] LINE...` sends lines to it and prints the
  answers.
- `setup/setup.sh service FOLDER` installs it on the Pi: the program in `/opt/hyperrig`, a key in `/etc/hyperrig/key`, what
  the pedal keeps and the service's own settings in `/var/lib/hyperrig`, and a service of the system that starts it with
  the Pi, playing through the Pisound from the start (an older install's word for the sound is taken out); `key` shows the
  key; `remove` takes the service away. `usb on|off` makes the Pi's USB-C port a network adapter (CDC NCM, put together of
  the kernel's parts at every start): a computer that the Pi is plugged into then reaches HyperRig over the cable as over
  any network, and the desktop program finds it there by its search. The port is also the Pi's power, so the computer's port
  has to feed the Pi. `tools/package_rpi.py` makes of the program, the pedal's memory and this script the package that the
  desktop program carries and installs over SSH (`app/desktop/pi-install.js`).
- `core/hrwav.c`: WAV files of 16, 24 or 32 bits and of 32-bit floating point in, 24 bits out.
- `core/hrbase.c`: the effects that the pedal's application has of its own (the chorus, the delays, the reverbs and the
  rest of its list), for a rig. They are not written again: `tools/lift_base_effects.py` turns the application's code, as
  it was built for the pedal, into C that does the same arithmetic step for step, and `hrbase.c` runs that C on a copy of
  the pedal's memory. The C it writes is large, is not kept in Git and keeps the application's licence and notice. A build
  has these effects only when `make` is given `BASE=FOLDER`, the folder that the tool wrote; any other build is as before.
- `tools/hr_render.c`: one effect over a WAV file, with the same use as `tools/effects_reference.py`.
- `tools/hr_rig.c`: a whole rig over a WAV file: a preset, a file of two input channels in, a file of two outputs out.
- `Makefile`: the library `libhrcore.a`, `hr_render` and `hr_rig`. The build goes to a folder given as `OUT`, never into the
  sources.
- `tools/hr_loop.c`: the sound card's two directions as one loop, on the Pi. `hr_loop measure` sends a click out and says how
  many frames later it comes in, with a cable from an output to an input: the round trip of the card and the loop.
  `hr_loop through PRESET` plays the inputs through a rig to the outputs and says how long the blocks took to make. It
  needs the ALSA library and is built with `make ... loop`. It builds on a PC; it has not run on a Pi or with a sound card.
- `setup/setup.sh`: everything that is changed on the Pi, from a fresh Raspberry Pi OS Lite (64-bit): the packages, the
  Pisound's overlay, the rights for real-time sound, the processor's governor, and Raspberry Pi's real-time kernel as a
  step of its own. `sh setup.sh report` only says what the Pi is. Not run on a Pi yet.

The cab, the limiter and the rig were written for this platform. The pedal's application is not in them.

```
make -C platform/rpi OUT=$PWD/build/rpi-core
build/rpi-core/hr_render --list
build/rpi-core/hr_render ambience in.wav out.wav decay_pct=80
build/rpi-core/hr_rig my.rig in.wav out.wav
```

**For a Pi, without a Pi.** `python -B tools/rpi_toolchain.py FOLDER` fetches a C compiler for the Pi's processor (Zig's
`zig cc`, which carries the C library of its target) and the ALSA headers and library of Debian 13 for arm64 into FOLDER,
each held to its SHA-256, and says the words for `make`:

```
make -C platform/rpi OUT=... PEDAL=... ALSA=1 CC="FOLDER/zig-.../zig cc -target aarch64-linux-gnu.2.36 ..." pedal service
```

Nothing is installed into the machine's system. A program built that way on a PC gave, on a Raspberry Pi 4, the same file
out as one built on the Pi, three hundredths slower; it builds in a minute and a half where the Pi takes seven.

On Windows the same lines run in WSL. For a Pi 4 the firmware's eleven files compile with
`make -C platform/rpi OUT=... CC="clang --target=aarch64-linux-gnu -mcpu=cortex-a72" CFLAGS="-O2 -std=c11 -ffreestanding" objects`;
the layer of `core/` needs the C library's headers for that processor, which a PC without them cannot give, and nothing was
linked or run for a Pi.

## A preset

A preset is a text file. Its first line is `hyperrig-rig 1`. A `#` begins a note; a name with blanks goes in double quotes.

```
hyperrig-rig 1
tempo 120                 # beats a minute, for what follows the tap tempo; 120 when it is left out
tuning 440                # the A, for what follows the tuner; 440 when it is left out

line                      # the first line: the guitar
  input left              # left, right, or sum (both inputs, halved); the first line has left and the second right when it is left out
  trim -3                 # dB, before the blocks
  effect vboost ganancia_db=8 voicing=1
  effect vintage tiempo_ms=350
  cab cabs/mine.wav low_cut=80 high_cut=6500 level=-2 taps=2048
  level 0                 # dB, behind the blocks
  pan -30                 # -100 to 100: 0 is both outputs at the line's level, towards a side the other output fades out

line                      # the second line: the microphone
  input right
  effect ambience
  pan 30

output
  gain 0                  # dB
  limiter on ceiling=-1 release=100         # dB and ms; "limiter off" takes it away, and its millisecond with it
```

- `effect NAME parameter=number ...`: one of HyperRig's effects, by the name and the parameters that `hr_render --list` gives,
  which are the pedal's console's. A parameter that is left out has its default.
- `base NAME parameter=number ...`: one of the pedal's own effects, by the name and the parameters that the pedal's console
  has for it (`FXT`), in a build that was given them (`BASE=FOLDER`). The parameters are whole numbers in the pedal's units.
  The file `base-image.bin` of that folder is the pedal's memory at its start: the rig reads it from the folder it runs in,
  or from the path in `HR_BASE_IMAGE`. The pedal's memory is one: a preset with such effects starts it anew.
- `cab FILE ...`: a WAV file, looked for beside the preset unless its path begins with `/`. `low_cut` (10 to 2,000 Hz) and
  `high_cut` (1,000 to 20,000 Hz) are left out for no cut; `level` in dB; `taps` cuts the response to that many, with a
  short fade.
- `mute` in a line silences it. A line has up to 16 blocks, a rig up to two lines.
- A preset with a fault is not loaded: the rig stays as it was, and the fault is named with its line.

This standalone rig format omits amp captures. The 1.5.0 service uses the pedal application and supports NAM captures.

## What was checked

`tests/test_rpi_core.py` builds the core with the C compiler of the machine (of WSL on Windows) and compares what `hr_render`
makes of a signal with `tools/effects_reference.py`, the same arithmetic in Python: every effect of the list, at its
defaults and with every parameter at each of its ends, sample for sample.

`tests/test_rpi_rig.py` runs presets through `hr_rig`: a line with nothing in it gives its input as it came, bit for bit; two
lines are two chains that do not meet, each with its own effect at its own numbers, sample for sample against the reference;
trim, level, pan, gain and mute; a cab against the plain convolution with its file's response, at blocks of 128, 64 and 32
frames, and a response at 44.1 and 96 kHz within 0.3 dB of itself at 100 Hz, 1 kHz and 8 kHz; the two cuts within 0.05 dB of
their formula at three frequencies each; the limiter's ceiling on loud tones and on a burst after silence, its millisecond, and
that quiet sound comes back as it was; presets with faults.

The pedal's program (`hrpedal.c` with the translated C, which is not in Git) has checks of its own, run by hand with a built
application: `tools/lift_check_sound.py` and `tools/lift_check_console.py` compare the translated C with a simulator of the
pedal's processor, step for step; `tools/lift_check_tone.py` asks what those cannot: whether sound passes. It puts a tone
through `hr_pedal` in the pass-through mode, in the playing mode and started as a pedal that is switched on, and wants it out
again, with the amp, a few milliseconds later; the same run does the hand-written functions of the capture both ways (`hrfast.c`).

All of that is a run on a PC with x86-64 Linux: not a test on a Raspberry Pi, and not an audio test.

## On a Raspberry Pi

Tried on a Raspberry Pi 4 (4 GB, Raspberry Pi OS Lite 64-bit, the real-time kernel of `setup.sh rt`) with a Pisound, the
card running and its outputs silent; nothing was listened to, and none of this is a test of the sound.

- A block of 128 frames with the capture and an empty chain costs about 360 microseconds of the 2,667 it lasts, and
  about 400 with a gate, a compressor, a chorus, a delay and a reverb, the capture's last stage included (built on a PC for
  the Pi; built on the Pi itself, 350 and 383). The capture's
  network is where the time is: an effect of the application's own adds 3 to 22 microseconds, and `core/hrfast.c` took a
  third off the network's four layers.
- Later (8 Dec 2026), over a file with `hr_pedal` and no card: 223 microseconds a block with an empty chain, 257 with the
  same five effects, after the head, the copy of words and the layers' four samples at once went into `core/hrfast.c` (348
  before them, with the five). Timed inside a block before the last of these: the layers' sums took about 107 microseconds,
  their bending and putting out 88, the head 6.
- A tone of 1 kHz comes out of the amp 113 frames (2.35 ms) after it went in (177 through the accelerator's way, as on a
  pedal). The sound card adds its two blocks and its converters to that; the whole was not measured.
- 122 lines of an editor's sessions (the long list of effects, saves, loads, a capture and a cab response uploaded) with the
  card running: the card did not have to begin again once. Before lines gave way to the sound it did at every long list.
- Switched off and on, the service comes back with its preset, its high-pass and its other kept settings.
- A program change sent into a virtual MIDI device (the kernel's `snd-virmidi`, loaded for the trial only) changed the
  pedal's preset, and the Pi sent that preset's program change back out; opened, the device got the whole state (the
  preset, the bypass, the amp, the tuner and each block). With the turn every 10 ms, 62,431 blocks went by with the
  longest at 845 microseconds and none late.
- The desktop program finds the Pi, installs HyperRig on it with the name and the password of the Pi's user, connects with
  the key that install made, edits the chain, and reads and sets the Pi's sound card and MIDI device in its settings.

## More room than on the pedal

The Pi's copy of the pedal's memory has three and a half megabytes above the pedal's own half megabyte, which the pedal's
application never touches. `hrpedal.c` takes over the application's pool for its effects (`pool_callbacks_pool_take` and
`_give`, `lift_listing.py --native`) with an allocator of its own there, and the console's `MEM` line says the Pi's
figures, which the editor's memory meter reads. The application admits an effect when the estimate of the chain's cost fits
a budget of ticks a block; the Pi's budget is four times the pedal's (`audio_task_set_input`). On a Raspberry Pi 4 a chain
of twelve effects (three reverbs among them, 240 KB) ran with the longest block at 818 microseconds of 2,667. What stays: at
most four reverbs of the kind that keep a large state (a number of the application's own), and sixteen places.

## Two inputs in one preset

When `HRPI about` includes `splitinput=1`, use `HRPI lines 1` and `HRPI sound input=stereo` to feed the two
branches of a leading split independently. Left feeds A and right feeds B before crossover and effects. The normal
split mixer feeds the shared blocks. Without a leading split the inputs are averaged before the chain and the editor
shows empty targets for the first two branches. The service remembers the input in its settings. The preset stores
the normal split. Either `input=left` or `input=right` feeds the whole chain from one jack again.

The input hook in `hrpedal.c` depends on the translated application's filter state and stage layout. Check both
banks after a new translation. From the repository root on Linux, set `PEDAL` to the absolute path of the translated
application and run `make -C platform/rpi OUT="$PWD/build/pc-split-input" PEDAL="$PEDAL" split-input-check`.
This runs the audio path on generated signals without opening a sound card.

## Two lines

The service runs one pedal, or two: a guitar and a microphone, say, each with a chain, presets, flash and console of its own.
`hrpedal.c` keeps the few variables it has besides the pedal's memory in a copy for each pedal, and `hr_pedal_use` puts
one pedal's away and takes the other's (the translated code keeps everything else in the pedal's memory, which is one
pointer). Line 1 takes the input that the settings name, line 2 the other. Their outputs are added into the card's two, or
line 1's left side goes to the left output and line 2's to the right (`HRPI lines 2 out=split`). Line 2's console is on
the two ports behind line 1's (5157, and 5158 for a web view): the finder answers once for each line, and the same key lets
an editor in. Its flash is a file beside line 1's (`flash-2.bin`). Line 2's pedal starts the first time it is asked for and
stays in memory when the service goes back to one line. MIDI goes to each active instrument on its configured channel.

With `setup=1` in `HRPI about`, read `HRPI setup` to learn what actually plays. The console count in `HRPI lines`
can stay at two while one instrument is silent. This preserves independent editing sessions. Use the following
settings instead of closing a console to disable an input.

- `HRPI setup guitar`, `voice` or `both` selects instruments. `HRPI setup shared` selects the stereo input on one rig.
- `HRPI setup out=split` sends guitar to L and voice to R. `HRPI setup out=mix` sums stereo outputs.
- `HRPI level L DB MUTE` sets line 1 or 2 to an integer trim from −30 through 0 dB and a mute flag of 0 or 1.
  The service ramps gain over one block and persists the setting independently of presets.

With `actions=1`, the commands in [hr_actions.h](tools/hr_actions.h) read and write links in either direction.
The source is a slot and optional scene. Simple guitar-to-voice recalls retain the legacy format. Other rules
use `action1` records in the settings file. A link can change up to eight controls after a sound and optional
scene recall. The editor marks unsaved edits with `HRPI protect`. Choose `HRPI keep` or `HRPI clear` for temporary
changes before saving. Changing a view in Windows has no effect on service activation.

Target inspection understands saved preset formats 5–7. Block addresses include position and effect type.
Recheck rules after changing slot contents or rearranging the chain. For very long chains the editor can target
only the prefix of the block list that fits in the service reply. MIDI changes are detected by polling the current
selection, so repeating the same MIDI program or scene without a state change does not retrigger a link.

Run `make -C platform/rpi OUT="$PWD/build/pc-split-input" PEDAL="$PEDAL" instruments-check actions-check`
with a native Linux build without ALSA for generated audio and loopback tests. See the [editor guide](../../docs/guide/raspberry-pi.md)
for the controls and saving behavior.

Checked: on a PC, pedal 0's output was the same to the bit with and without a pedal 1 beside it that played another chain
on another tone and was given console lines between the blocks. On the Raspberry Pi 4, with the outputs silent: two lines,
each with its capture and a chain (one of four effects with a reverb and a delay), 65,382 blocks, none late, the longest
1,494 microseconds of 2,667; the desktop program turned two lines on, edited line 2 and line 1 again, and went back to one.

## Limits and open hardware checks

- Guitar playback was heard on one line. End-to-end latency and a live session with both guitar and microphone still need hardware verification.
- The pedal's clock goes on with the blocks, not inside one: the application's own count of what an effect costs stays 0.
- USB: the Pi's side comes up (`setup.sh usb on`, the adapter is there after a start), but no computer was on the cable.
- The [Android editor](../../docs/guide/android.md) connects over the local network. It edits one chain at a time.
- What the pedal's main task sends by itself over its USB link (the reports an editor turns on) goes nowhere: the Pi has
  no such link, and the editor asks for what it shows. A preset that MIDI changes is seen by an editor when it next asks,
  which it does several times a second.
- The application decides itself when its sound starts after a switch-on: with no USB link seen, about nine seconds of
  its own time. The Pi lets that time go by in blocks of silence as fast as it can compute them (under a second).
- `pitchpro` and `spectral` use `core/hrfft.c` in place of the chip's transform: close to it, not the same to the bit (the
  forward way checked against the cab block's own software form, 256 points; the larger sizes by the same rule). Tried off
  the pedal with a tone: `pitchpro` an octave up gives 2 kHz of 1 kHz, a fifth down 665 Hz; nobody has listened to them.

In the rig (`hrrig.c`), which is apart from the pedal's program: the amp capture and presets as the pedal keeps them.
HyperRig's effects work on whole numbers as on the pedal (full level is 2^23 in 32 bits); the rig around them works in
floating point, 1.0 the full level, and gives each effect its whole numbers.
