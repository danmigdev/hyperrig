# Notes on effects

Most blocks explain themselves by their knobs. These are the ones that need a word: where to put them in the chain, what each control does, and what they are made for.

## Acoustic

A block that makes an acoustic guitar of an electric one, with 6 or 12 strings. Put it in a chain without the amp, before delays and reverbs. With the amp on there is room for 6 strings, not for 12: the pedal then lets the block go by.

| Control | What it does |
|---|---|
| Strings | **6** or **12**. 12 uses more of the pedal |
| Body | How much of the wooden box is heard |
| Top | Brightness: less for a bright pickup, more for a dark one |
| Decay | How fast notes die. 0 keeps the sustain of the electric |
| Air | The wood, and the room around a near microphone |
| Doubles | The second strings, with 12 |
| Level | Loudness |

The low strings of a 12-string are doubled an octave above, the thin ones in unison. On the lowest strings the octave takes a moment to be there in full.

## Harmonizer

It hears the note you play and adds one or two voices at an interval of a key and a scale. Put it before the amp and before distortions, delays and reverbs; a compressor may go before it.

| Control | What it does |
|---|---|
| Key, Scale | Of the song: the voices stay in it. **Fixed** scales give every note the same interval |
| Voice 1, Voice 2 | What the voice sings to your note: from an octave below to an octave above, or Off |
| Balance | 0 is the voice 1 alone, 50 both, 100 the voice 2 alone |
| Mix | 0 is your guitar alone, 50 both, 100 the voices alone |
| Level | Loudness |

It is for single notes. Bends and vibrato take the voices with them. A chord is moved as it is and a little softer: a power chord at the interval of its root, another one at that of its root if it has a clear one, or of the last note. For other chords choose a fixed scale and a fifth or an octave. It follows the reference of the tuner. Each voice uses more of the pedal.

## Pitch Glide

One voice of your sound whose pitch slides from where you play to an interval and back, as the **Bend** knob moves: a footswitch's ramp, a MIDI controller (an expression pedal through one), or your hand. Put it before the amp and before distortions, delays and reverbs.

| Control | What it does |
|---|---|
| Interval | Where the voice goes at full bend: up to two octaves up or down |
| Bend | How far along the way it is: 0 is the note you play, 100 the interval |
| Mix | 100 is the voice alone, so the bend is all you hear. Lower, your guitar plays beside it, and at rest only your guitar is heard |
| Level | Loudness |

To glide while a switch is held: in [Footswitches](footswitches.md), choose **Ramp while held** for its hold, the block Pitch Glide, the knob Bend, 100, and the times up and back. With nothing on the switch's tap and double press the glide starts at once. To glide up with one press and back with the next, choose **Ramp on/off** for its tap instead.

It hears the note you play, as the harmonizer does, and is cleanest on single notes and power chords; full chords move as well, less cleanly. Its sound comes 0.7 ms after your guitar. It uses a little more of the pedal than the harmonizer with one voice.

## Ambience

A small room (in Reverb) that takes about half of what the lightest of the other reverbs takes, so that it fits beside a drive, a delay and a modulation. Put it at the end of the chain, after the amp and the cab.

| Control | What it does |
|---|---|
| Decay | How long the room rings on: a small room at 0, some two seconds at 100 |
| Tone | How bright it is. Lower, it grows darker as it rings |
| Mix | Up to 50 the room comes in beside your sound, from there your sound goes out |
| Level | Loudness |

Its sound is darker than the other reverbs': the room works at a quarter of the rate of the rest, up to some 5 kHz. After it is switched on, the room starts to ring some 42 ms later.

## Dual Delay

Two repeats of what you play (in Delay): the second at the time, the first at a part of it, as a dotted eighth and a quarter. While you play the repeats go down, and they come up when you rest, so they fill the gaps and not the notes.

| Control | What it does |
|---|---|
| Time | When the second repeat comes, with Sync free |
| Ratio | When the first comes, as a part of the time: 75 is a dotted eighth against a quarter, 50 an eighth |
| Feedback | More repeats of the second |
| Duck | How far the repeats go down while you play: 24 dB at 100, none at 0 |
| Mix | Up to 50 the repeats come in beside your sound, from there your sound goes out |
| Level | Loudness |
| Sync | The time as a note of the tap tempo (a quarter, a dotted eighth, an eighth, a triplet...), as the Delay has it; free is Time |

With Sync the time follows the tempo that is tapped, typed in the editor or sent by MIDI clock, up to one second.

## Octaver

In Pitch. It plays one octave below, two below and one above beside your sound, for single notes: a chord has no single octave. Put it first, before drives and the amp. Octave +1 is clearest high on the neck with the neck pickup; Fuzz pushes it.

## Swell

In Dynamics. It takes the pick away: every note grows over the time of Attack. If held chords start again by themselves, turn Sensitivity down; if a note does not swell, turn it up.

## Reverse Delay

In Delay. It plays what you played backwards, in pieces as long as Time. Up to the middle of Mix it comes in beside your sound, from there your sound goes out.

## Vintage Delay

In Delay. Repeats that grow darker and softer, with a slow waver (Depth), as of an old delay. While Time is turned the pitch bends. At a Feedback of 100 the repeats go on and slowly fade.

## Ensemble

In Modulation. Three voices of your sound, each a little late and a little out of tune, as in the string machines of the seventies. It is about as loud at every Mix.

## Voiced Boost

Since 1.4.0. A boost with a voice of its own, among the drives: it makes the guitar louder into what follows, and colours it on the way. **Voicing** chooses one of three:

| Voicing | What it does | Tone |
|---|---|---|
| **Treble** | Lifts the highs by the gain and leaves the lows as they are: brighter and tighter into an amp, without thinning the sound | Where the lift begins, from 0.7 to 3 kHz |
| **Tape** | The whole guitar, rounded early and evenly as it gets loud, with a soft top | How much of the top stays, from 3 to 10 kHz |
| **Preamp** | The whole guitar on a slightly uneven curve, which adds a little warmth before it rounds | From full and dark to tight and bright |

**Gain** is 0 to 24 dB, 8 at first: low, it is a clean lift; high, the peaks are rounded. **Level**, -12 to +12 dB, sets how loud it comes out, so that the voice can be had without more volume. Turn the Gain up and the Level down for more of the colour.

It takes about 14 % of the pedal's time for blocks beside a capture at the faster processor speed, and almost no memory. At the standard speed beside a capture it will often not fit. It has no oversampling: at a high gain a very bright, very loud sound can come out rough.

::: tried
Checked in the simulator, where the firmware's samples are those of its arithmetic in every voicing, and by tests on tones: the lift of Treble, the gain of the knob for a small sound, Tape's even curve and Preamp's uneven one, and that a high tone does not fold back at the defaults. Played on one pedal on 7 December 2026 with a development build of 1.4.0, where it worked.
:::

## The level of Chorus, Flanger, Phaser and Tremolo

Since 1.4.0 each of the four has a **Level**, from -12 to +12 dB, for a modulation that comes out softer or louder than the sound without it. At 0 dB, where it starts, the block sounds as it always did, and so does every preset from before. It can be turned while you play, and presets and scenes keep it.

A level other than 0 dB takes some 3 % of the pedal's time for blocks while the block is on, and twice that for a Chorus that is not set to mono and a Tremolo that is set to stereo. An older HyperRig plays the preset without the level, and stores it without it.

::: tried
Checked in the simulator: every level sample for sample, both channels of a block that makes two, a level that moves, blocks switched off and on, stored presets and scenes. Tried on one pedal on 7 December 2026 with a development build of 1.4.0: the knob worked on the four.
:::

## One sound in stereo

The acoustic block, the harmonizer, Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble, Pitch Glide, Ambience and Dual Delay are one sound in stereo.

In this version Swell and the harmonizer take about one percent more of the pedal's time than the pedal counts for them, in the simulator.
