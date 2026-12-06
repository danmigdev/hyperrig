# The editor over Bluetooth

The program can edit the pedal over Bluetooth, without the cable, on a computer that has Bluetooth. The [Android app](android.md) is the editor over Bluetooth on Android.

## Connect

1. Turn Bluetooth on at the pedal: hold A and B for three seconds. Keep the pedal near the computer.
2. In the program, press **Connect via Bluetooth**. It is on the screen shown when nothing is connected, and in the menu of the connection, which also has **Connect via USB** to go back to the cable.
3. The pedal shows as **HyperRig** and four characters; when there are several, the program asks which one.

::: picture-to-be-made
The menu of the connection with Connect via Bluetooth, Connect via USB, Let another device in and Forget phones and computers. The picture tool runs without any Bluetooth, so the menu has no such entries there.
:::

While it connects, the program says so, and how far it is: over Bluetooth it may take up to half a minute, and when a connection does not come at once the editor tries again by itself.

## Unlock editing

Editing is locked until the pedal lets the computer in.

- A computer that was connected once with the cable is let in at once.
- Otherwise the editor says **Editing is locked** and only looks, with a bar across the top: hold A and B on the pedal for three seconds, let go, and within one minute press **Unlock editing**. The pedal's lights pulse blue during that minute.
- Connecting within that minute unlocks it by itself.

The computer then stays unlocked; the pedal keeps up to four.

::: picture-to-be-made
The editor over Bluetooth with the bar Editing is locked and the button Unlock editing. It needs a Bluetooth connection, which the picture tool does not simulate.
:::

In the menu of the connection, **Let another device in** opens the same minute from a computer that is in, and **Forget phones and computers…** makes every phone pair again and every computer be let in again.

## What works, and what needs the cable

Everything the editor does over the cable it does over Bluetooth, except:

- **Level volumes**;
- updates of the firmware.

They need the cable.

While a device is connected over Bluetooth the pedal has less time for the blocks: a heavy preset that fits over the cable may have a block eased or switched off, and the editor says which.

## When the link goes

- The pedal ends a link when the editor disconnects, and a link on which nothing came for 90 seconds, so that a computer that keeps it after the program has closed does not hold the pedal.
- When the link is lost, because the pedal was turned off or went out of reach, the editor reconnects by itself for three minutes.
- The program starts the way it was connected last: over Bluetooth, even with the cable in for power, and over the cable when the pedal is not found over Bluetooth.

## One connection at a time

While a [MIDI controller](bluetooth-midi.md) is connected over Bluetooth, the editor connects by the cable: the pedal has one such connection at a time.

## A pedal without Bluetooth

A pedal that is only used on the cable can start without Bluetooth, and the memory Bluetooth takes then goes to the sound: on the pedal it was measured on, 16 KB more room for effects and 18 KB more free memory.

1. Connect the pedal with the USB cable and open the editor.
2. In the settings, **Connections**, **Bluetooth**, **When the pedal starts**: **Off**, and answer **Turn off and restart**.
3. The pedal restarts, which takes a few seconds and stops the sound meanwhile. The editor finds it again by itself.

While it is off, nothing reaches the pedal over Bluetooth: not the editor or the [Android app](android.md), not a [MIDI controller](bluetooth-midi.md), not [music from a phone](bluetooth-audio.md).

To have Bluetooth again, choose **On** in the same place, or hold A and B on the pedal for three seconds: the pedal restarts with it. Devices it already knew find it again; for a new one, hold A and B for three seconds once more after that restart. A preset made while Bluetooth was off can need the room it had then, and lose an effect when Bluetooth is back.

::: note
Holding A and B for six seconds is something else: it turns the radio off at once, without a restart, and the memory stays taken.
:::

::: tried
Editing over Bluetooth was tried on one Windows computer with its USB Bluetooth adapter. Starting without Bluetooth, and with it again, was tried on one pedal over the cable from the editor; holding A and B to bring it back was not tried on the switches themselves yet.
:::
