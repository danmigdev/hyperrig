# Levels and global settings

Two things that are for all your sounds at once: **Level volumes**, which gives presets and scenes the same loudness, and the settings under **Sound**, which are heard in every preset.

## Level volumes

**Level volumes…**, under the list of presets and behind the gains at the top, sets the output gains so that the same stroke of your guitar is as loud in every sound: clean, crunch or distorted.

![Level volumes: record my guitar, then choose this scene, this preset or all presets, and Measure](images/level-volumes.png "Level volumes, with a simulated pedal.")

1. **Record my guitar**, once: play chords and single notes for some ten seconds, as you do on stage. The pedal plays the strokes itself from then on. Record again with another guitar, or choose built-in strokes, which are less accurate.
2. Choose **this scene**, **this preset** with its scenes, or **all presets**, and press **Measure**. The pedal is silent meanwhile, some fifteen seconds for each sound. A footswitch stops it, and nothing is changed.
3. The list says how loud each is now, and its gain before and after. **−** and **+** at the top move all of them, those of a row only that one. "Loud notes reach the limiter" says where the sound would change: choose a softer volume, or leave it.
4. **Save** writes the gains. Nothing else of the presets changes. For a single scene it sets the gain, and you save the preset as usual.

Save or discard your changes first, or only this scene can be measured.

::: note
Level volumes needs the USB cable and the desktop editor: it is not there over Bluetooth, and not in the Android app.
:::

## Settings for every preset

In the settings, choose **Sound**. These controls are heard in every preset, in bypass too, and at once; they are in no preset. **Save to pedal** keeps them when the pedal is switched off: until then the line beside the button says *Unsaved changes*, and closing the window asks.

![The settings, category Sound](images/settings-sound.png "The settings for every preset, with a simulated pedal.")

| Setting | What it does |
|---|---|
| Global EQ | Five bands at the end of the chain, 12 dB up or down: 100 Hz and 7 kHz are shelves. **On** switches it off and on again, **Set flat** takes it away. With stereo it makes the sound mono |
| High-pass | Takes away what is below this frequency at the input: rumble. At first 55 Hz |
| Low-pass | Takes away what is above this frequency at the input, before the guitar's profile and the amp: hiss, and the harshness of a pick. Off at first; 3 to 12 kHz, 12 dB an octave |
| Cancel the pedal's own whine | A faint tone of the electronics: the pedal learns it in silence, and takes it away |
| Output limiter | Holds the output under the ceiling, so that it does not clip. Release is how fast it lets go |
| Let tails ring out | Delays and reverbs end by themselves when they are switched off, or when another preset comes: up to four of them, some four seconds at most, and they fade at the end. Each needs one of the 16 places, memory and time of the pedal's processor: with a preset that is nearly full they stop at once |
| Smooth scene changes | The knobs move to the new scene; off, they jump |

Each band of the EQ that is in use takes about 3 % of the pedal's time for blocks. Where there is no room for one the editor says so; a preset that is nearly full may start with a block switched off.

On stage, **Quick EQ** in the [stage view](stage-view.md) opens the global EQ and the high-pass as large sliders.

::: tried
The low-pass was checked in the simulator, where its level follows its filter at many frequencies, and heard once on one pedal at 3 kHz and at 12 kHz; no click was reported when it was turned.
:::

## The input level of a capture

In the amp's block, **Calibrate** listens to the guitar for as long as you play your loudest chords, then suggests the input trim for that capture. Nothing is changed until you press the button that sets it, and it stops by itself after three minutes.

For more than one guitar, see [guitar profiles](guitar-profiles.md).
