# Footswitches

What A, B and C do is one choice in the editor: **Presets**, **Stomp**, **Scenes**, or your own actions, called **Custom**. It is the same for every preset.

## Choose what A, B and C do

1. Press **Footswitches** in the toolbar above the presets.
2. Under **What do A, B and C do?**, choose **Presets**, **Stomp**, **Scenes** or **Custom**. Changes apply at once.
3. Press **Save to pedal** to keep it.

![The four choices in turn: Presets, Stomp, Scenes and Custom, each with what the three switches then do](images/footswitches-steps.gif "The four choices in four pictures, with a simulated pedal: Presets, Stomp, Scenes, Custom.")

| | Tap | Held one second | A+B, B+C |
|---|---|---|---|
| **Presets** | A preset of the bank; again, bypass | Saves there | The bank; B+C held, the tuner |
| **Stomp** | Its block on and off | Nothing | The preset before and the next; B+C held, the tuner |
| **Scenes** | Three scenes | A the preset before, C the next | The three scenes before and the next; B+C held, the tuner |

The same window has the lights, under **Lights…**.

### A preset when the switch is pressed

In Presets a preset comes when its switch is let go, because holding the switch for a second saves there. With Presets chosen, **Change the preset when the switch is pressed** makes it come at the press instead, 45 ms after it: within that time two switches pressed together are still a pair, for the bank.

While this is on, holding the switch of another preset no longer saves what plays into that preset, because that preset has come. Holding the switch of the preset that plays, or of an empty place, saves there as before, and **Save as** in the editor makes a copy. It is off at first, and **Save to pedal** keeps it.

## Stomp

For Stomp, choose the block of each switch in the window. It is the same for every preset: the first delay, for example, or nothing in a preset without one.

![Stomp: each switch toggles a block, chosen in a list under it](images/footswitches-stomp.png "Stomp, with a simulated pedal: a block for each switch.")

## Custom: your own actions

Any other action can be given to a tap, a hold or a double press; the choice is then called **Custom**. **Save to pedal** keeps it.

**Custom** is always among the choices: with no actions of your own yet, it starts from what the switches do now; after Stomp or Scenes replaced your own actions on the pedal, it brings them back, as this computer keeps them.

![Custom: for each switch a short press, a long press and a double press](images/footswitches-custom.png "Custom, with a simulated pedal.")

### Two switches together

In Custom, under the switches, A+B and B+C each have a tap and a hold (one second), chosen as a switch's are: the preset before and the next, the tuner, a block, a scene, the next guitar. With none chosen the pairs do nothing, as before. With one chosen, a switch pressed alone waits 45 ms for its neighbour before it acts. Stomp and Scenes keep their own pairs.

Beside the preset's name, the editor marks a pedal that is bypassed or in live mode.

### Bank steps for the pairs

Since 1.3.0 the pairs alone can also be **Next bank** and **Previous bank**: the same place in the next bank or in the one before, 2B from 1B for example, around the ten banks. When no preset is in that place, nothing happens.

To keep the banks on the pairs while the switches have actions of your own:

1. Choose **Custom**.
2. Under **Two switches together**, choose **Previous bank** for A+B and **Next bank** for B+C.
3. Press **Save to pedal**.

![Two switches together: A+B tap is the previous bank, B+C tap the next bank, B+C held the tuner](images/footswitches-pairs.png "The pairs in Custom, with their bank steps. Simulated pedal.")

While the short presses of A, B and C are still those of Scenes or of Stomp, the pedal does with A+B and B+C what that choice does; the editor says so in the place of this part. Change one short press to something else, and the pairs can be chosen.

## Steps: the next and the previous preset or scene

The next and the previous preset or scene, wherever they are chosen (a switch or a pair in Custom, the pairs of Stomp, A and C held in Scenes, the stage view, MIDI), go to another one that is there.

- When there is no other, with one preset or with one scene, the step does nothing: what plays is not loaded again, and what you changed and did not save stays.
- A preset or a scene that a switch of Custom or Scenes, or a MIDI message, chooses by its number is loaded as before, also when it plays already.

Before 1.3.0 such a step came round to the one that played and loaded it again: the sound paused, and what was changed and not saved was gone.

::: tried
On one pedal, with an earlier build of 1.3.0: the bank steps of two switches together went to the same place in the bank before and in the next, and left an empty place alone; a step with one scene left a turned knob where it was. A switch with a block on while held did nothing when it was tapped, since a press counted as the tap for a fifth of a second only; it is a third now, and with a later build the tap did its action on that pedal. There too, **Don't save** put back what was saved after a change of what two switches do together, the list of presets followed a bank step made on the pedal, and a preset came when its switch was pressed, with two switches together still stepping the bank. Not tried: saving by a hold while a preset comes at the press. The note in Custom where the part for two switches was missing was checked on the page only.
:::

## On while held

**On while held** is a choice for the hold of A, B or C: the block you choose, as for Toggle block, is on while the switch is held and off when you let go; a boost for a solo, for example. A block that was on already stays as it was. The tap of the switch stays what it was: a press shorter than a third of a second is the tap, a longer one the hold (the same for a ramp).

## Ramps: a knob that moves while you stand on the switch

**Ramp while held** is a choice for the hold of A, B or C, in Stomp, Scenes and Custom: while the switch is held, a knob of a block goes to where you set it, in the time you give it, and when you let go it goes back to where the preset has it, in its own time. A tremolo that speeds up while you stand on the switch, for example.

1. Choose **Ramp while held** for the hold of a switch.
2. Choose the block (the first of its kind in the chain, in every preset that has one) and the knob.
3. Set where the knob goes, and the two times, up to 12.75 seconds each.

What to know about it:

- A tap of the switch stays what it was, and acts when you let go. The ramp starts after a fifth of a second held, and the switch then does nothing else, also when it is let go.
- When the tap and the double press of that switch do nothing, the ramp starts at once (after 45 ms, the time a pair waits).
- Pressed together with another switch it is a pair as before.
- A preset or a scene that changes ends the ramp.

**Ramp on/off** is the same for the tap: one press sends the knob to where you set it, where it stays, and the next brings it back, each in its time. The switch is then the ramp's alone. With the tuner on, a press of it closes the tuner.

**Switch the block on while it moves** lets a ramp turn its block on when it starts, and off again when it is back: a pitch glide or a swell that is only there while it is used. See [Pitch Glide](effects.md#pitch-glide) for an example.

## Where your own actions are kept

**Save to pedal** keeps what the switches do on the pedal. Your own actions that Custom brings back after Stomp or Scenes are kept on the computer that made them, not on the pedal.

## See also

- [On the pedal](pedal.md): what the switches do as the pedal comes.
- [Stage view](stage-view.md): the same actions as tiles on a screen, and tiles of your own that need not be on the footswitches.
- [MIDI](midi.md): the same actions from a controller.
