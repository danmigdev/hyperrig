# HyperRig for a Raspberry Pi: the core

The beginning of HyperRig as a platform of its own on a Raspberry Pi 4 with a Blokas Pisound. It is in development: what is
here builds and is tested on a PC, and has been built and run on a Raspberry Pi 4 from files and from the Pisound's input with
silent outputs; no sound of it has been listened to yet. It has nothing to do with the Raspberry Pi MIDI hub,
which is not part of this project's work.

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
- `tools/hr_service.c`: HyperRig on a Raspberry Pi as a program. It listens on a TCP port (5155), takes what one editor sends
  line by line, gives each line to the pedal's own console (`hr_pedal_line`) and sends back what the pedal answers. An
  editor has to show the Pi's key first (`core/hrkey.c`): the service greets a connection with a number it never used, and
  lets the pedal's lines through after the mark that only the key makes of that number; the key itself does not go over the
  network. That keeps other machines of the network from the pedal; it hides nothing of what is said afterwards. `--open`
  leaves the key out, for a trial. `--flash FILE` is the pedal's flash chip, where presets and settings are kept. With
  `--card DEVICE` (a build with `ALSA=1`) the card's input goes through the pedal's sound path to the card's outputs, block
  for block; `--mute` sends silence out instead. Without a card the sound task gets blocks of silence at the pace of real
  ones. `make PEDAL=FOLDER service` builds it; `tools/hr_ask.py HOST [--key FILE] LINE...` sends lines to it and prints the
  answers.
- `setup/setup.sh service FOLDER` installs it on the Pi: the program in `/opt/hyperrig`, a key in `/etc/hyperrig/key`, what
  the pedal keeps in `/var/lib/hyperrig`, and a service of the system that starts it with the Pi. `sound on|mute|off` says
  whether it uses the Pisound (it does not, as installed); `key` shows the key; `remove` takes the service away.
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

The amp capture is not here yet, so a line cannot yet stand in for a whole pedal preset.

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

All of that is a run on a PC with x86-64 Linux: not a test on a Raspberry Pi, and not an audio test.

## What is not here yet

The amp capture, the sound card, the console for the editor, presets as the pedal keeps them. HyperRig's effects work on
whole numbers as on the pedal (full level is 2^23 in 32 bits); the rig around them works in floating point, 1.0 the full
level, and gives each effect its whole numbers.
