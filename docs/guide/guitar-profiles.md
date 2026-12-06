# Guitar profiles

A guitar profile is the input as one guitar needs it, for every preset. With profiles, every guitar meets your presets as the one they were made with: you change the guitar, not the presets.

## What a profile holds

There are up to four guitar profiles, and the one in use, or none. Each has:

- an **offset** of the input, which brings the guitar to the level your presets were made for;
- a **low cut**, for a piezo or a bright guitar;
- an **input gate**, for single coils that hum.

The low cut and the gate take a little of the room for blocks, as the global EQ does; the offset takes none.

## Set up your guitars

1. Press **GUITAR**, in the row of **Tuner** and **Footswitches**. It shows the name of the guitar in use.
2. Give each guitar a name.
3. Press **Measure** for the first guitar, and play your loudest chords for ten seconds, through a preset with an amp capture. Measure the guitar your presets were made with as the first one: the others are brought to it.
4. Measure the other guitars the same way, and choose a low cut or a gate where one needs it.
5. A tap on a name at the top puts that guitar in use.
6. Press **Save to pedal**. It keeps the profiles and the one in use.

![The window Guitars: which one is in use at the top, and four cards with the offset, the low cut, the input gate and Measure](images/guitars.png "The guitars, with a simulated pedal: four profiles, the first in use, a low cut on the fourth.")

Changes are heard at once. Closing with changes that are not saved asks.

## Change guitar while you play

**Next guitar** puts the next guitar that has a name in use. It can be:

- the action of a pair of switches, A+B or B+C, in **Custom** ([footswitches](footswitches.md));
- a tile of your own on the [stage view](stage-view.md);
- one of your own MIDI messages ([MIDI](midi.md)).

## Profiles, or the input trim of a capture

**Calibrate**, in the amp's block, sets the input trim of one capture ([captures and cab IRs](captures-and-irs.md)). A guitar profile is for every preset at once.
