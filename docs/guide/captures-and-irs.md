# Captures and cab IRs

The amp of a preset is a NAM capture, and its cabinet an impulse response (IR). Both are kept in libraries on the pedal: 15 places for captures and 8 for cabs.

## The libraries

Open the library of the amp, from the amp's panel, or the library of a Cab IR block.

![The captures: one of fifteen slots used, with Add captures, Try a file and Upload](images/captures.png "The library of captures, with a simulated pedal.")

![The cab IRs: eight free slots, with Add IRs, Try a file and Upload](images/cab-irs.png "The library of cab IRs, with a simulated pedal.")

| Library | Places | Files |
|---|---|---|
| Captures | 15 | `.nam`, of architecture A2 |
| Cab IRs | 8: seven of 85 ms, the last of 42 ms | `.wav` |

## Load a capture or a cab

1. Open the library.
2. Load a `.nam` or a `.wav` file (files can also be dropped on the library), or press **Browse TONE3000** to choose a tone there. Powered by TONE3000.
3. The line under the preset's name says what is not saved yet; **Save** keeps the preset with its capture and its cab.

**Try a file…** plays a capture or a cab before anything is saved, also several files in a row: see [trying sounds](trying-sounds.md).

::: note
A capture must be of architecture A2. The program asks TONE3000 for something only when you open **Browse TONE3000**.
:::

## Captures that keep their amp's knobs

A capture that keeps knobs of its amp (a parametric one, of three channels) shows them in place of Gain, Bass, Mid, Treble and Presence, by their names and numbers; presets and scenes keep them.

## Calibrating a capture

Use the input controls to set the level entering the chain. **Capture trim** adjusts the level reaching one NAM model after the effects ahead of it. It defaults to 0 dB. A capture in the library keeps its own trim wherever you use it.

Open the **AMP** block and expand **Calibration** below the tone controls. Play or sing at your loudest level and adjust **Capture trim** until the meter reaches the green zone. You can also press **Calibrate…** and choose **Show the suggestion** after ten seconds. HyperRig listens for up to three minutes and applies the suggested trim only when you confirm it.

Close **Calibration** to keep working with Gain, EQ and Volume. Opening and closing the section leaves the sound unchanged.

For several guitars there are [guitar profiles](guitar-profiles.md): each guitar is measured once, and every preset then meets it at the level the presets were made for.

## A capture or a cab for one scene

**Capture for**, in the amp's panel, says **All scenes** or **This scene**; a scene can also have a cab of its own. See [scenes](scenes.md).

## The cab's cuts

**Low cut** takes the boom away and **High cut** the fizz. Off is no cut. They can be turned while you play; each takes some 3 % of the CPU while it is on.

## Memory

Captures, cab IRs and the larger effects share the pedal's memory. Beside a capture, about 94 KB are for blocks; a capture, a cab IR, a delay and one of the large reverbs do not fit together. Loading a capture or a cab IR can be refused when the memory is used up. The numbers are in [CPU and memory limits](limits.md).

## The cab of the presets to start with

The three presets that the editor adds after the first installation use HyperRig's own IR, made from filters, in the first free cab slot. It is in the program's folder `presets` too, as a WAV file beside the three presets.
