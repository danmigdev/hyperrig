# HyperRig

HyperRig runs on **M-VAVE TANK-MINI** and **Raspberry Pi 4 with Pisound**. Both use the same
audio application and editor. HyperRig is independently maintained and based on UltraRig.

[Guide](https://danmigdev.github.io/hyperrig/) | [Install it](https://danmigdev.github.io/hyperrig/first-run.html) |
[What is new](docs/CHANGES.md) | [Downloads](https://github.com/danmigdev/hyperrig/releases) |
[Report an issue](https://github.com/danmigdev/hyperrig/issues/new/choose)

![The HyperRig editor, with a simulated pedal](docs/images/editor.png)

*The editor with a simulated pedal.*

## What it does

How each of these is used is in the [guide](https://danmigdev.github.io/hyperrig/), one task to a page, with pictures.

- **Your own chain:** 47 kinds of blocks in series or in two paths, around a NAM amp capture
  ([chains and blocks](https://danmigdev.github.io/hyperrig/chains.html)).
- **30 presets, eight scenes in each,** changed without a gap ([scenes](https://danmigdev.github.io/hyperrig/scenes.html)).
- **Your guitars:** up to four profiles, so that every guitar meets your presets as the one they were made with
  ([guitar profiles](https://danmigdev.github.io/hyperrig/guitar-profiles.html)).
- **Your footswitches:** Presets, Stomp or Scenes, or any action on each switch and on two together
  ([footswitches](https://danmigdev.github.io/hyperrig/footswitches.html)).
- **MIDI both ways,** over USB or Bluetooth, with messages of your own
  ([MIDI](https://danmigdev.github.io/hyperrig/midi.html), [MIDI reference](https://danmigdev.github.io/hyperrig/midi-reference.html)).
- **A sound card** over the USB cable, to record the pedal and to play along
  ([USB recording and playback](https://danmigdev.github.io/hyperrig/usb-audio.html)).
- **Music from a phone** over Bluetooth, beside the guitar
  ([music from a phone](https://danmigdev.github.io/hyperrig/bluetooth-audio.html)).
- **A stage view** to read from two metres ([stage view](https://danmigdev.github.io/hyperrig/stage-view.html)).
- **Captures and cabs:** 15 NAM captures and 8 cab IRs in the pedal, from files or straight from
  [TONE3000](https://www.tone3000.com). Powered by TONE3000
  ([captures and cab IRs](https://danmigdev.github.io/hyperrig/captures-and-irs.html)).
- **Presets of others** from [Patchstorage](https://patchstorage.com/platform/hyperrig/), heard on the pedal before
  you keep them ([trying sounds](https://danmigdev.github.io/hyperrig/trying-sounds.html)).
- **One program:** the editor finds the pedal by itself over USB, and the installer is in it. No administrator
  rights, no drivers, nothing else to install.
- **The way back:** before anything changes the whole pedal is saved on your computer, and the original firmware
  comes back from that copy ([restoring the original firmware](https://danmigdev.github.io/hyperrig/recovery.html)).

## Start

### Windows and the pedal's firmware

1. Download [HyperRig-1.5.0-Windows-x64.zip](https://github.com/danmigdev/hyperrig/releases/download/v1.5.0/HyperRig-1.5.0-Windows-x64.zip)
   and extract the whole of it.
2. Start `HyperRig.exe` and connect the pedal by USB, straight to the computer.
3. Follow the guide's [first run](https://danmigdev.github.io/hyperrig/first-run.html).

### Raspberry Pi

Use the same Windows program and choose **Install HyperRig on a Raspberry Pi**. The Pi service
is included. Follow the [Pisound setup guide](docs/guide/raspberry-pi.md). Save any live
preset changes before restarting the service.

### Android

The Android editor connects to the pedal over Bluetooth or the Pi over the local network.
Use the version matching your device. Download [HyperRig-1.5.0-Android.apk](https://github.com/danmigdev/hyperrig/releases/download/v1.5.0/HyperRig-1.5.0-Android.apk).
Read about the [Android app](https://danmigdev.github.io/hyperrig/android.html) and how
it is built and what was checked in the [Android guide](app/android/README.md).

Everything of a version is in one release:
[release v1.5.0](https://github.com/danmigdev/hyperrig/releases/tag/v1.5.0) has the program, the app, the
pedal firmware, the Pi package, the offline guide, `SHA256SUMS` and `provenance.json`. Earlier ones stay where
they were: firmware and program 0.9.0 in [v0.9.0](https://github.com/danmigdev/hyperrig/releases/tag/v0.9.0), the
Android app 1.0.0 for that firmware in [v1.0.0](https://github.com/danmigdev/hyperrig/releases/tag/v1.0.0).

## What it was tried on

One TANK-MINI. What was tried on it and what was not is in the guide's
[platforms and what was tried](https://danmigdev.github.io/hyperrig/platforms.html).

Installing HyperRig replaces the firmware of the pedal, at your own risk and without any
warranty.

## Privacy

No telemetry, no donations, no automatic reports. The program sends nothing over the
network, except to TONE3000 when you open Browse TONE3000, and to Patchstorage when you open
Browse Patchstorage. Reporting an issue opens GitHub,
where you look at it and send it yourself.

## Licence

**Noncommercial use only.** HyperRig is under the
[PolyForm Noncommercial License 1.0.0](LICENSE.md), as UltraRig is, on which it is based; the
parts of others keep their own licences. [The notice](release/NOTICE.md) says what is in it and
whose it is. HyperRig is not affiliated with M-VAVE, with UltraRig's author or with TONE3000.

## For developers

- [How a release is built](docs/RELEASE_BUILD.md): the loader, the editor and the program from source, byte for byte the same anywhere.
  The firmware with Bluetooth audio is built from the repository and the AC79 SDK's libraries, pinned; 1.1.0 shipped it sealed.
- The firmware: [its source](docs/ULTRARIG_SOURCE.md), [what HyperRig adds](docs/MINI_PRODUCT.md),
  [the acoustic block](docs/MINI_ACOUSTIC.md), [the harmonizer](docs/MINI_HARMONIZER.md), [MIDI](docs/MINI_MIDI.md), [the same volume](docs/MINI_LOUDNESS.md), [the loader](firmware/mini_stage/README.md).
- [The editor](docs/MINI_DEV_EDITOR.md), [the desktop program](docs/DESKTOP_EDITOR.md),
  [the installer](docs/INSTALLER.md).
- [Where everything comes from](docs/PROVENANCE.md).

A document that a comment in the source names and that is not here is a working note, which is not
published.
