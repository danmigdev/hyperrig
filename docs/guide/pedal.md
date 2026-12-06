# On the pedal

What the three footswitches and the wheel do when no computer is connected. This is how the pedal comes; [Footswitches](footswitches.md) in the editor changes what A, B and C do.

## The switches

| Do | What happens |
|---|---|
| A, B or C | That preset of the bank |
| The same again | Bypass |
| A, B or C held one second | Saves there |
| A+B | The bank before |
| B+C | The next bank |
| B+C held one second | Tuner; a tap closes it |
| A+B held three seconds | Bluetooth on, and for one minute a computer may unlock editing over Bluetooth (the lights pulse blue). A pedal that [started without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) restarts with it |
| A+B held six seconds | Bluetooth off |
| The wheel | Volume; in the editor it can be switched off |

## Presets and banks

There are 30 presets, 1A to 10C: ten banks of three. A+B and B+C step through the banks, and A, B and C choose the preset of the bank.

## The battery

The editor shows the battery at the top. Under a tenth of the battery, the light of the preset flashes every eight seconds.

::: note
In the original firmware the pedal switches itself off three minutes after the battery is empty; HyperRig does not. Headphones, charging and very long sessions were not tried ([what was tried](platforms.md)).
:::

## Bluetooth from the pedal

Holding A and B for three seconds turns Bluetooth on and opens one minute in which a device may pair or be let in: a computer for [the editor](bluetooth-editor.md), a [MIDI controller](bluetooth-midi.md), or a phone for [its music](bluetooth-audio.md). Holding them for six seconds turns Bluetooth off: the radio at once, without a restart, and the memory it takes stays taken.

A pedal that was [started without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth), to have its memory for the sound, restarts with Bluetooth when A and B are held for three seconds and let go, and its lights then pulse blue for one minute. Take your feet off the switches for that restart: a pedal that starts with a switch held goes to its update mode instead of playing, and switching it off and on again without touching them brings it back.

## More than this

- [Footswitches](footswitches.md): Stomp, Scenes, or your own action on each switch and on the pairs.
- [Stage view](stage-view.md): the same switches as large tiles on a screen.
- [MIDI](midi.md): a controller or a program in place of the switches.
