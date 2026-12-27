# Chains and blocks

A preset is a chain of blocks from the input to the output: effects, the amp, a cab. This page is about building one: adding, moving and replacing blocks, two paths, and what the numbers at the top say.

![A chain of seven blocks: noise gate, compressor, the amp, a cab IR, chorus, delay and plate reverb](images/chain.png "A chain, with the preset's name, its scenes and the line of the saving above it. Simulated pedal.")

## Set the input level

Select **Input** at the start of the chain on TANK-MINI or Raspberry Pi. **Input trim** adjusts the signal before the filters and effects, even with no amp loaded. Start at 0 dB. The **Raw** and **Trimmed** meters show the level on either side of the control.

Press **Calibrate** and play your loudest notes for five seconds. Press **Apply** to accept the suggestion for a peak near −12 dBFS. If **Raw** clips, lower the signal entering the device and measure again. Digital trim cannot repair clipping at the converter.

On TANK-MINI, choose **Save global settings** to keep the trim across restarts. The pedal has one mono input. On the [Raspberry Pi](raspberry-pi.md), each instrument's trim saves automatically. Both devices keep the setting across preset changes. Use [guitar profiles](guitar-profiles.md) to compensate for differences between guitars.

## Editor controls

The desktop toolbar above the presets contains **Tuner**, **Guitar**, **Footswitches** and **Stage**. **Mono/Stereo**, **Tempo** and **Tap** stay with the preset. On the pedal, stereo changes the output routing. Both paths of a split still receive the same mono input.

## Add a block

Press **+** in the chain. The list is in groups: Dynamics, Drive, Distortion / Fuzz, Amp, Acoustic, Cab / IR, EQ, Modulation, Pitch, Delay and Reverb. Its head says how much of the pedal's time is free now.

![The list of blocks, in groups, opened from the plus in the chain](images/chain-add.png "The list of blocks, with a simulated pedal.")

Choose from 48 effect types, including [Voiced Boost, Pitch Glide and Dual Delay](effects.md).

## Move a block, and two paths

Dragging moves a block. A block can also be put on one of two paths, **A** and **B**, which play in parallel: drop a block on top of or below another, or choose **Serial**, **A** or **B** in the block's panel.

## The amp

The amp is a block too: a NAM capture. Click it to choose the capture and to set its input ([captures and cab IRs](captures-and-irs.md)).

![The amp's panel: the capture, the choice between all scenes and this scene, the input trim and Calibrate](images/amp.png "The amp chosen in the chain, with its panel below. Simulated pedal.")

## How many blocks fit

The TANK-MINI holds up to 16 blocks plus the amp, with at most 10 on either side of the amp. Watch the CPU and memory meters. If the pedal runs out of processing time, it skips the block. The [Raspberry Pi](raspberry-pi.md#as-many-blocks-as-the-pi-takes) can run longer chains and multiple amps within its processing and memory limits.

![The room for pedals: the share of each block of the chain, and what still fits](images/room-cpu.png "Pedals, at the top, opened: the time each block takes and what still fits. Simulated pedal.")

More about this, and about what does not fit together, is in [CPU and memory limits](limits.md).

## Replace a block

Open a block's menu with the right button on it, or with Shift+F10. Under **Replace with**, the blocks of its own kind come first, and each says whether it fits. The new block takes the old one's place and its path, and is on in the scenes where the old one was on; its knobs start at their usual values. The sound stops for a moment, once.

When the new block does not fit, the old one stays as it was, in every scene, and the editor says why.

## The cab

A **Cab IR** block plays an impulse response from the pedal's library. **Low cut** takes the boom away and **High cut** the fizz; Off is no cut. They can be turned while you play, and each takes some 3 % of the CPU while it is on. An older HyperRig plays the preset without them.

## Mono and stereo

On the Raspberry Pi, **Active inputs** lets you use [separate guitar and voice presets](raspberry-pi.md#two-instruments-with-separate-presets) or [edit left and right in one preset](raspberry-pi.md#two-inputs-in-one-preset).

Choose **Mono** or **Stereo** under the chain. For chains longer than ten blocks without an amp, only the last ten blocks can run in stereo. The editor indicates when a block becomes mono.

Some blocks are one sound in stereo: the acoustic block, the harmonizer, Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble, Pitch Glide, Ambience and Dual Delay. The global EQ has one channel: in stereo it makes the sound mono.

## When the pedal runs out of time

When the pedal runs out of time while a preset plays, it lowers the oversampling of a block or switches one off by itself, and the editor says which. **Turn it on** in that message switches it on again.

## What a change is for: the scene or the preset

Knobs and switches of blocks belong to the scene that is on. Adding, replacing, moving or taking away a block, or another IR, is for the whole preset. The line under the preset's name says which it is ([scenes](scenes.md)).
