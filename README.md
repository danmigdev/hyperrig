# HyperRig 1.5.0

Build a guitar rig on the **M-VAVE TANK-MINI** or run guitar and voice together on a
**Raspberry Pi 4 with Pisound**. Both use the same effects and editor. Save a clean verse,
a louder chorus and a solo as scenes, then switch between them as you play.

[Downloads](https://github.com/danmigdev/hyperrig/releases) · [Install](INSTALLATION.md) ·
[Player’s guide](https://danmigdev.github.io/hyperrig/) · [What changed](docs/CHANGES.md) · [Support](SUPPORT.md)

[![HyperRig 1.5.0 cheat sheet with linked guitar and voice chains, rig comparison and live controls](docs/guide/graphics/hyperrig-1.5.0.png)](docs/guide/graphics/hyperrig-1.5.0.png)

[Full-size cheat sheet](docs/guide/graphics/hyperrig-1.5.0.png) ·
[Scalable graphic](docs/guide/graphics/hyperrig-1.5.0.svg) ·
[Text version and feature links](docs/guide/cheat-sheet.md) · [Editor screenshot](docs/guide/images/editor.png)

## Start with your device

Use the Windows 10 or 11 x64 program for installation. Pick matching versions of the
program, firmware or Pi service, and Android app from the same release.

| Device | First steps | Connect the editor |
|---|---|---|
| TANK-MINI | [Check for original firmware 011 and back up the pedal](docs/guide/first-run.md) | Windows over USB or Bluetooth, Android over Bluetooth |
| Pi 4 + Pisound | [Set up the Pi and choose your inputs](docs/guide/raspberry-pi.md) | Windows or Android on the same local network |

Installing HyperRig replaces the pedal firmware at your own risk. Keep the installer’s
[recovery copy](docs/guide/recovery.md). TANK-G and TANK-B require different firmware.

## Explore the rig

- [Build a chain](docs/guide/chains.md) and [try sounds before saving](docs/guide/trying-sounds.md).
  Browse captures and cab IRs powered by [TONE3000](https://www.tone3000.com) and
  [community presets on Patchstorage](https://patchstorage.com/platform/hyperrig/).
- [Link a guitar scene to a vocal preset](docs/guide/raspberry-pi.md#links-in-either-direction)
  or [set up a MIDI controller](docs/guide/midi.md).
- [Check compatibility and test coverage](docs/guide/platforms.md) before taking a rig on stage.

## Project

HyperRig is independently maintained and based on UltraRig. It has no telemetry or automatic
report uploads. Read about [network use and privacy](docs/guide/about.md#privacy).

**Noncommercial use only.** See the [PolyForm Noncommercial License 1.0.0](LICENSE.md)
and [third-party notices](release/NOTICE.md). HyperRig has no affiliation with M-VAVE,
UltraRig’s author or TONE3000.

[Build a release](docs/RELEASE_BUILD.md) · [Firmware](docs/MINI_PRODUCT.md) ·
[Pi service](platform/rpi/README.md) · [Editor](docs/MINI_DEV_EDITOR.md) ·
[Windows](docs/DESKTOP_EDITOR.md) · [Android](app/android/README.md) ·
[Installer](docs/INSTALLER.md) · [Source provenance](docs/PROVENANCE.md)
