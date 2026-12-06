# Restoring the original firmware

The original firmware comes back from the copy of your own pedal that the installer saved before it changed anything. The pedal is then as it was when you installed HyperRig, with its amp models, cabs and presets.

## Before you start

- **Export your HyperRig presets first**, with the buttons above the list of presets in the editor, or back up the pedal ([backups and copies](backup.md)), if you want them again. Restoring takes HyperRig's presets away.
- Use **the computer HyperRig was installed with**. The copy of the original firmware is there, in `%APPDATA%\HyperRig\pedals`. On a computer without it the installer does not restore.
- Connect the pedal by USB, straight to the computer, and close other programs that use it.

## Restore

1. In the program, press the gear, **Firmware**, **Install, update or restore**.
2. Press **Restore the original firmware**, and **Restore** when it asks.
3. It takes about two minutes: the program saves the pedal, writes the original, and checks every byte. **Leave the cable and the power alone.**
4. When it says **The original is back**, the pedal is as it was, with its amp models.

HyperRig can be installed again afterwards, as the first time ([first run](first-run.md)).

## What comes back

The original firmware comes from the pedal's own copy, the latest one made from an original firmware: the application and the whole user area, with the amp models, cabs and presets. No stock firmware is in HyperRig: without the copy of your pedal there is nothing to restore from.

Restoring also puts the pedal's partitions back as the original has them, where HyperRig had widened the part of the flash it may use (since 1.2.0).

## What a copy is needed for

| On this computer | What the installer does |
|---|---|
| The copy of the original firmware of this pedal | It restores the original |
| No copy | It does not restore: use the computer HyperRig was installed with |
| An installation that another computer began | It does not finish it: continue on that computer, which has the backup |

Keep the folder `%APPDATA%\HyperRig\pedals`. It is only for this pedal: do not send it to anyone.

## If the restore is interrupted

If the cable or the power goes, connect the pedal straight to the computer, switch it off and on, and open the program. It says **Let's finish the job**: press **Continue**. The pedal waits until then, also when it is switched off and on.

More cases are in [troubleshooting](troubleshooting.md).

## What was tried

::: tried
On one TANK-MINI the installer saved the whole pedal from the original firmware 011, installed HyperRig, updated it several times and brought the original back byte for byte. No second pedal was tried.

Finishing an interrupted job after the cable or the power went holds in the simulator, power cuts at each step included; it was not tried on a pedal, and nothing is promised for it.
:::

::: warning
If the pedal does not start and the program does not find it, keep the copies in `%APPDATA%\HyperRig\pedals` and [open an issue](https://github.com/danmigdev/hyperrig/issues/new/choose). The chip has an update mode of its own, but this program has no way into it, and nothing here is guaranteed.
:::
