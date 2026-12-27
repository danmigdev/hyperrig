# The editor

The Windows editor finds the TANK-MINI over USB and the [Raspberry Pi](raspberry-pi.md) on your local network. Use the device menu to switch between them. The toolbar adapts to the connected device.

![The editor: the top bar with levels and room, the presets at the left, the scenes and the chain in the middle, the chosen block below](images/editor.png "The editor with a simulated pedal.")

## The parts of the window

- **The top bar:** the input and output levels, how much room is left for blocks (**Pedals** and **Mem**, see [CPU and memory limits](limits.md)), the gear for the [settings](#settings), the battery, and the menu of the connection.
- **Presets**, at the left, in banks of three. **+** makes a new, empty one; the buttons beside it save presets to files and load them back.
- **The preset's name and its scenes**, above the chain ([scenes](scenes.md)).
- **The line of the saving**, under the name: whether the preset is saved, **Undo**, **Redo** and **Save**.
- **The chain**, in the middle: the blocks from the input to the output ([chains and blocks](chains.md)).
- **The toolbar above the presets** has **Tuner**, **Guitar** ([guitar profiles](guitar-profiles.md)), **Footswitches** ([footswitches](footswitches.md)) and **Stage** ([stage view](stage-view.md)).
- **Under the chain** you can choose **Mono** or **Stereo** and set the tempo with **Tap**.
- **The chosen block**, below: its knobs, its path and its switch.

**Ctrl +** and **Ctrl -** make everything larger and smaller.

## Saving

The line under the preset's name says whether it is saved, and where **Save** writes; Ctrl+S does the same. **Discard** goes back to what is saved. **Save as** keeps it in another slot, with its name: use it for a copy, or for a new preset that has no slot yet.

![Save this preset: a name and a slot](images/save-to.png "Where a new preset is saved: its name and a free slot. Simulated pedal.")

![The preset My first in slot 2A: the line under its name says Saved in 2A](images/first-preset-saved.png "A preset that is saved, with a simulated pedal.")

## Undo and redo

**Undo** and **Redo** beside the save line, or Ctrl+Z and Ctrl+Y, take back what you changed in a preset, a step at a time: a knob turned, a block switched, added, moved or taken away, another capture. Nothing is saved by it: the save line still says what is not saved. Another preset starts anew.

A block added is taken away again, and one taken away is added again in its place, as you would do it yourself, so the preset stays the one it is; the sound stops for a moment meanwhile.

## Names

The pencil beside the preset's name and the one beside the scenes rename them; Enter keeps the new name, Esc leaves the old one. A preset has up to 23 letters, a scene up to 15, plain letters and digits. A new preset, or one from a file, can be named before it is saved.

## Knobs

Drag them, or turn the wheel over them; Shift makes both fine. A click on the value under a knob lets you type it, in its unit (ms, Hz or kHz, dB, %) or one of its words (Off); Enter sets the nearest value the knob has, Esc leaves it. With the keyboard, the arrows move a knob, Shift and the arrows by its finest step.

## Tempo and tuner

**Tap** the tempo or type it. **Tuner** shows the note.

![The tuner: a large note, with flat at the left and sharp at the right](images/tuner.png "The tuner, with a simulated pedal.")

The tuner needs 7 KB of the memory that the effects share. Beside a preset that leaves less it has none, and the editor says so.

## Settings

The gear at the top right opens six categories. Choose one instead of scrolling through all the settings.

| Category | What is there |
|---|---|
| Sound | Global EQ, input filters, output limiter, tails and smooth scene changes ([levels and global settings](levels.md)) |
| Controls | Footswitches and lights, MIDI channels and message mapping ([footswitches](footswitches.md), [MIDI](midi.md)) |
| Connections | USB audio, when the connected pedal supports it ([USB recording and playback](usb-audio.md)); over the cable, whether the pedal starts with Bluetooth ([a pedal without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth)) |
| Presets | Back up or restore the pedal; earlier versions of presets on this computer ([backups and copies](backup.md)) |
| App & help | Keyboard shortcuts, the tour, support links and TONE3000 account options when available |
| Maintenance | Firmware installation, update and restore in the desktop program; the processor's speed; audio-engine controls and diagnostics ([processor speed test](processor-speed.md)) |

![The settings with the category Sound chosen](images/settings-sound.png "The settings, category Sound, with a simulated pedal.")

**Save to pedal** and the unsaved-changes indicator stay visible in every category. Changing categories neither saves nor undoes your changes. Closing still offers to save, discard or continue editing. App-only options remain on this computer.

## What is kept where

- **On the pedal:** the presets with their scenes, the captures and cab IRs, and the settings that **Save to pedal** keeps.
- **On this computer:** copies of your presets, the last five versions of each ([backups and copies](backup.md)), your own footswitch actions that Custom brings back, and the copies of the whole pedal that the installer made.
