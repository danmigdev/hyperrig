# HyperRig guide

HyperRig is firmware, an editor and an installer for the M-VAVE TANK-MINI, independently maintained and based on UltraRig. This guide goes through it one task at a time, from the first installation to playing on a stage.

![The HyperRig editor: the presets at the left, the chain of blocks in the middle, and the knobs of the chosen block below](images/editor.png "The editor with a simulated pedal.")

## Where to start

- **New to HyperRig:** follow the [first run](first-run.md), from the copy of your pedal and the installation to your first saved preset.
- **HyperRig is on the pedal already:** see [updating](updating.md), then [the editor](editor.md) and [chains and blocks](chains.md).
- **Looking for one thing:** use the search at the top (the key `/` goes there), or the list below.
- **Something is wrong:** [troubleshooting](troubleshooting.md), and the way back in [restoring the original firmware](recovery.md).

::: warning Before you install
Installing HyperRig replaces the firmware of the pedal, at your own risk and without any warranty. Before anything changes, the whole pedal is saved on your computer, and the original firmware comes back from that copy as it was. HyperRig is installed from the original firmware **011** only, on a TANK-MINI: TANK-G and TANK-B need other firmware.
:::

## What HyperRig does

- **Your own chain.** 47 kinds of blocks in series or in two paths, and a NAM amp capture between them ([chains and blocks](chains.md)).
- **30 presets, eight scenes in each.** A scene changes knobs and switches blocks without a gap ([scenes](scenes.md)).
- **Captures and cabs.** 15 NAM captures and 8 cab IRs in the pedal, from files or from TONE3000 ([captures and cab IRs](captures-and-irs.md)).
- **Your guitars.** Up to four profiles, so that every guitar meets your presets as the one they were made with ([guitar profiles](guitar-profiles.md)).
- **Your footswitches.** Presets, Stomp or Scenes, or any action on each switch and on A+B and B+C ([footswitches](footswitches.md)).
- **On stage.** A view with tiles you can read from two metres, in rows you set up yourself ([stage view](stage-view.md)).
- **MIDI both ways.** Over USB or Bluetooth, with messages of your own, and what changes on the pedal is sent back ([MIDI](midi.md)).
- **A sound card too.** Over the USB cable, to record the pedal and to play along ([USB recording and playback](usb-audio.md)).
- **Bluetooth.** The editor without the cable, MIDI, and a phone's music beside the guitar ([editor](bluetooth-editor.md), [MIDI](bluetooth-midi.md), [music](bluetooth-audio.md)).
- **The way back.** The original firmware comes back from the copy on your computer, with its amps and presets ([recovery](recovery.md)).

## Every page

::: contents
:::

## What this guide describes

This guide is written for HyperRig 1.4.0, which is in development, and ships with that release: from 1.3.0 on, each release has it as `HyperRig-<version>-guide.zip`, to be read without a network from its `index.html`. Where a thing came with a certain version, the page says so. The list of changes of every release is in the project's [change list](https://github.com/danmigdev/hyperrig/blob/main/docs/CHANGES.md).

The pictures and the short animations were made with the program itself and a **simulated pedal**. They show what the screen looks like; they are not a test of a pedal or of its sound. What was tried on a real pedal, and what was not, is in [platforms and what was tried](platforms.md).
