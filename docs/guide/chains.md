# Chains and blocks

A preset is a chain of blocks from the input to the output: effects, the amp, a cab. This page is about building one: adding, moving and replacing blocks, two paths, and what the numbers at the top say.

![A chain of seven blocks: noise gate, compressor, the amp, a cab IR, chorus, delay and plate reverb](images/chain.png "A chain, with the preset's name, its scenes and the line of the saving above it. Simulated pedal.")

## Add a block

Press **+** in the chain. The list is in groups: Dynamics, Drive, Distortion / Fuzz, Amp, Acoustic, Cab / IR, EQ, Modulation, Pitch, Delay and Reverb. Its head says how much of the pedal's time is free now.

![The list of blocks, in groups, opened from the plus in the chain](images/chain-add.png "The list of blocks, with a simulated pedal.")

There are 47 kinds of blocks. Some have a page of notes of their own: see [notes on effects](effects.md).

## Move a block, and two paths

Dragging moves a block. A block can also be put on one of two paths, **A** and **B**, which play in parallel: drop a block on top of or below another, or choose **Serial**, **A** or **B** in the block's panel.

## The amp

The amp is a block too: a NAM capture. Click it to choose the capture and to set its input ([captures and cab IRs](captures-and-irs.md)).

![The amp's panel: the capture, the choice between all scenes and this scene, the input trim and Calibrate](images/amp.png "The amp chosen in the chain, with its panel below. Simulated pedal.")

## How many blocks fit

A chain holds 16 blocks besides the amp; with the amp, 10 fit before it and 10 after. How many fit also depends on the pedal's time and memory: the numbers at the top say what is left, and when there is no more time for a block the pedal lets it go by.

![The room for pedals: the share of each block of the chain, and what still fits](images/room-cpu.png "Pedals, at the top, opened: the time each block takes and what still fits. Simulated pedal.")

More about this, and about what does not fit together, is in [CPU and memory limits](limits.md).

## Replace a block

Open a block's menu with the right button on it, or with Shift+F10. Under **Replace with**, the blocks of its own kind come first, and each says whether it fits. The new block takes the old one's place and its path, and is on in the scenes where the old one was on; its knobs start at their usual values. The sound stops for a moment, once.

When the new block does not fit, the old one stays as it was, in every scene, and the editor says why.

## The cab

A **Cab IR** block plays an impulse response from the pedal's library. **Low cut** takes the boom away and **High cut** the fizz; Off is no cut. They can be turned while you play, and each takes some 3 % of the CPU while it is on. An older HyperRig plays the preset without them.

## Mono and stereo

**Mono** and **Stereo** are under the chain, beside the headphones symbol. Of a chain of more than 10 blocks without the amp, the last ten are in stereo in the headphones; the first ones are mono. The editor says when a block becomes mono.

Some blocks are one sound in stereo: the acoustic block, the harmonizer, Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble, Pitch Glide, Ambience and Dual Delay. The global EQ has one channel: in stereo it makes the sound mono.

## When the pedal runs out of time

When the pedal runs out of time while a preset plays, it lowers the oversampling of a block or switches one off by itself, and the editor says which. **Turn it on** in that message switches it on again.

## What a change is for: the scene or the preset

Knobs and switches of blocks belong to the scene that is on. Adding, replacing, moving or taking away a block, or another IR, is for the whole preset. The line under the preset's name says which it is ([scenes](scenes.md)).
