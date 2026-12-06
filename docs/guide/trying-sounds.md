# Trying sounds

Trying plays a sound on the pedal before anything is saved: a preset from a file, a capture or a cab, a tone of TONE3000, a preset that another player shares on Patchstorage. You hear it at once, and nothing is saved on the pedal until you say so.

## What can be tried, and where

| What | Where |
|---|---|
| Presets from files | **Try from files...**, above the list of presets; several files at once, if you like |
| Captures and cabs from files | **Try a file...**, in their library; several at once |
| Captures and cabs of TONE3000 | **Try it**, where you choose the tone |
| Presets of Patchstorage | The **Patchstorage** button (its logo), above the list |

A bar at the top says what you are trying, whose it is and under which licence. **Previous** and **Next** go through the list.

![Try 3 presets: the presets of the file with whose each is, and Try](images/try-list.png "What a file has, before it is tried: here the program's own presets to start with. Simulated pedal.")

![The bar while a preset is tried: its name, 1 of 3, by HyperRig, not saved on the pedal, with Previous, Next, Quieter, Louder, Back to 1A and Keep](images/try-bar.png "A preset being tried, with a simulated pedal: the bar at the top, and the preset's chain under it. Nothing is heard in this picture.")

## Volume, Back and Keep

- **Volume.** It starts quietly and rises by itself, up to the preset's own volume and never above the limit: 0 dB, or the volume of your own preset. It stops rising when the output is loud. **Quieter** and **Louder** change it. A capture or a cab rises to the volume of your preset.
- **Back** puts back what was playing: the preset, the scene, the capture, the cab, and the changes you had not saved. When something could not come back, it is asked before the try, and you can save it first: blocks you added or took away, a capture or a cab that is in no slot.
- **Keep** asks for a slot and a name. A preset is kept as you hear it. The capture and the cab it brings go to free slots, if you want them.

::: warning
A preset that is tried can still be loud, through a block of its own for example: keep a hand on the wheel.
:::

## What to know while trying

- Before a preset is tried you see what it needs and this pedal does not have.
- Its scenes can be tried too; each comes at its own volume.
- A preset that is chosen with a switch on the pedal ends the try. While one is loading, a switch only stops it.
- If the pedal is switched off, what you tried is gone, and the presets are as they were.
- A preset with more than one cab of its own plays with one of them until it is kept.

## The presets to start with

After HyperRig's first install, on a pedal that has none, the editor puts three presets in 1A to 1C: **Clean**, **Crunch** and **Lead**, built-in blocks only. They are in the program's folder `presets` too, with their cab as a WAV file: **Try from files...** plays them.

## Presets of other players

The **Patchstorage** button opens the presets that other players share for HyperRig. They are heard on the pedal before you keep them, or saved as a file. The list can be sorted: the newest first, the most downloaded, or the most liked. It sorts what you searched for too.

The program asks Patchstorage for something only when you open this list.

## Sharing yours

Export a preset to a file and give it to Patchstorage on its own page, in your browser, with your own account (**Share your own...**). The program sends nothing.

## Presets of another HyperRig

What an older HyperRig does with a preset that was made on a newer one:

- An older HyperRig leaves Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble, Pitch Glide, Ambience and Dual Delay out of a preset and keeps the rest.
- A preset with the acoustic block is for a HyperRig that has it: an older one, and UltraRig, make a room reverb of it.
- A preset with the harmonizer is for a HyperRig that has it: an older one, and UltraRig, make a pitch shifter of it. In a preset of an old UltraRig its first pitch shifter is a harmonizer.
- A preset that uses more than four scenes is for a HyperRig that has eight.
