# MIDI reference

For makers of MIDI controllers, switchers and apps, and for players who set one up: what HyperRig (0.9.0) on the TANK-MINI
does with MIDI, over the USB cable and over Bluetooth. The numbers are the same both ways and on both. The same facts for a
program to read are in [`midi-reference.json`](midi-reference.json). How a player turns it on and sets it up is in the
[manual](MANUAL.md#midi).

## Connecting

### Over the USB cable

- A class-compliant USB MIDI 1.0 device: one port (one cable), in and out, beside the editor's serial port. No driver.
- Off until it is turned on in the editor's MIDI settings (**On**); **Save to pedal** keeps it on. When it is turned
  on, the pedal leaves the computer for a moment and comes back with the MIDI port.
- On a Windows computer the port shows as **Tank-M HyperRig**.
- A computer, or a USB MIDI host (a box that hosts a USB device), reaches it. A controller plugged straight into the pedal's
  port is not heard: the pedal is not a USB host.

### Over Bluetooth

- The standard service of the Specification for MIDI over Bluetooth Low Energy 1.0: service
  `03B80E5A-EDE8-4B33-A751-6CE34EC4C700`, its characteristic `7772E5DB-3868-4112-A1A9-F2669D106BF3` (read, write without
  response, notify). The pedal is the peripheral and advertises the service; its name is **HyperRig** and four characters.
- The characteristic is read, written and subscribed to only on an encrypted link: the controller pairs (just works, no
  code). The pedal lets a device pair in the minute after A and B were held for three seconds (its lights pulse blue).
- A controller that bonds connects by itself afterwards. One that asks to pair at every connection is remembered when it
  subscribes after pairing in the minute (the four newest), and pairs again by itself; its link carries MIDI only and
  cannot change settings as the editor does.
- When a controller subscribes, the pedal sends it the whole state (below).
- The pedal keeps a subscribed link for as long as the controller keeps it. A link that neither subscribes nor is the
  editor's is ended after a short time (15 seconds or more): subscribe soon after connecting.
- The pedal has one Bluetooth connection at a time: while a controller is connected, the editor connects by the cable.
- The settings of MIDI (channels, numbers, your own messages) are those of the cable; the cable's MIDI need not be on.
- In: the times of a packet are passed over; up to 128 bytes of MIDI of one packet are taken, the rest of a longer packet is
  lost. Out: each message with its time (milliseconds, 13 bits), in notifications of up to 64 bytes (fewer when the link's
  MTU is smaller).

## Channels

| Setting | Default | Choices |
|---|---|---|
| In | All channels | All, one of 1 to 16, none |
| Out | Channel 1 | One of 1 to 16, none |

A message on a channel that In does not take is passed over before anything else, your own messages included.

## Messages in

The numbers are the defaults; each controller can be another one, or none.

| Message | Values | What it does |
|---|---|---|
| Program change | 0 to 29 (1 to 30 on devices that count from 1) | Preset 1A to 10C: 0 is 1A, 1 is 1B, 2 is 1C, 3 is 2A, and so on. An empty slot, and 30 to 127, do nothing. Of several in a row the last is loaded |
| Controller 20 | 0 to 7 | Scene 1 to 8 |
| | 8, 9 | The next scene, the scene before |
| Controller 21 | 64 to 127, 0 to 63 | Bypass on (every block off), off (the preset as it was) |
| Controller 22 | 64 to 127, 0 to 63 | Tuner on, off |
| Controller 23 | 64 to 127 | A tap of the tempo, at the time it came |
| Controller 24 | 64 to 127, 0 to 63 | Amp on, off |
| Controllers 102 to 117 | 64 to 127, 0 to 63 | The block at place 1 to 16 of the preset's chain on, off |
| Controller 7 | 0 to 127 | Volume, before the wheel's: (value / 127)², so 127 is the wheel's volume and 0 silence |
| Four controllers of your choice (none by default) | 0 to 127 | Each turns one knob of the block at a place of the chain, from one end to the other of a range you set (in percent of the knob's way) |
| MIDI clock | 24 a quarter note | The tempo, 40 to 300 beats a minute, when **Clock** is on (on by default) |

- **Timing.** What comes in is done every 10 ms: one preset, scene or bypass, or up to eight smaller changes in a turn; the
  rest in the next turn.
- **An echo is not taken.** A message equal to one the pedal sent in the last half second is passed over, so a controller that
  sends back what it receives makes no loop.
- **Passed over:** notes (unless they are your own messages), aftertouch, pitch bend, SysEx, MIDI time code, song position,
  start, stop and continue, active sensing, reset; and with In on one channel, every other channel.

## Messages out

On the Out channel, with the same numbers. The pedal looks for changes every 10 ms, whatever made them: a footswitch, the editor,
or a message that came in, so a controller's lights follow the pedal also for what it asked itself.

| What changed | What is sent |
|---|---|
| The preset | Program change 0 to 29, then controller 20 with its scene (0 to 7) |
| The scene | Controller 20, 0 to 7 |
| Bypass | Controller 21, 127 or 0 |
| The tuner | Controller 22, 127 or 0 |
| The amp | Controller 24, 127 or 0 |
| A block | Controller 102 to 117 by its place, 127 or 0 |

- A preset or a scene that changes takes its blocks with it: they are not sent one by one. A block or the amp switched by
  itself is sent once 300 ms have gone without a change of preset, scene or bypass.
- Not sent: taps, the tempo, clock, the volume, knobs (unless they are your own messages).
- **The whole state** goes out when a device comes (the USB port comes up, a Bluetooth controller subscribes), in this order:
  the preset, the scene, bypass, the amp, the tuner, then each block of the chain by its place, then your own messages.
- When nobody reads the USB port, new changes wait; when it is read again, the preset and the scene of then are sent.

## Your own messages

Up to 24 messages of a controller, each to an action, set in the editor (**Learn** takes the next message that comes). They
come before the numbers above: a message that matches one of them does only that.

An entry is a kind of message (program change, controller, note), a channel (as In takes them, or one of 1 to 16), its number,
the value it asks for (any, or one), and an action:

| Action | Arguments | Done |
|---|---|---|
| 1 Scene | A scene, 1 to 8 | Once a press |
| 2 Preset | A preset, 1A to 10C, and a scene or none | Once a press |
| 3 Next preset, 4 Preset before | | Once a press |
| 5 Next scene, 6 Scene before | | Once a press |
| 7 Tap tempo | | Once a press |
| 8 Block on and off | A kind of block and which of that kind, or a place | Once a press: on if off, off if on |
| 9 Tuner, 10 Amp on and off | | Once a press |
| 20 Block on while held | A kind of block and which of that kind, or a place | On from 64, off below; a note: on while the key is held |
| 21 Knob of a block | A kind of block (the first of it in the chain) and a knob | Along the knob's way, 0 to 127 |
| 22 Next bank, 23 Bank before | | Once a press: the same place in that bank |
| 24 Volume | | As controller 7 |
| 25 Next guitar | | Once a press: the next guitar profile that has a name |

- **Once a press** is a controller at 64 or more, or a note on; so a controller that sends 127 and then 0 for one press does it
  once. An entry that asks for one value, and a program change, act when that message comes.
- **Steps** (the next and the previous preset or scene here, and the values 8 and 9 of the scene's controller) go to another
  one that is there. With one preset, or one scene, a step does nothing: what plays is not loaded again. A preset or a scene
  that a message names is loaded also when it plays already.
- **Sent back**, so the controller's lights and screen follow: a preset entry when the pedal's preset becomes its preset (its
  program change; a controller with its value, or 127; a note on), a block entry when the block goes on or off (the value or
  127, and 0; a note on and a note off), a knob entry when the knob moves (a controller with the knob's place on its way, 0 to
  127). The others are not told. Every entry is told anew when a device comes.

## Implementation chart

| Function | Transmitted | Recognized | Remarks |
|---|---|---|---|
| Basic channel | 1 (1 to 16, or none) | All (1 to 16, or none) | |
| Mode | No | No | |
| Note number | Your own messages | Your own messages | |
| Velocity | Note on and off (your own) | Any (your own) | |
| Aftertouch | No | No | |
| Pitch bend | No | No | |
| Control change | 20, 21, 22, 24, 102 to 117, your own | 7, 20 to 24, 102 to 117, four of your choice, your own | Numbers settable |
| Program change | 0 to 29 | 0 to 29 | Presets 1A to 10C |
| System exclusive | No | No | |
| System common | No | No | |
| System real time | No | Clock | Tempo, 40 to 300 |
| Auxiliary messages | No | No | Local, all notes off, active sensing, reset |

## For the code

How it is made, the console's words and the checks: [MINI_MIDI.md](MINI_MIDI.md) and
[MINI_MIDI_TRANSPORTS.md](MINI_MIDI_TRANSPORTS.md).
