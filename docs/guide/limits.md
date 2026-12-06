# CPU and memory limits

The pedal has a fixed amount of processor time and of memory for the blocks of a preset. This page says how to see what is left, what takes how much, and what the pedal does when a preset asks for more than there is.

## See what is left

The two numbers at the top of the editor say what is left: **Pedals**, the time of the processor for blocks, and **Mem**, the memory that the effects share. A click opens each: the share of every block, and what still fits.

![Pedals opened: the time each block takes, and that five drives or EQs, nine or more modulations or two reverbs still fit](images/room-cpu.png "The room for blocks, with a simulated pedal.")

![Mem opened: how much memory is used](images/room-memory.png "The memory, with a simulated pedal.")

The capture has its own reserved share of the processor: it does not use the room for blocks. Under **Replace with**, in a block's menu, each block says whether it fits.

## How many blocks

- A chain holds 16 blocks besides the amp; with the amp, 10 fit before it and 10 after.
- A preset has up to eight scenes. Eight scenes always fit with up to eleven blocks; with more it depends on how many knobs differ, and the editor says when there is no room.
- The pedal holds 30 presets, 15 captures and 8 cab IRs (seven of 85 ms, the last of 42 ms).

## Memory

Beside a capture, about 94 KB are for blocks.

| What | Memory |
|---|---|
| The large reverbs: Hybrid, Cloud, Plate, Shimmer, Reverb 2 | 41 to 55 KB each |
| Spring | 6 KB |
| Ambience | 5 KB |
| The tuner | 7 KB, of the memory that the effects share |

- A capture, a cab IR, a delay and one of the large reverbs do not fit together; Ambience or Spring may, if the pedal has the time for them.
- Beside a preset that leaves less than the tuner needs, the tuner has none, and the editor says so.
- A very heavy preset may not fit whole, and then the block that does not fit is left out.
- Loading a capture or a cab IR, or saving a preset, can be refused when the memory is used up.
- Drives, EQs and boosts use no memory.

## What else takes room

| What | What it takes |
|---|---|
| Each band of the global EQ that is in use | About 3 % of the pedal's time for blocks |
| The cab's Low cut and High cut | Some 3 % each while it is on |
| The low cut and the gate of a guitar profile | A little, as the global EQ does; the offset none |
| Tails that ring out | Each needs one of the 16 places, memory and time: with a preset that is nearly full they stop at once |
| USB audio, while it is turned on | 10 KB of memory, and a little of the room for blocks while a computer records and while it plays |
| Bluetooth, started with the pedal | 34 KB of memory on the pedal it was measured on: 16 KB of the room for effects and 18 KB of free memory (a capture with a cab IR, a delay and Ambience left 47 KB free without it instead of 29 KB). The time a block of sound takes did not change on average |
| A device connected over Bluetooth | Less time for the blocks while it is connected |
| Music from a phone, while it plays | About half of the time for effects beside a capture, on the pedal it was measured on; its reserve keeps 3 KB of the memory for effects |
| Bluetooth audio, with no music playing | About 5 KB less free memory and about 1% more of the processor's time, on the pedal it was measured on |
| Acoustic with 12 strings, each voice of the harmonizer | More of the pedal than 6 strings, or one voice |

Where there is no room for a band of the EQ the editor says so; a preset that is nearly full may start with a block switched off.

## What the pedal does when it runs out

- **No more time for a block:** the pedal lets the block go by.
- **Out of time while a preset plays (CPU overload):** it lowers the oversampling of a block or switches one off by itself, and the editor says which. **Turn it on** in that message switches it on again.
- **Over Bluetooth:** a heavy preset that fits over the cable may have a block eased or switched off, and the editor says which.
- **Acoustic beside the amp:** there is room for 6 strings, not for 12: the pedal then lets the block go by.
- **Bluetooth back on a pedal that started without it:** a preset made while Bluetooth was off can need the room it had then, and lose an effect when Bluetooth is back.

## Get more room

- Take away or replace a block: under **Replace with**, each says whether it fits ([chains and blocks](chains.md)).
- Choose Ambience or Spring in place of a large reverb.
- Switch off bands of the global EQ and cuts of the cab that you do not need.
- Run the [processor speed test](processor-speed.md): a faster processor has more time for every block.
- Leave [USB audio](usb-audio.md) off while you do not record or play along: its 10 KB are then with the sound.
- On a pedal that is only used on the cable, [start it without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth): the memory Bluetooth takes goes to the sound.

## Music from a phone beside a capture

At the standard speed, 360 MHz, a capture with music from a phone leaves the effects no time, and the pedal leaves them out. At 396 MHz, on the pedal it was tried on, a capture with a compressor, a delay and Ambience played with the music without a break. See [music from a phone](bluetooth-audio.md).

## How the firmware uses its memory

Since 1.3.0 there is one firmware. 1.1.1 and 1.2.0 had two, with and without Bluetooth audio, because the one with it had much less memory: about 73 KB free beside a capture on 1.2.0, about 14 KB on 1.1.1.

::: tried
On one pedal at 396 MHz, with no music playing, the two builds of 1.3.0 were read on the same four presets: the one with Bluetooth audio had 4,960 bytes less free memory on each, its block of sound took about 1% longer, and both loaded a capture with a cab IR, a delay and Ambience whole.

In this version Swell and the harmonizer take about one percent more of the pedal's time than the pedal counts for them, in the simulator.
:::
