# Pi 3 package: diagnostics without changing the MIDI hub

This diagnostic preserves an existing Pi 3 MIDI hub. It requires no new
SD image and installs no packages, services or udev rules. It does not change
boot/config, groups, permissions, priorities, or MIDI configuration. It does
not assume Raspberry Pi OS, Python, or a compiler is already available.

The local package is `build/mini-rpi/hyperrig-pi3-readonly.tar`. Copy it to the
Pi using the usual method and extract it into a working directory without
administrative privileges. Keep the pedal disconnected during this diagnostic.
From the directory containing the archive:

```sh
tar -xf hyperrig-pi3-readonly.tar
cd hyperrig-pi3-readonly
sh tools/usbkey_rpi3/diagnose.sh > pi3-diagnosi.txt
```

The `pi3-diagnosi.txt` file contains only product model/revision, kernel,
architecture, compiler and GPIO-header availability, recognized controllers,
and offsets of occupied lines. It collects no serial numbers, credentials,
hostnames, network addresses, USB dumps, processes, or MIDI-hub configurations.
No other Pi files need to be sent. The diagnostic writes only to stdout: the
file is created by the command's explicit redirection.

If a compiler is available, it performs only `-fsyntax-only` checks on stdin;
it neither produces nor executes a binary. If Python 3 is present, an isolated
helper opens GPIO character devices with `O_RDONLY` and uses only
`GPIO_GET_CHIPINFO_IOCTL` and `GPIO_V2_GET_LINEINFO_IOCTL`. It does not request
lines, read electrical levels, or set direction, bias, or output. It reads at
most 16 chips and 256 line-metadata entries per chip; consumer names and
arbitrary pin names are not reported. Access is attempted only after recognizing
a Pi 3 model and compatible ARM architecture.

Missing permissions, a kernel without GPIO v2, an unknown model, or unavailable
components are reported. No `sudo`, installations, `gpioinfo`, `/dev/mem`,
sysfs exports, or alternative methods are attempted. The script refuses to run
as root. Line occupancy is a non-atomic snapshot: an apparently free line may
be claimed after the read. It neither authorizes claiming that line nor
constitutes an electrical check.

The archive also contains USBKEY v1 source and its simulated test, identical
to the frozen report, without x86 binaries to run on the Pi. After reviewing
the diagnostic, any C compiler already present can be used manually within
the working directory only:

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror tools/usbkey_rpi3/usbkey.c -o usbkey-rpi3
./usbkey-rpi3 --log simulazione.json
```

This execution uses fake GPIOs. **`--execute` is a separate manual action**,
to consider only after checking pin occupancy, wiring, and compatibility with
existing MIDI use. Neither the diagnostic nor the packager invokes it. The
[research record](MINI_USBKEY_RPI3.md) explains the limits of the simulated
results. No hardware recovery has been verified.

To recreate the archive on the development computer:

```sh
python -B tools/package_mini_rpi.py
```

The packager first checks the hashes of the three USBKEY v1 source files and
copies only an explicit file list. Ordering, timestamps, owners, and permissions
in the TAR are fixed; it includes no user paths, keys, or Pi files.
`PACKAGE.json` lists content SHA256 hashes and sizes. The separate
`research/mini-rpi-package.json` report records the archive hash and USBKEY v1
report identity without rewriting it.
