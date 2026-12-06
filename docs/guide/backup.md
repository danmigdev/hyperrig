# Backups and copies

There are four kinds of copies, each for another purpose. Know which is which before you need one.

| Copy | What is in it | Where it is | What it is for |
|---|---|---|---|
| Preset files | One preset, or all of them | Where you save them | Keeping, sharing, moving presets |
| A backup of the pedal | The presets, the captures and cabs with the slot each is in, and the settings | One file, where you save it | Putting HyperRig's contents back |
| Earlier versions | The last five versions of each preset | On this computer, made by the program | Going back to how a preset was |
| The copies of the whole pedal | The whole pedal, as the installer saved it before it changed anything | `%APPDATA%\HyperRig\pedals` | [Restoring the original firmware](recovery.md) |

## Preset files

The buttons above the list of presets save one preset, or all of them, to a file, and load them back: all at once, each to the slot it came from, or one, which you then save where you want it.

## A backup of the whole pedal

In the settings, **Presets**, **Back up the pedal…** puts everything in one file: the presets, the captures and cabs with the slot each is in, and the settings. It loads each preset, so the sound is muted for a moment, and nothing on the pedal is changed.

![The settings, category Presets: Earlier versions, Back up the pedal and Restore a backup](images/settings-presets.png "Backups in the settings, with a simulated pedal.")

**Restore a backup…** puts back what you tick:

- what the pedal has already is not sent again;
- what is not in the file stays, unless you tick that it should be erased;
- it offers a backup of the pedal as it is now first;
- MIDI over USB stays on or off as it was.

Import also takes the file.

::: note
A backup with presets in 11A or 11B, which were preset slots before 0.7.0, says so when it is restored: load those from the file into another slot.
:::

## Earlier versions of a preset

While the pedal is connected by the cable, the program keeps a copy of each preset on this computer, as the pedal stores it, with its scenes; the last five versions of each, a new one after each save. Nothing is loaded for it and nothing is heard.

In the settings, **Presets**, **Earlier versions…** puts one back into its slot or into a free one.

These copies are kept on the computer that made them, not on the pedal.

## The copies of the whole pedal

Before the installer changes anything, it saves the whole pedal on your computer and checks the copy. The copies are in `%APPDATA%\HyperRig\pedals`.

- **Keep them.** They are the way back to the original firmware, with its amps, cabs and presets.
- They are only for this pedal. **Do not send them to anyone**, and do not attach them to an issue.
- Some updates need them too, on the computer HyperRig was installed with ([updating](updating.md)).

What is on the pedal is saved there as well before a job, but the program has no button that puts that copy of your HyperRig presets back: export your presets, or back up the pedal, yourself.

## Before you restore the original firmware

**Export your HyperRig presets first**, or back up the pedal, if you want them again: restoring the original firmware takes HyperRig's presets away ([recovery](recovery.md)).
