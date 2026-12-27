# MIDI mapping and feedback

The pedal can be a MIDI device: a controller, a switcher or a program changes its presets, scenes, blocks and knobs, and the pedal sends back what changes on it, so that the lights of a controller follow. This page is about setting it up; every number is in the [MIDI reference](midi-reference.md).

MIDI goes over the USB cable, to a computer or a USB MIDI host, and over Bluetooth ([MIDI over Bluetooth](bluetooth-midi.md)). A controller plugged into the pedal itself is not heard: the pedal is not a USB host.

## Turn MIDI on over the cable

It is off at first.

1. Open the settings, **Controls**, **MIDI**.
2. Turn it **On**. The pedal leaves the computer for a moment and comes back with the MIDI port. When the editor does not find it again, the pedal turns it off by itself.
3. Press **Save to pedal** to keep it on.

![The settings, category Controls: MIDI over USB off or on, the channels, the clock, What the messages do and Your own messages](images/midi-settings.png "MIDI in the settings, with a simulated pedal.")

On a Windows computer the port shows as **Tank-M HyperRig**. No driver is needed. The channels are there too: the pedal receives on all channels and sends on channel 1 at first.

## The messages the pedal knows

| Message | What it does |
|---|---|
| Program change 1 to 30 | Presets 1A to 10C |
| Controller 20 | Scene: 0 to 7; 8 the next, 9 the one before |
| Controllers 102 to 117 | The blocks by their place in the chain: on from 64 |
| Controllers 21, 22, 24 | Bypass, tuner, amp: on from 64 |
| Controller 23 | Tap tempo |
| Controller 7 | Volume |
| MIDI clock | Tempo |

A step (the values 8 and 9 of the scene's controller, and the next and the previous preset or scene of your own messages) goes to another one that is there. With one preset, or one scene, it does nothing: what plays is not loaded again. A preset or a scene that a message names is loaded also when it plays already ([steps](footswitches.md#steps-the-next-and-the-previous-preset-or-scene)).

## Change the numbers, and give knobs to controllers

**What the messages do…** changes the numbers, and gives up to four controllers a knob of a block each, as with an expression pedal: each turns one knob of the block at a place of the chain, from one end to the other of a range you set.

![What the messages do: a controller number for the scene, bypass, amp, tuner, tap tempo and volume, the first of the blocks, and four knobs of blocks](images/midi-map.png "What the messages do, with a simulated pedal.")

## Your own messages: learn them from the controller

Up to 24 messages of your controller, each to an action of the pedal. They come before the numbers above: a message that matches one of them does only that.

1. In the settings, **Controls**, press **Your own messages…**.
2. Press **Another message**.
3. Press **Learn**, and within ten seconds press what you want on the controller: a switch, a key, a program change.
4. Choose the action.
5. Press **Use them**, then **Save to pedal**.

![Your own messages: an entry with its kind, channel, number and value, the action, and Learn](images/midi-own.png "Your own messages, with a simulated pedal.")

The actions: a scene, a preset, the next or the preset before, a scene step, tap, a block on and off, the tuner, the amp, a block on while a key or a switch of the controller is held, a knob of a block along its way, the next bank or the bank before, the volume, the next guitar.

A program change or a controller can ask for one value only (controller 20 at 3, for example).

![Learn in three steps: an entry for the tuner, the entry listening with Press it, and the entry with the message that came: a controller on channel 6](images/midi-learn-steps.gif "Learn in three pictures, with a simulated pedal, which also stands for the controller here: before, listening, and the message learnt. No controller is played in these pictures.")

## Feedback: what the pedal sends back

The pedal sends changes back to the controller so its lights match the sound. When a controller connects or catches up after missing messages, the pedal sends the current preset, scene, bypass, amp, tuner and block switches again.

| What changed | What is sent |
|---|---|
| The preset | Its program change, then controller 20 with its scene |
| The scene | Controller 20 |
| Bypass, the tuner, the amp | Controllers 21, 22, 24: 127 or 0 |
| A block | Its controller, 102 to 117 by its place: 127 or 0 |

What one of your own messages acts on is sent back when it changes on the pedal: a preset, a block going on or off, a knob. Taps, the tempo, the clock and the volume are not sent.

A message equal to one the pedal sent in the last half second is passed over, so a controller that sends back what it receives makes no loop.

## Examples

- **A controller's switch for the solo boost:** learn the switch in **Your own messages**, with the action a block on and off, and the boost as the block. When the block goes on or off, the pedal sends the message back, so the switch's light follows it.
- **An expression pedal for a delay's mix:** in **What the messages do**, give one of the four controllers the delay's place in the chain, its knob Mix and a range.
- **A whammy from an expression pedal:** give a controller the knob Bend of [Pitch Glide](effects.md#pitch-glide).
- **The tempo of a song:** send MIDI clock, and delays with Sync follow it.

## What was tried

Over the cable MIDI was tried with one computer and a MIDI monitor, over Bluetooth with one wireless controller. See [platforms and what was tried](platforms.md).
