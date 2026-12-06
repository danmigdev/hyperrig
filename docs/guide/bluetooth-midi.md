# MIDI over Bluetooth

The pedal is a Bluetooth MIDI device: a wireless MIDI controller, or a MIDI app on a phone, a tablet or a computer, plays it with the same messages as over the cable, and the pedal sends its changes back the same way.

## Pair a controller or an app

1. Turn Bluetooth on at the pedal: hold A and B for three seconds. Its lights pulse blue for one minute.
2. Within that minute, connect from the controller or the app, where the pedal shows as **HyperRig** and four characters, and let it pair.
3. From then on it connects by itself whenever Bluetooth is on at the pedal, and gets the whole state of the pedal when it does.

Only a device that has paired is heard and told anything.

::: note A pedal that started without Bluetooth
Since 1.3.0 a pedal can [start without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth), to have its memory for the sound; nothing reaches it over Bluetooth then. Hold A and B for three seconds and let go: the pedal restarts with Bluetooth when the switches are up, and its lights then pulse blue for one minute, in which a device may pair or be let in. Take your feet off the switches for that restart: a pedal that starts with a switch held goes to its update mode instead of playing, and switching it off and on again without touching them brings it back.
:::

## Controllers that ask to pair each time

Many controllers ask to pair each time they connect. The pedal remembers the last four controllers that paired within the minute, and lets them pair again by themselves; it keeps this with HyperRig's settings (on a pedal where those were never saved, **Save to pedal** keeps it).

Such a controller only plays the pedal: it cannot change its settings as the editor does. The pedal keeps a controller's link for as long as the controller keeps it.

## The same settings as the cable

The settings of **MIDI** in the editor, and your own messages, are the same for the cable and for Bluetooth: see [MIDI mapping and feedback](midi.md). MIDI over the cable need not be on for MIDI over Bluetooth.

## Forget every device

**Forget phones and computers…**, in the menu of the connection of the editor, forgets the controllers too. Each then pairs again in the minute after A and B were held.

## With the editor

While a controller is connected over Bluetooth, the editor connects by the cable: the pedal has one such connection at a time.

## For makers of controllers and apps

The service, the characteristic, pairing and the sizes of packets are in the [MIDI reference](midi-reference.md#over-bluetooth).

::: tried
MIDI over Bluetooth was tried with one wireless controller.
:::
