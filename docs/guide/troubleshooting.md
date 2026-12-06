# Troubleshooting

Find what you see, then do what it says. If it is not here, [open an issue](https://github.com/danmigdev/hyperrig/issues/new/choose): the last part of this page says what to send.

## The pedal is not found

![The editor without a pedal: Pedal disconnected, plug it in over USB and click Connect](images/not-connected.png "The editor before a pedal is connected (here, before the simulated one is).")

- Try another cable, one that carries data, and another USB port of the computer itself, not a hub.
- Close every program that uses the pedal: M-Upgrade, music programs, other editors.
- Switch the pedal off and on.
- Over Bluetooth: turn Bluetooth on at the pedal (A+B held three seconds) and keep it near; the editor tries again by itself ([the editor over Bluetooth](bluetooth-editor.md)).
- A pedal that [started without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) is found over the cable only, until it is started with Bluetooth again.

## The editor only looks

The pedal has another version of HyperRig than the program. [Update it](updating.md): until then the editor reads the pedal and changes nothing.

Over Bluetooth, **Editing is locked** means the pedal has not let this computer in yet: hold A and B on the pedal for three seconds, let go, and within one minute press **Unlock editing**.

## An installation or an update was interrupted

The program says **Let's finish the job**: press **Continue**. You can continue now or later: the pedal waits.

If the pedal does not start after an installation: connect it straight to the computer, switch it off and on, and open the program. If it says **Let's finish the job**, press **Continue**. If it does not find the pedal, keep the copies in `%APPDATA%\HyperRig\pedals` and [open an issue](https://github.com/danmigdev/hyperrig/issues/new/choose). The chip has an update mode of its own, but this program has no way into it, and nothing here is guaranteed.

## What the installer says

| It says | What to do |
|---|---|
| **The pedal went away** | Plug it back in, straight into the computer: it goes on from where it stopped |
| **Something else is using it** | Close other programs that use the pedal, such as M-Upgrade or a music program, then try again |
| **The pedal did not take it** | Its firmware did not accept the update. Switch the pedal off and on, then try again |
| **The copy was not kept** | The computer did not keep the copy of the pedal. Check that about 10 MB are free, then try again; if it happens twice, open Details and report it |
| **This copy did not match** | The pedal answered differently twice. Try another USB port or cable, then try again |
| **This version is not known yet** | The pedal has another original firmware. HyperRig is installed from 011: put 011 on it with M-Upgrade, then come back |
| **M-Upgrade is at work** | An update of the original firmware is not finished. Finish it with M-Upgrade, then come back |
| **There is no backup here** | The original firmware of this pedal was not saved on this computer. Use the computer it was installed with |
| **This update needs its copies** | Once, this update goes through the original firmware, and both copies, of the original and of HyperRig, have to be on this computer. Use the computer HyperRig was installed with |
| **Begun on another computer** | The pedal was being updated from another computer, which has its backup. Continue there |
| **Your pedal is ahead of this program** | The pedal has a newer HyperRig than the program. Use the newest program |
| **This copy of HyperRig is damaged** | Download the program again |
| **This pedal is different**, **Unrecognized flash memory**, **Flash memory identification failed**, **Not safe to continue** | Nothing is written. Open Details and report it; for an unrecognized flash memory, include the flash ID |
| **That did not work** | Try again; if it happens twice, open Details and report it |

Under each of these the installer also says whether anything was changed on the pedal.

## A preset does not sound whole

- **A block was eased or switched off (CPU overload):** the pedal ran out of time; the editor says which block, and says when music is playing over Bluetooth, which takes some of the time for effects. **Turn it on** switches it on again. Take a block away, or see [CPU and memory limits](limits.md).
- **A block is left out when the preset loads:** the pedal had no memory or no time for it; the editor says which block, whoever loaded the preset. While music plays over Bluetooth it takes some of the time for effects: stop the music and load the preset again.
- **Loading a capture or a cab IR, or saving a preset, is refused:** the memory is used up. What takes how much is in [CPU and memory limits](limits.md#memory).
- **It fits over the cable and not over Bluetooth:** while a device is connected over Bluetooth the pedal has less time for the blocks.
- **An effect is missing since Bluetooth is back:** a preset made while the pedal [started without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) can need the room it had then, and lose an effect when Bluetooth is back.
- **Less memory than before:** [USB audio](usb-audio.md) keeps 10 KB of the pedal's memory while it is turned on; turn it off when you do not record or play along.
- **The tuner does not open:** it needs 7 KB of the memory that the effects share; the editor says when there is none.
- **A block of a newer HyperRig is missing:** an older HyperRig leaves out the blocks it does not have ([trying sounds](trying-sounds.md#presets-of-another-hyperrig)).

## Nothing reaches the pedal over Bluetooth

Since 1.3.0 a pedal can start without Bluetooth, to have its memory for the sound. While it is off, nothing reaches the pedal over Bluetooth: not the editor or the Android app, not a Bluetooth MIDI controller, not music from a phone.

- Hold A and B on the pedal for three seconds and let go: the pedal restarts with Bluetooth when the switches are up, and its lights then pulse blue for one minute, in which a device may pair or be let in. Take your feet off the switches for that restart: a pedal that starts with a switch held goes to its update mode instead of playing, and switching it off and on again without touching them brings it back.
- Or, over the cable, choose **On** in the settings under **Connections**, **Bluetooth**, **When the pedal starts**. This way was tried on a pedal; the hold of A and B as it is now was not tried on one yet ([what was tried](bluetooth-editor.md#a-pedal-without-bluetooth)).

A+B held six seconds is something else: it turns the radio off at once, without a restart, and the memory stays taken. A+B held three seconds turns it on again.

More is in [a pedal without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth).

## MIDI over USB turned itself off

When MIDI over USB is turned on, the pedal leaves the computer for a moment and comes back with the MIDI port. When the editor does not find it again, the pedal turns it off by itself. Try again with the pedal straight on the computer.

## USB audio is not there

- Since 1.3.0, turning USB audio on restarts the pedal, which takes a few seconds and stops the sound meanwhile; the editor finds it again by itself. It stays on through restarts until you choose **Off**.
- When a computer does not take the sound card, the pedal goes on without it until it is started again.
- Before 1.3.0, USB audio was off again every time the pedal was switched off.

More is in [USB recording and playback](usb-audio.md).

## A controller is not heard

- Over USB, the controller has to reach the pedal through a computer or a USB MIDI host: a controller plugged into the pedal itself is not heard.
- Over Bluetooth, only a device that paired in the minute after A and B were held is heard ([MIDI over Bluetooth](bluetooth-midi.md)). A pedal that started without Bluetooth hears none: see [above](#nothing-reaches-the-pedal-over-bluetooth).
- Check the channel the pedal receives on, in the settings under **Controls**.

## Music from a phone breaks up, or the effects go

- The pedal keeps a reserve of about 90 ms for a phone that streams. If the music still breaks up, bring the phone close to the pedal, turn its Wi-Fi off and play a song stored on it.
- At the standard processor speed a capture with music leaves the effects no time: run the [processor speed test](processor-speed.md).
- A phone can only pair in the minute after A and B were held for three seconds.
- After the pedal was off the phone does not come back by itself: hold A and B for three seconds again, and within the minute choose the pedal's entry with the headphones on the phone.
- A pedal that started without Bluetooth plays no music from a phone: see [above](#nothing-reaches-the-pedal-over-bluetooth).

More is in [music from a phone](bluetooth-audio.md).

## After the processor speed test the pedal stops or sounds wrong

Choose **Standard speed** in the settings under **Maintenance** ([processor speed test](processor-speed.md)).

## Next preset or next scene does nothing

Since 1.3.0 a step to the next or the previous preset or scene goes to another one that is there. With one preset, or with one scene, there is no other, and the step does nothing: what plays is not loaded again. A pair set to **Next bank** or **Previous bank** does nothing when the same place in that bank has no preset ([footswitches](footswitches.md#steps-the-next-and-the-previous-preset-or-scene)).

## Windows says it protected your PC

The program is not signed: **More info**, then **Run anyway**. `SHA256SUMS` beside the download says whether the file is whole.

## Report an issue

Bugs and wishes go to the [issue tracker](https://github.com/danmigdev/hyperrig/issues), in English. In the editor, **Report an issue on GitHub** opens the form; nothing is sent by itself.

- Say what happened and what you expected, the steps, the pedal, how it is connected, your Windows, and the version of HyperRig.
- **Copy diagnostics** in the editor and the files in `%APPDATA%\HyperRig\logs` help: look at them first and send only the part that matters.
- Do not attach the copy of a pedal (`%APPDATA%\HyperRig\pedals`), presets you want to keep to yourself, or captures and IRs of others.
