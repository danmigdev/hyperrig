# Platforms and what was tried

Where HyperRig runs, where it does not, and how far each part was tried on a real pedal. Read this before you rely on something for a concert.

## What runs where

| | Supported | Not supported |
|---|---|---|
| **The pedal** | M-VAVE TANK-MINI with the original firmware 011 | TANK-G and TANK-B: they need other firmware, do not use this one on them. Another original firmware than 011: update to 011 with M-Upgrade first |
| **The program** (editor and installer) | Windows 10 or 11, 64 bit. The program is not signed | Other desktop systems: the program is for Windows only |
| **Raspberry Pi** | [Pi 4 with Blokas Pisound](raspberry-pi.md), Raspberry Pi OS Lite 64-bit | Pedal-specific Bluetooth and USB audio functions |
| **The app** | [Android 7.0 or newer](android.md) over Bluetooth for the pedal or Wi-Fi for the Pi | iPhone and iPad |
| **Installation and updates** | Windows over USB for the pedal or over the local network for the Pi | Android and Bluetooth |

Development builds ran on a Pi 4 with Pisound. Windows and Android connected separately and a guitar was heard on one line. The two-instrument signal and link tests used a local simulation. A live two-input performance remains unverified.

## What needs the cable

- Installing, updating and restoring the firmware.
- **Level volumes**.
- The [processor speed test](processor-speed.md).
- [USB audio](usb-audio.md), and MIDI over USB.
- Choosing whether the pedal [starts with Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth): the setting is the cable's.
- The copies of your presets on the computer (earlier versions) are made while the pedal is connected by the cable.

Apart from these, what the editor does over the cable it does over Bluetooth.

## What was tried on a pedal

Everything was tried on one TANK-MINI, and no second pedal was tried. The record of each trial, with what was not tried, is on the page of the thing itself:

| What | In short | The record |
|---|---|---|
| Installing, and the way back | The whole pedal saved from the original firmware 011, HyperRig installed, updated, and the original brought back byte for byte | [Restoring the original firmware](recovery.md#what-was-tried) |
| Updating | From each firmware of 1.2.0 to 1.3.0 with the presets kept; the first update to 1.2.0, from 1.1.1, in about a minute and a half | [Updating HyperRig](updating.md) |
| Memory and time of the one firmware | Read on four presets beside the build without Bluetooth audio | [CPU and memory limits](limits.md#how-the-firmware-uses-its-memory) |
| Processor speed | The test passed 372, 384 and 396 MHz every time it ran | [Processor speed test](processor-speed.md#what-was-tried-and-what-was-not) |
| A pedal without Bluetooth | Off and on again from the editor, and back from the pedal by A and B | [A pedal without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) |
| Editing over Bluetooth | One Windows computer with its USB Bluetooth adapter | [The editor over Bluetooth](bluetooth-editor.md) |
| Music from a phone | One Android phone; the phone does not come back by itself after the pedal was off | [Music from a phone](bluetooth-audio.md#what-was-tried-and-what-was-not) |
| MIDI | Over the cable with one computer and a MIDI monitor, over Bluetooth with one wireless controller | [MIDI mapping and feedback](midi.md#what-was-tried), [MIDI over Bluetooth](bluetooth-midi.md) |
| USB audio | Recording and playing along with one Windows computer | [USB recording and playback](usb-audio.md) |
| Footswitches, a preset at the press, the low-pass | Tried once each on that pedal | [Footswitches](footswitches.md), [levels and global settings](levels.md#settings-for-every-preset) |
| The Android app | Checked offline only for this version, not with a phone and a pedal | [Android app](android.md#what-was-checked) |

## What was not tried

- A second pedal, of any kind.
- The second flash memory that some TANK-MINIs have (ID `0x856014`): it is known to the loader and the installer from 1.1.0, in simulation only. No such pedal was tried. A flash chip that they do not know is named with its ID, and nothing is written to it.
- Finishing an interrupted installation on a real pedal: it holds in the simulator, power cuts at each step included.
- Headphones, charging, very long sessions and a comparison with the original firmware by ear.

## Differences from the original firmware

- In the original the pedal switches itself off three minutes after the battery is empty; HyperRig does not.
- The first start of HyperRig makes room for its presets where the original has its amp models. They come back with the original firmware.

## About the pictures in this guide

The screenshots and animations use a simulated pedal. The [cheat sheet](cheat-sheet.md) illustrates a possible rig. Neither establishes hardware or audio performance.
