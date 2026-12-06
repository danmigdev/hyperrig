# HyperRig for a Raspberry Pi: the core

The beginning of HyperRig as a platform of its own on a Raspberry Pi 4 with a Blokas Pisound. It is in development and has
not run on a Raspberry Pi: what is here builds and is tested on a PC. It has nothing to do with the Raspberry Pi MIDI hub,
which is not part of this project's work.

## What is here

- `core/`: a small layer around HyperRig's own effects (the ids from 40 on). The effects themselves are not copied: the
  build takes the files of the pedal's firmware as they are (`firmware/ultrarig/mini/product`: `effects.c`, the `fx_*.c` of
  its list, `thirds.c`, `harmonizer.c`), so the pedal and the Pi have one source. `core/hrcore.c` gives that code the little it
  reads of the pedal's application (the count of blocks, the tap tempo, the tuner's A, the names of shared parameters) and
  an interface for a program: make a block, set a parameter by its name, run it on samples.
- `tools/hr_render.c`: one effect over a WAV file, with the same use as `tools/effects_reference.py`.
- `Makefile`: the library `libhrcore.a` and `hr_render`. The build goes to a folder given as `OUT`, never into the sources.

```
make -C platform/rpi OUT=$PWD/build/rpi-core
build/rpi-core/hr_render --list
build/rpi-core/hr_render ambience in.wav out.wav decay_pct=80
```

On Windows the same lines run in WSL. For a Pi 4 the firmware's eleven files compile with
`make -C platform/rpi OUT=... CC="clang --target=aarch64-linux-gnu -mcpu=cortex-a72" CFLAGS="-O2 -std=c11 -ffreestanding" objects`;
the layer of `core/` needs the C library's headers for that processor, which a PC without them cannot give, and nothing was
linked or run for a Pi.

## What was checked

`tests/test_rpi_core.py` builds it with the C compiler of the machine (of WSL on Windows) and compares what `hr_render`
makes of a signal with `tools/effects_reference.py`, the same arithmetic in Python: every effect of the list, at its
defaults and with every parameter at each of its ends, sample for sample. That is a run on a PC with x86-64 Linux: not a
test on a Raspberry Pi, and not an audio test.

## What is not here yet

The amp capture, the cab IR, the chain around them, the sound card, the console for the editor, presets. Samples are whole
numbers as on the pedal: full level is 2^23 in 32 bits.
