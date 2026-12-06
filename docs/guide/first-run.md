# First run: from the copy of your pedal to your first preset

This page goes once through everything a new pedal needs: the program, the copy of the pedal, the installation, the editor, and a first preset saved on the pedal. Give it a quarter of an hour.

## 1. What you need

- A **TANK-MINI** with the original firmware **011**. If it has another original firmware, update it to 011 with M-Upgrade first. TANK-G and TANK-B need other firmware: do not use this one on them.
- A **Windows 10 or 11** PC, 64 bit.
- A **USB cable that carries data**. A cable that only charges does not work.

::: warning
Installing HyperRig replaces the firmware of the pedal, at your own risk and without any warranty. Read [what was tried](platforms.md) first if you want to know how far it was tested.
:::

## 2. Download and start the program

1. From the project's [releases](https://github.com/danmigdev/hyperrig/releases), download `HyperRig-<version>-Windows-x64.zip` of the newest release.
2. Right-click it, **Extract all**, and start `HyperRig.exe` in the folder that comes out. Keep the folder together; nothing is installed on the computer, and no administrator rights or drivers are needed.
3. The program is not signed. If Windows says it protected your PC: **More info**, then **Run anyway**. `SHA256SUMS` beside the download says whether the file is whole.

## 3. Connect the pedal

Close M-Upgrade, music programs and other editors. Connect the pedal **straight to the computer, not to a hub**, and switch it on. The program finds it by itself.

![The installer asks for the pedal: plug in your TANK-MINI](images/install-search.png "The installer waits for a pedal (simulated here).")

## 4. Install: the copy comes first

1. Press **Install HyperRig on a pedal** in the bar, or the gear, **Firmware**, **Install, update or restore**. The program says which firmware the pedal has: **Ready for HyperRig** on a pedal with the original firmware.
2. Press **Install HyperRig**, and **Install** when it asks.
3. The program first **saves the whole pedal** on your computer and checks the copy, then **writes HyperRig**, then **checks every byte**. It takes about two minutes. **Leave the cable and the power alone.**
4. When it says **HyperRig is on your pedal**, press **Open the editor**.

![Four steps of the installation: ready for HyperRig, the question, saving the pedal, and HyperRig on the pedal](images/install-steps.gif "The installation in four pictures, with a simulated pedal: ready, the question, the pedal being saved, done.")

**Only save a copy**, under the button, saves the pedal and installs nothing: the program then says that the copy is whole and reads back from this computer.

::: note Keep the copies
The copies are in `%APPDATA%\HyperRig\pedals`. They are the way back to the original firmware, and they are only for this pedal. Keep them, and do not send them to anyone.
:::

HyperRig keeps its presets where the original firmware has its amp models, cabs and presets. All of that is in the copy, and comes back when you [restore the original firmware](recovery.md).

## 5. Open the editor

On a pedal with no HyperRig presets yet, the editor first adds three to start with: **Clean**, **Crunch** and **Lead**, in 1A to 1C, with HyperRig's own cab. Plug in your guitar and play them: on the pedal, A, B and C choose the three presets of the bank.

The first time, the editor offers a short tour of its parts. **Skip tour** leaves it; **Take the tour**, in the settings under **App & help**, starts it again.

![The first step of the tour points at the top bar: the pedal is connected, with the levels and the room for effects](images/tour.png "The tour of the editor, with a simulated pedal.")

## 6. Make your first preset

1. Press **+** above the list of presets (**New blank preset**). The line under the name says **Not saved · new preset, without a slot yet**.
2. Press **+** in the chain and choose a block from the list: a compressor, a delay, a reverb. Drag a block to move it. The amp is a block too: a NAM capture, chosen in [its library](captures-and-irs.md).
3. Click a block to see its knobs below, and turn them while you play.
4. Press **Save to…**, type a name, choose a free slot, and press **Save**. The line now says **Saved in** and the slot.

![Five steps: an empty new preset, the list of blocks, three blocks in the chain, the name and the slot, and the preset saved in 2A](images/first-preset-steps.gif "A first preset in five pictures, with a simulated pedal: new, the list of blocks, a chain, where to save, saved.")

From now on **Save** (or Ctrl+S) writes your changes, **Discard** goes back to what is saved, and **Undo** takes back one step. On the pedal itself, holding A, B or C for one second saves the sound to that switch's preset.

## 7. Keep what you made

- Export your presets to a file with the buttons above the list, or put the whole pedal in one file with **Back up the pedal…** in the settings. See [backups and copies](backup.md).
- Read [on the pedal](pedal.md) for what the switches do without the computer.

## Where to go next

- [Chains and blocks](chains.md) and [scenes](scenes.md), to build sounds.
- [Footswitches](footswitches.md) and the [stage view](stage-view.md), to play them.
- [Troubleshooting](troubleshooting.md), if the pedal is not found or an installation was interrupted.
