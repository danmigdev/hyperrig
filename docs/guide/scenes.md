# Scenes

A preset has up to eight scenes: the same blocks, amp and cabinet, with other knobs and other blocks on or off. A verse, a chorus and a solo of one song, for example. A scene comes at once, without a gap, and the knobs move smoothly; another preset takes a moment.

## Make and change a scene

1. Open a preset. Its scenes are the tabs beside its name.
2. Press **+ add**. The new scene has the sound as it is at that moment.
3. Choose a scene, turn knobs and switch blocks on or off. The line under the name says that the scene has changes.
4. Press **Save**.

![Three steps: the first scene, the second scene chosen, and its delay switched off, with the line saying that scene 2 has changes](images/scenes-steps.gif "Scenes in three pictures, with a simulated pedal: the scene Verse, the scene Chorus, and the delay switched off in Chorus alone.")

![The scene Chorus with its delay off; the line says: not saved, changes in scene 2 of 1A](images/scenes-changed.png "A change that belongs to one scene. Simulated pedal.")

The pencil beside the scenes renames a scene: up to 15 letters.

## What belongs to a scene, and what to the preset

- **Of the scene:** the knobs, and which blocks are on.
- **Of the whole preset:** adding, replacing, moving or taking away a block, or another IR.

A block you add is in every scene, as it stands when you choose another scene or save; from then on each scene has its own. For a block that only one scene shall have, switch it off in the others.

## A capture for each scene

In the amp's panel, **Capture for** says **All scenes** or **This scene**. With **This scene**, the capture you choose, load from a file or keep while trying is for the scene that is on, and the others keep theirs. A scene takes its capture from the library.

When a scene brings another capture, only the capture is held while it is put in, and the rest of the chain goes on playing: a delay or a reverb behind it rings on. That is so since 1.4.0, by the pedal's own trace of its blocks, and it worked when it was played on that pedal; it was not recorded at the output. In 1.3.0 the whole output was silent for about an eighth of a second (122 to 139 ms, recorded at the output of the pedal it was measured on). A preset that brings another capture still mutes the output while it loads, [for about a tenth of a second at the faster speed](limits.md#changing-sounds-how-long-the-pedal-is-silent). Such a preset is for this HyperRig: an older one shows the capture's place as empty.

## A cab for each scene

A scene can have a cab of its own; preset files and backups keep it. When there is no memory for two cabs at once, the new one takes the place of the old one.

## How many fit

Eight scenes always fit with up to eleven blocks; with more it depends on how many knobs differ, and the editor says when there is no room. A preset that uses more than four scenes is for a HyperRig that has eight.

## Changing scenes while you play

- **Footswitches:** with **Scenes**, A, B and C are three scenes, and A+B and B+C the three before and the next ([footswitches](footswitches.md)).
- **Stage view:** a tile for each scene ([stage view](stage-view.md)).
- **MIDI:** controller 20, with 0 to 7 for a scene, 8 for the next and 9 for the one before ([MIDI](midi.md)).

A step to the next scene or to the one before goes to another scene that is there. In a preset with one scene it does nothing: the scene is not loaded again, and what you changed and did not save stays ([steps](footswitches.md#steps-the-next-and-the-previous-preset-or-scene)).

**Smooth scene changes**, in the settings under **Sound**, makes the knobs move to the new scene; off, they jump.
