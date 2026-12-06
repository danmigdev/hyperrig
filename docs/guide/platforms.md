# Platforms and what was tried

Where HyperRig runs, where it does not, and how far each part was tried on a real pedal. Read this before you rely on something for a concert.

## What runs where

| | Supported | Not supported |
|---|---|---|
| **The pedal** | M-VAVE TANK-MINI with the original firmware 011 | TANK-G and TANK-B: they need other firmware, do not use this one on them. Another original firmware than 011: update to 011 with M-Upgrade first |
| **The program** (editor and installer) | Windows 10 or 11, 64 bit. The program is not signed | Other desktop systems: the program is for Windows only |
| **The app** | Android 7.0 or newer: the editor over Bluetooth ([Android app](android.md)) | iPhone and iPad: there is no app yet |
| **Installing, updating, restoring** | The Windows program, over the USB cable | The Android app, and Bluetooth |

## What needs the cable

- Installing, updating and restoring the firmware.
- **Level volumes**.
- The [processor speed test](processor-speed.md).
- [USB audio](usb-audio.md), and MIDI over USB.
- The copies of your presets on the computer (earlier versions) are made while the pedal is connected by the cable.

Apart from these, what the editor does over the cable it does over Bluetooth.

## What was tried on a pedal

::: tried Installation and the way back
One TANK-MINI. On it: the whole pedal saved from the original firmware 011, HyperRig installed, the original brought back byte for byte, HyperRig updated to a newer one, and then played. HyperRig is installed from 011 only, and no second pedal was tried.

On one pedal the first update to 1.2.0 went once through the original firmware, from HyperRig 1.1.1, in about a minute and a half; the presets stayed.
:::

::: tried One firmware, since 1.3.0
On one pedal at 396 MHz, with no music playing, the two builds of 1.3.0 were read on the same four presets: the one with Bluetooth audio had 4,960 bytes less free memory on each, its block of sound took about 1% longer, and both loaded a capture with a cab IR, a delay and Ambience whole. That pedal went from one to the other and back with its presets kept each time. Not tried: the update to 1.3.0 from each firmware of 1.2.0 with the released program.
:::

::: tried Processor speed
Tried on one pedal: its test passed 372, 384 and 396 MHz every time it ran, and the pedal played at 396 MHz through an evening of trials with captures, effects and music from a phone. Not tried: another pedal, a warm pedal on a stage, a long session, the test over a preset of every kind. A pedal that passes on the desk may not pass warm ([processor speed test](processor-speed.md)).
:::

::: tried Bluetooth
- **Music from a phone** was tried with one Android phone on one pedal. Not tried: another phone or an iPhone, the phone coming back by itself after the pedal was off, a long session, the editor over Bluetooth at the same time ([music from a phone](bluetooth-audio.md#what-was-tried-and-what-was-not)).
- **Editing over Bluetooth** was tried on one Windows computer with its USB Bluetooth adapter.
- **The Android app** of this version was checked offline only, not with a phone and a pedal.
- **MIDI over Bluetooth** was tried with one wireless controller.
:::

::: tried USB
- **MIDI over the cable** was tried with one computer and a MIDI monitor.
- **USB audio**, recording and playing along, was tried with one Windows computer.
:::

## What was not tried

- A second pedal, of any kind.
- The second flash memory that some TANK-MINIs have (ID `0x856014`): it is known to the loader and the installer from 1.1.0, in simulation only. No such pedal was tried. A flash chip that they do not know is named with its ID, and nothing is written to it.
- Finishing an interrupted installation on a real pedal: it holds in the simulator, power cuts at each step included.
- Headphones, charging, very long sessions and a comparison with the original firmware by ear.

## Differences from the original firmware

- In the original the pedal switches itself off three minutes after the battery is empty; HyperRig does not.
- The first start of HyperRig makes room for its presets where the original has its amp models. They come back with the original firmware.

## About the pictures in this guide

Every picture and animation of this guide was made with the program and a simulated pedal, offline. None of them is a test of a pedal or of its sound.
