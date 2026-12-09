# HyperRig on a Raspberry Pi

HyperRig also runs on a Raspberry Pi 4 with a Blokas Pisound: the pedal's own firmware, with its presets, its effects, its captures and its cab IRs, played through the Pisound and edited with the same Windows program and Android app, over your network instead of a cable.

::: note In development
This is new in 1.5.0 and not released yet. It was built, installed and tried on a Raspberry Pi 4 with a Pisound, with the editor and the Android app connected and the sound card running with its outputs silent. Nobody has listened to it yet: the first time you turn the sound on, turn your amplifier or headphones down first.
:::

## What you need

- A Raspberry Pi 4 (it was tried with 4 GB), its power supply, and a microSD card of 8 GB or more.
- A Blokas Pisound on the Pi.
- Raspberry Pi OS Lite (64-bit) on the card, written with Raspberry Pi Imager. In its settings: the host name `hyperrig`, a user and a password, SSH with a password, and your Wi-Fi if the Pi has no network cable.
- The Pi and the computer on the same network.

## Install HyperRig on the Pi

1. Start the Windows program. In the box that asks to connect, choose **Install HyperRig on a Raspberry Pi…**.
2. Type the Pi's name, `hyperrig.local`, or its address. Below, type the Pi's user and that user's password, and choose **Install HyperRig on it**. It takes about ten seconds.
3. The program connects to the Pi. From then on it finds the Pi and connects by itself, as with a pedal on its cable: nothing to type, no code. With a pedal on USB, the pedal comes first; the device menu in the header lists the devices found and switches between them.

The password is used for the install and is not kept. To update HyperRig on the Pi, install again from a newer program: your presets, captures and cab IRs stay on the Pi.

::: note Your network
As installed, the Pi takes any editor of your network, one at a time, as a pedal takes the computer it is plugged into. What an editor and the Pi say to each other is not hidden: use it on a network of your own.
:::

## Turn the sound on

The Pi's own settings are in the editor: **Settings**, **Connections**, **Raspberry Pi**.

| Setting | What it does |
|---|---|
| **Sound card** | Off, as installed: nothing goes through the card. On: the input goes through HyperRig to both outputs. |
| **Card** | The sound card to use: the Pisound. |
| **Instrument on** | Which of the Pisound's two inputs your guitar is plugged into: left or right. |
| **MIDI device** | The MIDI device the Pi hears and sends to: the Pisound's MIDI in and out, or a USB MIDI controller plugged into the Pi. |

The Pi keeps these settings and has them again when it starts. HyperRig's own path takes about 2.4 milliseconds from the input to the output; the Pisound adds its own.

## Two instruments

The Pisound has two inputs. With **Lines** on **Two**, the Pi runs two HyperRigs at once: one for each input, a guitar and a microphone for example, each with its own chain, presets and captures.

| Setting | What it does |
|---|---|
| **Lines** | One: one instrument. Two: line 1 takes the input chosen under **Line 1 on**, line 2 the other one. |
| **Outputs** | Both lines on both: the two lines are added into both outputs. Line 1 left, line 2 right: each line has an output of its own (the left side of a stereo effect). |
| **Edit line 2** | The editor connects to the other line. It finds line 2 on its own too, as the same Pi with `:5157` after its name. |

The Pisound has one gain knob for both inputs, and no phantom power: a microphone needs a preamplifier of its own. MIDI goes to both lines, so give each line its own MIDI channel in its MIDI settings.

### A vocal preset for each guitar preset

The two lines keep their own presets, so one vocal preset can serve many guitar presets. A guitar preset can call up a preset of line 2 by itself: in the editor connected to line 1, open the preset's menu and choose **Vocal preset**. A scene's menu has the same choice. When that preset or scene is engaged, from the editor, MIDI or anything else, line 2 loads the vocal preset you chose; a preset or scene with none leaves line 2 as it is. The Pi keeps these links and follows them with no editor open.

## MIDI

With a **MIDI device** chosen, program changes choose presets and controllers do what they do on the pedal: see [MIDI mapping and feedback](midi.md). The Pi also sends its own changes to the device's MIDI output, as the pedal does over its port: the preset, the scene, the bypass, the blocks and the tuner, so a controller's lights follow it. When the device is chosen it gets the whole state at once. A device with no MIDI output is only heard.

## Captures as blocks

On the Pi a NAM capture can also be a block of the chain, as many as the Pi's processor takes, anywhere in it: **NAM Capture**, among the amps when you add a block.

| Knob | What it does |
|---|---|
| **Capture** | Which capture of your library the block plays. |
| **Gain** | How hard the signal drives the capture, -24 to +24 dB. |
| **Level** | Louder or softer after the capture, -30 to +12 dB. |
| **Mix** | The capture against the sound as it came in. 100% is all capture. |

A capture block sounds as the amp does with the same capture. A Raspberry Pi 4 plays six captures at once, the amp counting as one when it is on; the editor's processor meter shows what is left. Captures you add to the library on a Pi go into it without changing what the amp plays; replacing the capture the amp plays changes the amp too, as on the pedal. A preset with capture blocks, loaded on a pedal, plays without them.

## From a phone

The [Android app](android.md) reaches the Pi over your Wi-Fi, not over Bluetooth. Tap **Connect**: the app looks for a Pi on the Wi-Fi first and connects to the one that answers, and looks for a pedal over Bluetooth when none does. The device menu in the header has **Use a pedal over Bluetooth**, which the app keeps as your choice until you choose a Pi there again.

## What is different from the pedal

| On the Pi | Why |
|---|---|
| No footswitches, lights or battery | The Pi has none: play it with MIDI. |
| No Bluetooth, no USB audio, no processor speed test | Those are the pedal's hardware; the editor does not show them for a Pi. |
| **pitchpro** and **spectral** can sound slightly different | They use a part of the pedal's chip that the Pi does not have; the Pi does that work in software, close to the chip but not identical. |
| More memory and time for effects | The effects have about 3.5 MB of memory on the Pi, where the pedal has about 120 KB, and four times the pedal's processing budget: a chain of twelve effects with three reverbs fits. The firmware's own maximum of four reverbs of a kind stays ([CPU and memory limits](limits.md)). |

## If it does not connect

- **The editor does not find the Pi**: the Pi and the computer or phone have to be on the same network, and some networks do not pass the editor's search (a guest Wi-Fi, for example). In the app, the box that asks to connect then offers to type the Pi's name, `hyperrig.local`, or its address; your router shows the address.
- **The Raspberry Pi is in use by another editor**: one editor at a time. Disconnect the other one.
