# HyperRig for the M-VAVE TANK-MINI and Raspberry Pi

HyperRig includes pedal firmware, a service for Raspberry Pi with Blokas Pisound, and a shared
editor. The Windows program can install the software for either device. The Pi service runs
the pedal application translated to C and uses the Pi's sound and MIDI interfaces.

HyperRig is independent of M-VAVE, Sinco, JieLi, Raspberry Pi, Blokas, the author of UltraRig,
TONE3000 and Patchstorage. Their names and marks belong to them. Installing the pedal firmware
replaces the firmware on the TANK-MINI. Installing the Pi service changes audio and system
settings on the Pi. Installation is at your own risk. HyperRig comes without any warranty.

It contains no firmware, software, capture or impulse response of M-VAVE or Sinco.

## Terms

HyperRig is based on UltraRig. UltraRig is under the PolyForm Noncommercial License 1.0.0
(`LICENSE.md`), and what is derived from it stays under it: **noncommercial use only.** It
may not be sold, nor may pedals with it.

> Required Notice: Copyright (c) 2026 Manuel Aguirre (https://polyformproject.org/licenses/noncommercial/1.0.0)

HyperRig's own code is under the same licence.

> Required Notice: Copyright (c) 2026 the HyperRig project (https://github.com/danmigdev/hyperrig)

The firmware in this package is based on UltraRig's and was changed by HyperRig; it is not a
release of UltraRig's author. UltraRig's own notice and its
list of licences are kept unchanged in `ultrarig/`. They describe UltraRig's package, not
this one: of the parts they list, the Windows installer, its Python, python-rtmidi, pyserial,
crcmod, PyInstaller, jl-uboot-tool and `wl82loader.bin` are **not** in HyperRig.

The other parts keep their own licences, which the terms above do not replace or restrict.

## Components across the release

Each download contains the parts for its platform. The Pi archive contains the service,
the application's memory image, a setup script, the package manifest and notices.

| Part | Where | Whose, and the licence | Text |
|---|---|---|---|
| UltraRig, changed | Firmware, translated Pi application, editor page and capture converter | Manuel Aguirre, 2026, PolyForm Noncommercial 1.0.0 | `LICENSE.md`, `ultrarig/NOTICE.md` |
| HyperRig's own code | Firmware, loader, editor, installer, desktop program and Pi service | The HyperRig project, 2026, PolyForm Noncommercial 1.0.0 | `LICENSE.md` |
| JieLi AC79 / WL82 SDK | Firmware | Zhuhai Jieli Technology Co., Ltd.; Apache License 2.0 | `ac79-sdk-LICENSE.txt` |
| FreeRTOS V9.0.0, in the SDK's libraries | Firmware | Real Time Engineers Ltd., 2016; GNU GPL v2 with the FreeRTOS exception | http://www.freertos.org/a00114.html |
| micro-ecc, in the SDK's libraries | Firmware | Kenneth MacKay; BSD 2-Clause, by the SDK's record | `ac79-sdk-LICENSE.txt` is the SDK's own; the notice of micro-ecc is in its source, https://github.com/kmackay/micro-ecc |
| Parts of `btstack.a` of the SDK | Firmware | JieLi's, under the SDK's licence. Their file and function names match BlueKitchen BTstack (Copyright (C) 2009 BlueKitchen GmbH), so they appear to derive from it; if they do, its licence applies too: personal, noncommercial use | `btstack-LICENSE.txt` |
| SBC decoder of Bluedroid, changed | Firmware: Bluetooth audio | The Android Open Source Project, 2014; Open Interface North America, Inc., 2006; Apache License 2.0. Taken from `3rd-party/bluedroid/decoder` of BTstack v1.6.1 | `ac79-sdk-LICENSE.txt` is the same Apache License 2.0 text; the notices are in the source, `third_party/bluedroid-sbc` of the repository and https://github.com/bluekitchen/btstack/tree/v1.6.1/3rd-party/bluedroid/decoder |
| LZMA decoder of the LZMA SDK 25.01, changed | Firmware: unpacks its own RAM part at the start | Igor Pavlov; public domain | `firmware/mini_bt_audio/unpack` of the repository; https://www.7-zip.org/sdk.html |
| NeuralAmpModelerCore (`A2.nam`) | Firmware: the capture that plays when there is no other | Steven Atkinson, 2023; MIT | `ultrarig/THIRD_PARTY_LICENSES.md`, part 3 |
| m-bootloader | HyperRig's loader, which the installer puts on the pedal; the descriptors of the firmware's MIDI port | Julius Vitkauskas, 2026; MIT | `m-bootloader.md` |
| Big Shoulders Display, Public Sans | Editor and installer | SIL Open Font License 1.1 | `fonts.md` |
| TONE3000's logos | Editor | TONE3000; used to identify it, as its API terms ask | `tone3000.md` |
| Patchstorage's logo | Editor | Patchstorage; used only to name it, on the button to its presets | `patchstorage.md` |
| Electron, Chromium and their parts | The desktop program | OpenJS Foundation, Electron contributors and others | `ELECTRON-LICENSE.txt`, `CHROMIUM-LICENSES.html` |

## Where numbers came from

No recording is in HyperRig. The acoustic block was fitted to recordings of two datasets, and
the built-in strokes of "Same volume" to those of the second,
both under the Creative Commons Attribution 4.0 International licence
(https://creativecommons.org/licenses/by/4.0/); only fitted numbers are used, and they were
changed:

- GuitarSet, Q. Xi, R. Bittner, J. Pauwels, X. Ye and J. P. Bello, ISMIR 2018,
  https://zenodo.org/records/3371780;
- Guitar-TECHS, https://zenodo.org/records/14963133.

The limits of the harmonizer's listening were set with the solos and the notes of the first.

## Privacy

The desktop editor can automatically look for HyperRig devices on local networks and connect
to a Raspberry Pi. Discovery broadcasts `HRPI?` over UDP on port 5155 by default. The Pi replies
with its host name, version, console port and whether it requires a key. The editor exchanges
commands, settings and preset data with the Pi. By default the service accepts local editors
without a key. The editing connection is unencrypted. Use a trusted network.

The Windows installer uses SCP and SSH to copy and install the Pi package when requested.
The editor contacts TONE3000 or Patchstorage when you use their browsing features.
HyperRig has no telemetry and sends no automatic reports.
