# Guitar profiles

A guitar profile is the input as one guitar needs it, for every preset. With profiles, every guitar meets your presets as the one they were made with: you change the guitar, not the presets.

## What a profile holds

There are up to four guitar profiles, and the one in use, or none. Each has:

- an **offset** of the input, which brings the guitar to the level your presets were made for;
- a **low cut**, for a piezo or a bright guitar;
- an **input gate**, for single coils that hum.

**Profile gate** reduces pickup hum between notes. It closes when the signal stays below the chosen threshold. Raise the threshold just enough to silence the hum. If sustained notes fade too soon, lower it or choose **Off**. The setting follows the active guitar profile across presets.

The low cut and the gate take a little of the room for blocks, as the global EQ does. The offset takes none.

## Set up your guitars

1. Select **Input** at the start of the chain and click **Choose profile** or the active profile's name. You can also press **GUITAR** in the row with **Tuner** and **Footswitches**. The Input panel shows the current profile offset, global high-pass and low-pass filters and the profile gate on both devices.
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

Set [Input trim](chains.md#set-the-input-level) first. It applies before the filters on both devices. A guitar profile then compensates for the level of a particular guitar across presets. **Calibration** in the amp block adjusts the level reaching one capture after the preceding effects ([captures and cab IRs](captures-and-irs.md)).
