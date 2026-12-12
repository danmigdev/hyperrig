# HyperRig on a Raspberry Pi

HyperRig also runs on a Raspberry Pi 4 with a Blokas Pisound: the pedal's own firmware, with its presets, its effects, its captures and its cab IRs, played through the Pisound and edited with the same Windows program and Android app, over your network instead of a cable.

::: note In development
This is new in 1.5.0 and not released yet. It was built, installed and tried on a Raspberry Pi 4 with a Pisound, with the editor and the Android app connected, and a guitar was played through it and heard on that Pi, with one line. The sound is on as soon as the Pi has started: the first time, turn your amplifier or headphones and the Pisound's volume knob down first.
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

## The sound

HyperRig plays through the Pisound as soon as the Pi has started, as a pedal does when it is switched on: there is nothing to turn on and no switch to turn it off. If the input distorts, turn the Pisound's gain knob down.

The Pi's own settings are in the editor: **Settings**, **Connections**, **Raspberry Pi**. At the top they say whether the Pisound is playing. When it cannot be used, they say why, and HyperRig tries it again by itself every two seconds.

| Setting | What it does |
|---|---|
| **Lines** | One instrument or two (below). |
| **Instrument on** | Which of the Pisound's two inputs your guitar is plugged into: left or right. |
| **MIDI device** | The MIDI device the Pi hears and sends to: the Pisound's MIDI in and out, or a USB MIDI controller plugged into the Pi. |

The Pi keeps these settings and has them again when it starts. HyperRig's own path takes about 2.4 milliseconds from the input to the output; the Pisound adds its own.

## Two instruments

The Pisound has two inputs. With **Lines** on **Two**, the Pi runs two HyperRigs at once: one for each input, a guitar and a microphone for example, each with its own chain, presets and captures.

| Setting | What it does |
|---|---|
| **Lines** | One: one instrument. Two: line 1 takes the input chosen under **Line 1 on**, line 2 the other one. Choosing **One** in line 2's editor brings that editor to line 1. |
| **Outputs** | Both lines on both: the two lines are added into both outputs. Line 1 left, line 2 right: each line has an output of its own (the left side of a stereo effect). |
| **Edit line 2** | The editor connects to the other line. It finds line 2 on its own too, as the same Pi with `:5157` after its name. |
| **Line 1 name**, **Line 2 name** | A name for each line, Guitar and Mic for example, kept on the Pi: the editor shows it in its switch of the lines and over each line's chain. |

### Both chains in view

With two lines the editor shows both chains, line 1 above line 2, each with its line's name and its preset over it.

In the Windows program both lines are live. The program edits each line with an editor of its own, in the same window, so the two chains look the same and follow their lines at once, whatever changes them: MIDI, or a vocal preset that a guitar preset calls up. Click any block of either chain and it is selected straight away, with its knobs below it; the presets and scenes beside it are then that line's. Nothing reconnects, and changes you have not saved stay with their line until you save them; when you close the program it asks about both lines. The switch of the two lines in the header, beside the device, and **Edit line 2** in the settings do the same as a click.

A line that another editor holds, a phone for example, is shown as a strip under the chain instead: its name, its preset, its blocks in their order with their splits, dark when they are off, read every two seconds without taking it from that editor.

In the Android app the line it edits is the chain as always, and the other line is that strip. Tap the strip to edit that line, or tap one of its blocks to edit it with that block selected; the app connects to the other line, which takes a moment. Changes you have not saved stay on the Pi, playing as they are, but the app no longer has them to remind you of when you come back: it asks before it switches, so you can save first.

The Pisound has one gain knob for both inputs, and no phantom power: a microphone needs a preamplifier of its own. MIDI goes to both lines, so give each line its own MIDI channel in its MIDI settings.

### A vocal preset for each guitar preset

The two lines keep their own presets, so one vocal preset can serve many guitar presets. A guitar preset can call up a preset of line 2 by itself: in the editor connected to line 1, open the preset's menu and choose **Vocal preset**. A scene's menu has the same choice. When that preset or scene is engaged, from the editor, MIDI or anything else, line 2 loads the vocal preset you chose; a preset or scene with none leaves line 2 as it is. The Pi keeps these links and follows them with no editor open.

## MIDI

With a **MIDI device** chosen, program changes choose presets and controllers do what they do on the pedal: see [MIDI mapping and feedback](midi.md). The Pi also sends its own changes to the device's MIDI output, as the pedal does over its port: the preset, the scene, the bypass, the blocks and the tuner, so a controller's lights follow it. When the device is chosen it gets the whole state at once. A device with no MIDI output is only heard.

## As many blocks as the Pi takes

On the Pi a chain has none of the pedal's limits on blocks: no sixteen in all, no ten before or after the AMP block, no three splits on a side, as many AMP blocks, IR blocks and effects as the Pi's processor and memory take. The editor's processor meter shows what is left.

- **More AMP blocks.** Add **Capture (NAM/AM)** among the amps, anywhere in the chain, in a branch of a split too. Each one is the AMP block, with its capture from your library, its input trim and calibration, its gain and tone, and its bypass: select it and its panel is its own.
- **Captures you add to the library** go into it without changing what an AMP block plays; replacing the capture an AMP block plays changes that block, as on the pedal.
- **Moving an AMP block** takes its capture, its tone and its bypass with it.
- **Splits** have no count either, and any block goes in a branch: two AMP blocks side by side, each with its own effects before and after it. A split that holds an AMP block mixes its branches as any split does, with its levels, its crossover and its even gain.
- **MIDI and AMP blocks.** In the MIDI map, a block switch can name any AMP block of the chain; the **Amp** controller of the MIDI settings switches the first one. Where a split holds an AMP block, the **Blocks** controllers do not reach the blocks that share its pedal's worth of the chain (below): give those a map entry or a knob.
- **Preset files and backups** keep every AMP block with its capture, named by the capture's name and size, as an IR block keeps its IR. Imported on the Pi, a file's chain comes in whole, however long.
- **How it is done.** The Pi plays the chain as several pedals' worth of HyperRig one behind the other, in stereo between them and without losing anything at the joins; the editor lays the chain over them by itself. A branch that holds an AMP block is played by pedals' worth of its own, inside the split, in the same moment of sound: nothing is added to the delay. A Raspberry Pi 4 plays six AMP blocks at once. Presets and scenes are saved and loaded across the whole chain, a MIDI program change loads all of it, and MIDI's controllers, knobs and map reach every block of the chain, past the sixteenth too (the **Blocks** controllers go on one a place).
- **On a pedal.** A preset with more than a pedal holds, loaded on a pedal, plays only what fits there.

## From a phone

The [Android app](android.md) reaches the Pi over your Wi-Fi, not over Bluetooth. Tap **Connect**: the app looks for a Pi on the Wi-Fi first and connects to the one that answers, and looks for a pedal over Bluetooth when none does. The device menu in the header has **Use a pedal over Bluetooth**, which the app keeps as your choice until you choose a Pi there again.

## What is different from the pedal

| On the Pi | Why |
|---|---|
| No footswitches, lights or battery | The Pi has none: play it with MIDI. |
| No Bluetooth, no USB audio, no processor speed test | Those are the pedal's hardware; the editor does not show them for a Pi. |
| **pitchpro** and **spectral** can sound slightly different | They use a part of the pedal's chip that the Pi does not have; the Pi does that work in software, close to the chip but not identical. |
| No limit on blocks | The Pi's processor and memory are the only limits: see above. Each pedal's worth of the chain has about 3.5 MB of memory for its effects, where the pedal has about 120 KB. |

## If it does not connect

- **The editor does not find the Pi**: the Pi and the computer or phone have to be on the same network, and some networks do not pass the editor's search (a guest Wi-Fi, for example). In the app, the box that asks to connect then offers to type the Pi's name, `hyperrig.local`, or its address; your router shows the address.
- **The Raspberry Pi is in use by another editor**: one editor at a time. Disconnect the other one.
