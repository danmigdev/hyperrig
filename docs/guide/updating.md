# Updating HyperRig

A pedal that has an older HyperRig is updated by the newer program. Your presets stay.

## Update

1. Download the newest release from the project's [releases](https://github.com/danmigdev/hyperrig/releases), extract it, and start its `HyperRig.exe`.
2. Connect the pedal by USB, straight to the computer.
3. The program says **Update your pedal?** Press **Update now**, then **Update HyperRig**.
4. It takes about two minutes. Leave the cable and the power alone.

Until the pedal is updated, the editor only looks: it reads the pedal and changes nothing.

A pedal with another build of the same or of an older version is offered the update. One with a newer version is not offered an older one: use the newest program.

## One firmware since 1.3.0

Since 1.3.0 there is one HyperRig, which also plays a phone's music over Bluetooth. A pedal with either firmware of an earlier version updates to it, with its presets, captures and IRs kept, and the program no longer asks which firmware to install.

::: tried
One pedal went from one build of 1.3.0 to the other and back with its presets kept each time. The update from each firmware of 1.2.0 was tried on that pedal with a program the release's builder made of a development version of 1.3.0: one question, about 35 seconds, and the presets, the settings and the processor's speed were as before. The program of the release itself then took that pedal from a development build of 1.3.0 to 1.3.0 in half a minute: the pedal started, and its presets, its settings and the processor's speed read back as before; nothing was played in that trial. Not tried: the update from 1.2.0 with the program of the release itself, and one on a pedal that still has an older HyperRig.
:::

## Updates that take longer, once

Some updates give the pedal a new loader, and for that the original firmware comes back for a moment. Your presets, captures and IRs stay. Such an update needs the copy of the original firmware that was saved on the computer HyperRig was installed with: **use that computer**. Later updates are plain ones.

| Update | What happens once |
|---|---|
| The first update to 1.2.0 | It takes longer than usual, up to about five minutes: the new loader widens the part of the flash HyperRig may use |
| The first update to 0.6.0 | It goes once through the original firmware, by itself, for more room |

The program says so before it starts such an update: *This time it takes about five minutes*. On one pedal the first update to 1.2.0 went this way from HyperRig 1.1.1 in about a minute and a half, and the presets stayed.

If the power or the cable goes on the way, the program goes on from where it stopped: see [troubleshooting](troubleshooting.md#an-installation-or-an-update-was-interrupted).

## Ten banks, since 0.7.0

From 0.7.0 on, 11A and 11B keep HyperRig's own settings, and there are ten banks. Presets that were there move into the first free slots the first time you press **Save to pedal**, with their names and scenes; nothing is written over. With no free slot, free one, then press **Save to pedal** again.

## The Android app

The app of a release is for the firmware of that release: after the pedal is updated, install the app of the same release ([Android app](android.md)).

## What is new in each release

The project's [change list](https://github.com/danmigdev/hyperrig/blob/main/docs/CHANGES.md) has every release.
