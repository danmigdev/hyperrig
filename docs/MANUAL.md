# HyperRig on the TANK-MINI: manual

This manual says what each thing does. The [guide](https://danmigdev.github.io/hyperrig/) goes through the same one task at a
time, with pictures; each release from 1.3.0 on has it as `HyperRig-X.Y.Z-guide.zip`, to read without a network.

## On the pedal

| Do | What happens |
|---|---|
| A, B or C | That preset of the bank |
| The same again | Bypass |
| A, B or C held one second | Saves there |
| A+B | The bank before |
| B+C | The next bank |
| B+C held one second | Tuner; a tap closes it |
| A+B held three seconds | Bluetooth on, and for one minute a computer may unlock editing over Bluetooth (the lights pulse blue). A pedal that [started without Bluetooth](#a-pedal-without-bluetooth) restarts with it |
| A+B held six seconds | Bluetooth off |
| The wheel | Volume; in the editor it can be switched off |

The editor shows the battery at the top. There are 30 presets, 1A to 10C. Under a tenth of the battery the light of the preset flashes
every eight seconds.

## Footswitches

In the editor, **Footswitches** has the lights, and one choice of what A, B and C do:

| | Tap | Held one second | A+B, B+C |
|---|---|---|---|
| **Presets** | A preset of the bank; again, bypass | Saves there | The bank; B+C held, the tuner |
| **Stomp** | Its block on and off | Nothing | The preset before and the next; B+C held, the tuner |
| **Scenes** | Three scenes | A the preset before, C the next | The three scenes before and the next; B+C held, the tuner |

For Stomp, choose the block of each switch there. It is the same for every preset: the first
delay, for example, or nothing in a preset without one. Any other action can be given to a tap, a
hold or a double press; the choice is then called **Custom**. **Save to pedal** keeps it. **Custom** is always
among the choices: with no actions of your own yet, it starts from what the switches do now; after Stomp or Scenes
replaced your own actions on the pedal, it brings them back, as this computer keeps them.

**A preset when the switch is pressed.** In Presets a preset comes when its switch is let go, because
holding the switch for a second saves there. With Presets chosen, **Change the preset when the switch
is pressed** makes it come at the press instead, 45 ms after it: within that time two switches pressed
together are still a pair, for the bank. While this is on, holding the switch of another preset no
longer saves what plays into that preset, because that preset has come. Holding the switch of the
preset that plays, or of an empty place, saves there as before, and **Save as** in the editor makes a
copy. It is off at first, and **Save to pedal** keeps it.

**Two switches together** in Custom: under the switches, A+B and B+C each have a tap and a hold
(one second), chosen as a switch's are: the preset before and the next, the tuner, a block, a
scene. The pairs alone can also be **Next bank** and **Previous bank**: the same place in the next
bank or in the one before, 2B from 1B for example, around the ten banks. When no preset is in that
place, nothing happens. With none chosen the pairs do nothing, as before. With one chosen, a switch pressed alone
waits 45 ms for its neighbour before it acts. Stomp and Scenes keep their own pairs. Beside the preset's name, the editor marks a pedal that is bypassed or in live mode.

**The next and the previous preset or scene**, wherever they are chosen (a switch or a pair in
Custom, the pairs of Stomp, A and C held in Scenes, the stage view, MIDI), go to another one that
is there. When there is no other, with one preset or with one scene, the step does nothing: what
plays is not loaded again, and what you changed and did not save stays. A preset or a scene that
a switch of Custom or Scenes, or a MIDI message, chooses by its number is loaded as before, also
when it plays already.

**Ramp while held** is a choice for the hold of A, B or C, in Stomp, Scenes and Custom: while the
switch is held, a knob of a block goes to where you set it, in the time you give it, and when you
let go it goes back to where the preset has it, in its own time. A tremolo that speeds up while you
stand on the switch, for example: choose the block (the first of its kind in the chain, in every
preset that has one), the knob, where it goes, and the two times, up to 12.75 seconds each. A tap
of the switch stays what it was, and acts when you let go; the ramp starts after a fifth of a
second held, and the switch then does nothing else, also when it is let go. When the tap and the
double press of that switch do nothing, the ramp starts at once (after 45 ms, the time a pair
waits). Pressed together with another switch it is a pair as before. A preset or a scene that
changes ends the ramp.

**Ramp on/off** is the same for the tap: one press sends the knob to where you set it, where it
stays, and the next brings it back, each in its time. The switch is then the ramp's alone. With
the tuner on, a press of it closes the tuner. **Switch the block on while it moves** lets a ramp
turn its block on when it starts, and off again when it is back: a pitch glide or a swell that is
only there while it is used.

**On while held** is a choice for the hold of A, B or C: the block you choose, as for Toggle block,
is on while the switch is held and off when you let go; a boost for a solo, for example. A block
that was on already stays as it was. The tap of the switch stays what it was: a press shorter than a third of a second is
the tap, a longer one the hold (the same for a ramp).

## The editor

It finds the pedal by itself. **Ctrl +** and **Ctrl -** make everything larger and smaller.

**Presets** are on the left, in banks of three. **+** makes a new, empty one.

**Saving:** the line under the preset's name says whether it is saved, and where **Save** writes;
Ctrl+S does the same. **Discard** goes back to what is saved. **Save as** keeps it in another
slot, with its name: use it for a copy, or for a new preset that has no slot yet.

**Undo:** **Undo** and **Redo** beside the save line, or Ctrl+Z and Ctrl+Y, take back what you changed in a preset, a
step at a time: a knob turned, a block switched, added, moved or taken away, another capture. Nothing is saved by it:
the save line still says what is not saved. Another preset starts anew. A block added is taken away again, one taken
away is added again in its place, as you would do it yourself, so the preset stays the one it is; the sound stops for a
moment meanwhile.

**Copies of your presets:** while the pedal is connected by the cable, the program keeps a copy of each preset on
this computer, as the pedal stores it, with its scenes; the last five versions of each, a new one after each save.
Nothing is loaded for it and nothing is heard. In **Settings**, **Presets**, **Earlier versions…** puts one back into its slot or into
a free one.

**Files:** the buttons above the list save one preset, or all of them, to a file, and load them
back: all at once, each to the slot it came from, or one, which you then save where you want it.

**Presets to start with:** after HyperRig's first install, on a pedal that has none, the editor puts
three in 1A to 1C: **Clean**, **Crunch** and **Lead**, built-in blocks only. Their cab is HyperRig's
own IR, made from filters (`tools/make_factory_presets.py`), in the first free cab slot. They are in
the program's folder `presets` too, with the cab as a WAV file: **Try from files...** plays them.

**Names:** the pencil beside the preset's name and the one beside the scenes; Enter keeps the new
name, Esc leaves the old one. A preset has up to 23 letters, a scene up to 15, plain letters and
digits. A new preset, or one from a file, can be named before it is saved.

**Knobs:** drag them, or turn the wheel over them; Shift makes both fine. A click on the value under a knob lets you
type it, in its unit (ms, Hz or kHz, dB, %) or one of its words (Off); Enter sets the nearest value the knob has,
Esc leaves it. With the keyboard, the arrows move a knob, Shift and the arrows by its finest step.

**The chain** is in the middle. **+** adds a block, dragging moves it, and a block can be put on
two paths, A and B. The amp is a block too: a NAM capture. A chain holds 16 blocks besides it; with
it, 10 fit before it and 10 after. How many fit also depends on the pedal's time and memory: the
numbers at the top say what is left, and when there is no more time for a block the pedal lets it
go by.

**Replace a block** from its menu, with the right button on it or Shift+F10: under **Replace with**
the blocks of its own kind come first, and each says whether it fits. The new block takes the old
one's place, its path, and is on in the scenes where the old one was on; its knobs start at their
usual values. The sound stops for a moment, once. When the new block does not fit, the old one
stays as it was, in every scene, and the editor says why.

**Captures and cabs:** open the library of the amp or of a Cab IR block, and load a `.nam` or a
`.wav` file, or press **Browse TONE3000**. A capture must be of architecture A2. There are 15
places for captures and 8 for cabs (seven of 85 ms, the last of 42 ms). A capture that keeps knobs of
its amp (a parametric one, of three channels) shows them in place of Gain, Bass, Mid, Treble and
Presence, by their names and numbers; presets and scenes keep them.

**Cab:** **Low cut** takes the boom away and **High cut** the fizz. Off is no cut. They can be turned while you
play; each takes some 3 % of the CPU while it is on. An older HyperRig plays the preset without them.

**Trying** plays a sound on the pedal before anything is saved; see below.

**Tap** the tempo or type it. **Tuner** shows the note. **Stage** is a large view for playing; see below.

## Trying a sound

| What | Where |
|---|---|
| Presets from files | **Try from files...**, above the list of presets; several files at once, if you like |
| Captures and cabs from files | **Try a file...**, in their library; several at once |
| Captures and cabs of TONE3000 | **Try it**, where you choose the tone |
| Presets of Patchstorage | The **Patchstorage** button (its logo), above the list |

You hear it at once, and nothing is saved on the pedal. A bar at the top says what you are
trying, whose it is and under which licence. **Previous** and **Next** go through the list.

- **Volume.** It starts quietly and rises by itself, up to the preset's own volume and never above
  the limit: 0 dB, or the volume of your own preset. It stops rising when the output is loud.
  **Quieter** and **Louder** change it. A capture or a cab rises to the volume of your preset.
- **Back** puts back what was playing: the preset, the scene, the capture, the cab, and the changes
  you had not saved. When something could not come back, it is asked before the try, and you can
  save it first: blocks you added or took away, a capture or a cab that is in no slot.
- **Keep** asks for a slot and a name. A preset is kept as you hear it. The capture and the cab it
  brings go to free slots, if you want them.

Before a preset is tried you see what it needs and this pedal does not have. Its scenes can be
tried too; each comes at its own volume. A preset that is chosen with a switch on the pedal ends the
try. While one is loading, a switch only stops it. If the pedal is switched off, what you tried is
gone, and the presets are as they were. A preset with more than one cab of its own plays with one of
them until it is kept.

**Patchstorage's list** can be sorted: the newest first, the most downloaded, or the most liked. It
sorts what you searched for too.

**Sharing yours:** export a preset to a file and give it to Patchstorage on its own page, in your
browser, with your own account (**Share your own...**). The program sends nothing.

**Backup:** in **Settings**, **Presets**, **Back up the pedal...** puts everything in one file: the presets, the captures
and cabs with the slot each is in, and the settings. It loads each preset, so the sound is muted for a
moment, and nothing on the pedal is changed. **Restore a backup...** puts back what you tick; what the
pedal has already is not sent again, and what is not in the file stays unless you tick that it should be
erased. It offers a backup of the pedal as it is now first. MIDI over USB stays on or off as it was.
Import also takes the file.

**CPU overload:** when the pedal runs out of time while a preset plays, it lowers the oversampling of a block
or switches one off by itself, and the editor says which. **Turn it on** in that message switches it on again.
While music plays over Bluetooth the message says so, since the music takes some of the time for effects.

## Stage view

**Stage**, at the bottom of the chain, fills the screen with what you need while you play, large enough to read from
two metres on a tablet on a stand. At first, above: what the switches do now: the blocks in Stomp (a block that is on is a
filled tile), the three scenes in Scenes, your own actions in Custom with A+B and B+C beside them, and in Presets
the scenes of the preset. Below: the bank, its three presets and a tile with the bank before and the next, ten
banks. What plays is filled bright. Tap a tile as you would press the switch; a preset of the bank loads at once.
Upright, the tiles stand two by two.

**Far view** and **Near view**: the near view adds the double press and the hold of each switch, for setting up.
**Quick EQ** opens the global EQ and the input's high-pass of Settings as large sliders: they act as you move
them, and **Save to pedal** keeps them. **Tuner** covers the whole screen. The lock, at the right, keeps hands off
the screen: hold it for a second to unlock. Esc closes Quick EQ or Rows first, then the stage view.

**Rows**, in the near view, chooses what fills each row:

| Row | What it shows |
|---|---|
| Switches | What the switches do now, as above |
| Bank | The bank's three presets and the tile with the bank before and the next |
| Setlist | Up to eight presets, in the order you choose; a tap loads one |
| Scenes | Every scene of the preset that plays |
| My tiles | Up to eight tiles, each with an action chosen as for a switch: a scene, a preset (and its scene), the next or the preset before, the next or the scene before, tap tempo, a block on and off, the tuner, the amp. They need not be on the footswitches |
| Nothing | The other row takes the whole screen |

Switches, Bank and Scenes are in one row at most: choosing one for a row that the other row has swaps the two. In a setlist
and in your tiles, the arrows move one, and the cross takes it out. Six or more tiles in a row stand on two lines; upright,
three or more do. Changes show at once; **Save to pedal** keeps them on the pedal, so they are the same on every computer and
phone. **As at first** brings back the switches above and the bank below.

## Scenes

A preset has up to eight: the same blocks, amp and cabinet, with other knobs and other blocks on
or off. **+ add** makes one, with the sound as it is at that moment. A scene comes at once,
without a gap, and the knobs move smoothly; another preset takes a moment.

**A capture for each scene:** in the amp's panel, **Capture for** says **All scenes** or **This scene**. With
**This scene** the capture you choose, load from a file or keep while trying is for the scene that is on, and
the others keep theirs. A scene takes its capture from the library. Such a preset is for this HyperRig: an
older one shows its place as empty. When a scene or a preset brings another capture, the amp fades out
and in again: a short gap in the amp, while the cab, the delays and the reverbs ring on.

Adding, replacing, moving or taking away a block, or another IR, is for the whole preset. A block
you add is in every scene, as it stands when you choose another scene or save; from then on each
scene has its own. For a block that only one scene shall have, switch it off in the others.

Eight scenes always fit with up to eleven blocks; with more it depends on how many knobs differ,
and the editor says when there is no room. A preset that uses more than four scenes is for a
HyperRig that has eight.

## Bluetooth

The program can edit the pedal over Bluetooth, without the cable, on a computer that has Bluetooth.
Turn Bluetooth on at the pedal (A+B held three seconds) and keep the pedal near the computer. In the
program, **Connect via Bluetooth** is on the screen shown when nothing is connected, and in the menu of
the connection, which also has **Connect via USB** to go back to the cable. The pedal shows as
**HyperRig** and four characters; when there are several, the program asks which one.

Editing is locked until the pedal lets the computer in. A computer that was connected once with the
cable is let in at once. Otherwise the editor says **Editing is locked** and only looks, with a bar
across the top: hold A and B on the pedal for three seconds, let go, and within one minute press
**Unlock editing**. The computer then stays unlocked; the pedal keeps up to four. Connecting within that
minute unlocks it by itself. In the menu of the connection, **Let another device in** opens the same minute
from a computer that is in, and **Forget phones and computers…** makes every phone pair again and every
computer be let in again.

Everything the editor does over the cable it does over Bluetooth, except **Level volumes** and updates of
the firmware: they need the cable. The pedal ends a link when the editor disconnects, and a link on
which nothing came for 90 seconds, so that a computer that keeps it after the program has closed does
not hold the pedal. While it connects, the program says so, and how far it is: over Bluetooth it may
take up to half a minute, and when a connection does not come at once the editor tries again by itself.
When the link is lost, because the pedal was turned off or went out of reach, the editor reconnects by
itself for three minutes. The program starts the way it was connected last: over Bluetooth, even with
the cable in for power, and over the cable when the pedal is not found over Bluetooth.

### A pedal without Bluetooth

Since 1.3.0 a pedal that is only used on the cable can start without Bluetooth, and the memory Bluetooth takes then goes to
the sound. In the editor, over the cable: **Settings**, **Connections**, **Bluetooth**, **When the pedal starts**: **Off**.
The pedal restarts, which takes a few seconds and stops the sound meanwhile, and the editor finds it again by itself.

On the pedal it was measured on, that gave 34 KB: 16 KB more room for effects and 18 KB more free memory (a capture with a
cab IR, a delay and Ambience left 47 KB free instead of 29 KB). The time a block of sound takes did not change on average;
the longest blocks were 1 to 3% shorter.

While it is off, nothing reaches the pedal over Bluetooth: not the editor or the Android app, not a Bluetooth MIDI
controller, not music from a phone. To have it again, choose **On** in the same place, or hold A and B on the pedal for
three seconds and let go: the pedal restarts with Bluetooth when the switches are up, and its lights then pulse blue for
one minute, in which a device may pair or be let in, as after the same hold on a pedal with Bluetooth. Take your feet off
the switches for that restart: a pedal that starts with a switch held goes to its update mode instead of playing, and
switching it off and on again without touching them brings it back. A preset made while Bluetooth was off can need the
room it had then, and lose an effect when Bluetooth is back.

A+B held six seconds is something else: it turns the radio off at once, without a restart, and the memory stays taken.

## MIDI

The pedal can be a MIDI device over the USB cable: a program, or another device through a computer or a USB MIDI host,
changes its presets, scenes and blocks, and follows what you change on the pedal. It is off at first. In the editor,
**Settings**, **Controls**, **MIDI**: turn it **On**. The pedal leaves the computer for a moment and comes back with it; when the
editor does not find it again, the pedal turns it off by itself. **Save to pedal** keeps it on.

| Message | |
|---|---|
| Program change 1 to 30 | Presets 1A to 10C |
| Controller 20 | Scene: 0 to 7; 8 the next, 9 the one before |
| Controllers 102 to 117 | The blocks by their place in the chain: on from 64 |
| Controllers 21, 22, 24 | Bypass, tuner, amp: on from 64 |
| Controller 23 | Tap tempo |
| Controller 7 | Volume |
| MIDI clock | Tempo |

**What the messages do** changes the numbers, and gives up to four controllers a knob of a block each, as with an
expression pedal. The channels are beside it. Whatever changes on the pedal is sent out, also what a message
changed, so the lights of a controller follow the pedal; when the pedal comes to the computer or the host, it sends
its whole state at once.

**Your own messages:** in the same place, up to 24 messages of your controller, each to an action: a scene,
a preset, the next or the preset before, a scene step, tap, a block on and off, the tuner, the amp, a block on
while a key or a switch of the controller is held, a knob of a block along its way, the next bank or the bank
before, the volume, the next guitar. **Learn** waits ten seconds for the controller: press what you want on it. A program change
or a controller can ask for one value only (controller 20 at 3, for example). Your messages come before the
numbers above. What one acts on is sent back when it changes on the pedal, so the controller's lights follow.
**Save to pedal** keeps them.

Every message, what the pedal sends back and when, for a controller or an app, is in the
[MIDI reference](MIDI_REFERENCE.md).

### MIDI over Bluetooth

The pedal is a Bluetooth MIDI device too: a wireless MIDI controller, or a MIDI app on a phone, a tablet or a
computer, plays it with the same messages as over the cable, and the pedal sends its changes back the same way.

1. Turn Bluetooth on at the pedal: hold A and B for three seconds. Its lights pulse blue for one minute.
2. Within that minute, connect from the controller or the app, where the pedal shows as **HyperRig** and four
   characters, and let it pair.
3. From then on it connects by itself whenever Bluetooth is on at the pedal, and gets the whole state of the
   pedal when it does.

Many controllers ask to pair each time they connect. The pedal remembers the last four controllers that paired
within the minute, and lets them pair again by themselves; it keeps this with HyperRig's settings (on a pedal where
those were never saved, **Save to pedal** keeps it). Such a controller only plays the pedal: it cannot change its
settings as the editor does. The pedal keeps a controller's link for as long as the controller keeps it.

Only a device that has paired is heard and told anything. The settings of **MIDI** in the editor, and your own
messages, are the same for the cable and for Bluetooth. **Forget phones and computers…** forgets the
controllers too.

## USB audio

The pedal as a sound card over the USB cable. What it plays goes to the computer or the phone as an input of two channels at
48 kHz, to record it; and what the computer plays comes out of the pedal, beside its own sound, to play along with a song or a
backing track. The recording has the pedal's sound alone, without what the computer plays. The computer's volume sets how loud
that is.

In the editor, **Settings**, **Connections**, **USB audio**: **On**. The pedal restarts, which takes a few seconds and stops the
sound meanwhile, and comes back as a sound card too; the editor finds it again by itself. It stays a sound card through
restarts until you choose **Off**. On Windows it is **Microphone (Tank-M HyperRig)** among the inputs, and **Speakers (Tank-M
HyperRig)** among the outputs. While a computer records, and while it plays, it takes a little of the room for blocks.

The restart is new in 1.3.0, and it is what gives memory back: while USB audio is off, the pedal keeps the 10 KB of memory that
USB audio needs for the sound instead (on the pedal it was measured on, a capture with a cab IR, a delay and Ambience left
29 KB free with USB audio off and 19 KB with it on). After **Off**, that memory is with the sound again from the pedal's next
start. When a computer does not take the sound card, the pedal goes on without it until it is started again.

## Bluetooth audio

The pedal as a Bluetooth speaker for a phone: the music the phone plays comes out of the pedal, beside its own sound, to play
along with a song or a backing track without a cable. Nothing has to be turned on in the editor.

Since 1.3.0 every HyperRig has it: there is one firmware, where 1.1.1 and 1.2.0 had one with Bluetooth audio and one
without. Having it costs little while no music plays: on the pedal it was measured on, about 5 KB less free memory and
about 1% more of the processor's time than the firmware without it; a pedal that never uses Bluetooth can
[start without it](#a-pedal-without-bluetooth) and have all of its memory. A very heavy preset may still not fit whole, and then
the block that does not fit is left out; loading a capture or a cab IR, or saving a preset, can be refused when the memory
is used up.

1. Hold A and B on the pedal for three seconds. Its lights pulse blue for one minute.
2. Within that minute, in the phone's Bluetooth settings, choose **HyperRig** and four characters with the headphones symbol,
   and accept the request to pair. The phone lists the pedal twice when it also sees it as a device to edit: the entry with the
   headphones is the one for music.
3. Play something on the phone. Its volume sets how loud the music is.

A phone can only pair inside that minute. If the music breaks up, bring the phone close to the pedal, turn its Wi-Fi off and
play a song stored on it: in a trial, music that broke up played correctly that way.

After the pedal was off, a phone that has paired does not come back by itself, and choosing the pedal on the phone is not
enough: the pedal takes a connection for music only within its minute. Hold A and B for three seconds again, and within
the minute choose the pedal's entry with the headphones in the phone's Bluetooth settings.

Beside a capture the music also needs the processor's time. The pedal decodes it on its second processor core, and since
1.3.0 a capture with a compressor, a delay and Ambience played with music without a break on the pedal it was tried on,
which ran at 396 MHz. At the standard speed, 360 MHz, a capture with music leaves the effects no time, and the pedal
leaves them out: [test the pedal's processor speed](#processor-speed) first.

A phone that streams sends the music in groups of packets with short pauses between them. The pedal therefore keeps a
reserve of about 90 ms of music before it plays it, so the music is heard that much later than on the phone, which does
not matter for playing along; the guitar's own sound is not delayed. With that reserve the music played without a hole on
the pedal it was tried on, also with its heaviest preset and through a change of preset. A very heavy preset that is
loaded while music plays can lose a block, since the music takes some of the time for effects: on the pedal it was
measured on, the time for effects beside a capture fell from about 22,000 to about 8,000 to 12,000 of the pedal's ticks.
The editor then says which block was left out, whoever loaded the preset, and that music is playing; with the music
stopped, loading the preset again brings it back whole. A preset that loaded whole can still be too much while the music
plays: the pedal then lowers the oversampling of a block or switches a block off, as in any CPU overload, and that
message says that music is playing too. Such a block stays as the pedal left it until the preset is loaded again: do not
save the preset meanwhile. What was tried, and what was not, is in the [limits](#limits).

## Level volumes

**Level volumes…**, under the list of presets and behind the gains at the top, sets the output gains
so that the same stroke of your guitar is as loud in every sound: clean, crunch or distorted.

1. **Record my guitar**, once: play chords and single notes for some ten seconds, as you do on
   stage. The pedal plays the strokes itself from then on. Record again with another guitar, or
   choose built-in strokes, which are less accurate.
2. Choose **this scene**, **this preset** with its scenes, or **all presets**, and press **Measure**.
   The pedal is silent meanwhile, some fifteen seconds for each sound. A footswitch stops it, and
   nothing is changed.
3. The list says how loud each is now, and its gain before and after. **−** and **+** at the top
   move all of them, those of a row only that one. "Loud notes reach the limiter" says where the
   sound would change: choose a softer volume, or leave it.
4. **Save** writes the gains. Nothing else of the presets changes. For a single scene it sets the
   gain, and you save the preset as usual.

Save or discard your changes first, or only this scene can be measured.

## Acoustic

Put it in a chain without the amp, before delays and reverbs. With the amp on there is room for
6 strings, not for 12: the pedal then lets the block go by.

| Control | |
|---|---|
| Strings | **6** or **12**. 12 uses more of the pedal |
| Body | How much of the wooden box is heard |
| Top | Brightness: less for a bright pickup, more for a dark one |
| Decay | How fast notes die. 0 keeps the sustain of the electric |
| Air | The wood, and the room around a near microphone |
| Doubles | The second strings, with 12 |
| Level | Loudness |

The low strings of a 12-string are doubled an octave above, the thin ones in unison. On the
lowest strings the octave takes a moment to be there in full.

## Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble

**Octaver** (in Pitch) plays one octave below, two below and one above beside your sound, for single
notes: a chord has no single octave. Put it first, before drives and the amp. Octave +1 is
clearest high on the neck with the neck pickup; Fuzz pushes it.

**Swell** (in Dynamics) takes the pick away: every note grows over the time of Attack. If held chords
start again by themselves, turn Sensitivity down; if a note does not swell, turn it up.

**Reverse Delay** (in Delay) plays what you played backwards, in pieces as long as Time. Up to the
middle of Mix it comes in beside your sound, from there your sound goes out.

**Vintage Delay** (in Delay): repeats that grow darker and softer, with a slow waver (Depth), as of an old
delay. While Time is turned the pitch bends. At a Feedback of 100 the repeats go on and slowly fade.

**Ensemble** (in Modulation): three voices of your sound, each a little late and a little out of tune, as in
the string machines of the seventies. It is about as loud at every Mix.

## Settings

The gear at the top right opens six categories. Choose one instead of scrolling through all the settings.

| Category | What is there |
|---|---|
| Sound | Global EQ, input filters, output limiter, tails and smooth scene changes |
| Controls | Footswitches and lights, MIDI channels and message mapping |
| Connections | USB audio, when the connected pedal supports it |
| Presets | Back up or restore the pedal; earlier versions of presets on this computer |
| App & help | Keyboard shortcuts, the tour, support links and TONE3000 account options when available |
| Maintenance | Firmware installation, update and restore in the desktop program; the processor's speed; audio-engine controls and diagnostics |

**Save to pedal** and the unsaved-changes indicator stay visible in every category. Changing categories neither saves nor
undoes your changes. Closing still offers to save, discard or continue editing. App-only options remain on this computer.

## Processor speed

The pedal's processor starts at its standard speed, 360 MHz. Most can run faster, and a faster processor has more time for
every block of sound: more effects fit beside a capture, and the music from a phone over Bluetooth plays beside a capture
and its effects, which the standard speed has no time for.

In **Settings**, under **Maintenance**, **Processor speed** says the speed the pedal runs at. **Test this pedal…** makes the
pedal try three faster speeds (372, 384 and 396 MHz), about 15 seconds each, with the sound of the preset that is loaded.
The pedal is silent meanwhile and leaves the computer; after about a minute it comes back by itself, the editor connects
again and says what the pedal found. A speed that does not pass is not used: the pedal goes on at the fastest that passed,
and keeps that with its settings, through updates too. The test needs the USB cable, and runs only when you ask for it.

**Standard speed** makes the pedal forget what its test found and run at 360 MHz again.

What was tried, and what was not, is in the [limits](#limits).

## Settings for every preset

In **Settings**, choose **Sound**. These controls are heard in every preset, in bypass too, and at once; they
are in no preset. **Save to pedal** keeps them when the pedal is switched off: until then the line beside
the button says *Unsaved changes*, and closing the window asks.

| | |
|---|---|
| Global EQ | Five bands at the end of the chain, 12 dB up or down: 100 Hz and 7 kHz are shelves. **On** switches it off and on again, **Set flat** takes it away. With stereo it makes the sound mono |
| High-pass | Takes away what is below this frequency at the input: rumble. At first 55 Hz |
| Low-pass | Takes away what is above this frequency at the input, before the guitar's profile and the amp: hiss, and the harshness of a pick. Off at first; 3 to 12 kHz, 12 dB an octave |
| Cancel the pedal's own whine | A faint tone of the electronics: the pedal learns it in silence, and takes it away |
| Output limiter | Holds the output under the ceiling, so that it does not clip. Release is how fast it lets go |
| Let tails ring out | Delays and reverbs end by themselves when they are switched off, or when another preset comes: up to four of them, some four seconds at most, and they fade at the end. Each needs one of the 16 places, memory and time of the pedal's processor: with a preset that is nearly full they stop at once |
| Smooth scene changes | The knobs move to the new scene; off, they jump |

Each band of the EQ that is in use takes about 3 % of the pedal's time for blocks, and so does the
low-pass while it is on. Where there is no room for one of them the editor says so; a preset that is nearly full may start with a block switched off.

**Input level of a capture:** in the amp's block, **Calibrate** listens to the guitar for as long as
you play your loudest chords, then suggests the input trim for that capture. Nothing is changed until
you press the button that sets it, and it stops by itself after three minutes.

## Guitars

**GUITAR**, in the row of **Tuner** and **Footswitches**, opens the guitars, and shows the name of the one in use. There are up to
four guitar profiles, and the one in use, or none: a tap on a name at the top puts that guitar in use. A profile is the input as one
guitar needs it, for every preset: an offset that brings it to the level your presets were made for, a low cut (for a piezo, or a
bright guitar), and an input gate (for single coils that hum). **Measure** listens while you play your loudest chords for ten
seconds, through a preset with an amp capture; measure the guitar your presets were made with as the first one, and the others are
brought to it. The low cut and the gate take a little of the room for blocks, as the global EQ does; the offset none. Changes are
heard at once; **Save to pedal** keeps them, and the one in use, and closing with changes that are not saved asks.

**Next guitar** puts the next guitar that has a name in use: as the action of a pair of switches (A+B or B+C in Custom), as a tile
of your own on the stage view, and as one of your own MIDI messages.

## Harmonizer

It hears the note you play and adds one or two voices at an interval of a key and a scale. Put it
before the amp and before distortions, delays and reverbs; a compressor may go before it.

| Control | |
|---|---|
| Key, Scale | Of the song: the voices stay in it. **Fixed** scales give every note the same interval |
| Voice 1, Voice 2 | What the voice sings to your note: from an octave below to an octave above, or Off |
| Balance | 0 is the voice 1 alone, 50 both, 100 the voice 2 alone |
| Mix | 0 is your guitar alone, 50 both, 100 the voices alone |
| Level | Loudness |

It is for single notes. Bends and vibrato take the voices with them. A chord is moved as it is and a
little softer: a power chord at the interval of its root, another one at that of its root if it has a
clear one, or of the last note. For other chords choose a fixed scale and a fifth or an octave. It
follows the reference of the tuner. Each voice uses more of the pedal.

## Pitch Glide

One voice of your sound whose pitch slides from where you play to an interval and back, as the
**Bend** knob moves: a footswitch's ramp, a MIDI controller (an expression pedal through one), or
your hand. Put it before the amp and before distortions, delays and reverbs.

| Control | |
|---|---|
| Interval | Where the voice goes at full bend: up to two octaves up or down |
| Bend | How far along the way it is: 0 is the note you play, 100 the interval |
| Mix | 100 is the voice alone, so the bend is all you hear. Lower, your guitar plays beside it, and at rest only your guitar is heard |
| Level | Loudness |

To glide while a switch is held: in Footswitches, choose **Ramp while held** for its hold, the
block Pitch Glide, the knob Bend, 100, and the times up and back. With nothing on the switch's
tap and double press the glide starts at once. To glide up with one press and back with the next,
choose **Ramp on/off** for its tap instead.

It hears the note you play, as the harmonizer does, and is cleanest on single notes and power
chords; full chords move as well, less cleanly. Its sound comes 0.7 ms after your guitar. It uses a
little more of the pedal than the harmonizer with one voice.

## Ambience

A small room (in Reverb) that takes about half of what the lightest of the other reverbs takes, so that it fits beside a
drive, a delay and a modulation. Put it at the end of the chain, after the amp and the cab.

| Control | |
|---|---|
| Decay | How long the room rings on: a small room at 0, some two seconds at 100 |
| Tone | How bright it is. Lower, it grows darker as it rings |
| Mix | Up to 50 the room comes in beside your sound, from there your sound goes out |
| Level | Loudness |

Its sound is darker than the other reverbs': the room works at a quarter of the rate of the rest, up to some 5 kHz. After it
is switched on, the room starts to ring some 42 ms later.

## Dual Delay

Two repeats of what you play (in Delay): the second at the time, the first at a part of it, as a dotted eighth and a quarter. While
you play the repeats go down, and they come up when you rest, so they fill the gaps and not the notes.

| Control | |
|---|---|
| Time | When the second repeat comes, with Sync free |
| Ratio | When the first comes, as a part of the time: 75 is a dotted eighth against a quarter, 50 an eighth |
| Feedback | More repeats of the second |
| Duck | How far the repeats go down while you play: 24 dB at 100, none at 0 |
| Mix | Up to 50 the repeats come in beside your sound, from there your sound goes out |
| Level | Loudness |
| Sync | The time as a note of the tap tempo (a quarter, a dotted eighth, an eighth, a triplet...), as the Delay has it; free is Time |

With Sync the time follows the tempo that is tapped, typed in the editor or sent by MIDI clock, up to one second.

## Limits

- Windows only. The program is not signed.
- **One firmware since 1.3.0.** 1.1.1 and 1.2.0 had two, with and without Bluetooth audio, because the one with it had much
  less memory (about 73 KB free beside a capture on 1.2.0, about 14 KB on 1.1.1). On one pedal at 396 MHz, with no music
  playing, the two builds of 1.3.0 were read on the same four presets: the one with Bluetooth audio had 4,960 bytes less
  free memory on each, its block of sound took about 1% longer, and both loaded a capture with a cab IR, a delay and
  Ambience whole. That pedal went from one to the other and back with its presets kept each time. The update from each
  firmware of 1.2.0 was tried on that pedal with a program the release's builder made of a development version of 1.3.0:
  one question, about 35 seconds, and the presets, the settings and the processor's speed were as before. Not tried: the
  same with the program of the release itself, and on a pedal that still has an older HyperRig.
- **A pedal without Bluetooth** was tried on one pedal at 396 MHz, over the cable, from the editor and from the console: off
  and on again several times, with the memory and the time of a block read in each state on three presets, once each.
  The way back on the pedal: opening its minute for a new device from the console restarted it with Bluetooth. Holding A
  and B was tried with the first build of it, which restarted while the switches were still held: the pedal came up in
  its update mode, and switching it off and on again without touching the switches brought it back. The build after it
  waits until the switches are up and opens the minute after the restart; on that pedal it restarted after the switches
  were let go and its lights pulsed blue, once. After a restart the phone that had been paired for music did not come
  back by itself: it connected when the minute was opened and its entry tapped. The test of the
  [processor speed](#processor-speed) ran on that pedal without Bluetooth and passed as with it. Not tried: a preset that
  only fits without Bluetooth, loaded with Bluetooth back.
- **Memory with HyperRig.** Beside a capture, about 94 KB are for blocks. A capture, a cab IR, a delay and one of the large
  reverbs (Hybrid, Cloud, Plate, Shimmer, Reverb 2: 41 to 55 KB) do not fit together; Ambience (5 KB) or Spring (6 KB)
  may, if the pedal has the time for them.
- **Processor speed** was tried on one pedal: its test passed 372, 384 and 396 MHz every time it ran, and the pedal
  played at 396 MHz through an evening of trials with captures, effects and music from a phone. Not tried: another
  pedal, a warm pedal on a stage, a long session, the test over a preset of every kind. A pedal that passes on the desk
  may not pass warm. On that pedal, after stops that were forced at the faster speed, it started again at the standard
  speed for that session, kept what its test had found, and went back to the faster speed at its next normal start. If
  a pedal stops or sounds wrong after the test, choose **Standard speed** ([Processor speed](#processor-speed)).
- **Bluetooth audio** was tried with one Android phone on one pedal (1.1.0, 1.1.1 and 1.2.0): pairing, and its music at the
  output. On 1.2.0, whose Bluetooth parts run from flash, the music played correctly with the phone close to the pedal; how
  much of the stream arrived was not measured there.
  On 1.1.1 the music broke up at first, and as much with the Bluetooth parts of 1.1.0: about half of it reached the pedal.
  With the phone close to the pedal, its Wi-Fi off and a song stored on it, all of it arrived and it played correctly. A
  Windows computer paired too, but over that computer's link only a third to a half of the stream arrived: from a computer
  the music would break up. Not tried: another phone or an iPhone, a long session, the
  editor over Bluetooth at the same time, and whether **Forget phones and computers…** also forgets a phone that paired for
  music. How much later than the phone the music is heard was not measured.
  On 1.3.0, on that pedal at 396 MHz with that phone, the pedal's own counters and the ear agreed: with a capture, a
  compressor, a delay and Ambience every frame of the music was decoded and none was missing at the output for a minute;
  with the heaviest preset tried, about one short gap in twenty seconds, and that preset lost one block when it was loaded
  with music playing. A change of preset cost two or three short gaps. At 360 MHz, with a computer as the source, a
  capture with music left the effects no time and the pedal left them out. With a computer as the source the music
  had one or two gaps in every ten seconds that the phone's did not have: its link's.
  That was with a song played steadily. Later, with the same phone playing from a streaming app over mobile data, the
  same preset had holes: 11 and then 5 in two counted minutes, about twenty heard in the first. The packets came in
  groups, with pauses of 30 to 56 ms about fourteen times a second, with an empty preset as with a capture, and under
  the capture the pedal's Bluetooth work came up to 29 ms late; the pedal held 30 ms of music. With the reserve of
  about 90 ms that the pedal keeps since then, the same source played for a counted minute on that preset and for
  another on the heaviest one, a change of preset between them, with no hole counted and none heard. Tried in a
  measuring build of the same sources, once each. The link was no steadier in those minutes: pauses of up to 67 ms,
  and the work up to 32 ms late.
  On 6 December 2026, with a later build of 1.3.0 on that pedal and the phone streaming again: a preset of a capture and
  five blocks loaded whole while the music played, and the pedal then turned the oversampling of its TS9 off; the music
  played well, by ear. The heaviest preset, with one block more, had its cab IR and then its noise gate switched off. No
  block was left out at a load that time, so the notice of a block left out was not seen on a pedal with what it says of
  the music; a test holds its words. The overload messages did not yet say that music was playing; they do since, which
  was checked on the page and not on a pedal. After the pedal was switched off and on, the phone did not come back by
  itself.
- In this version Swell and the harmonizer take about one percent more of the pedal's time than the pedal counts for
  them, in the simulator.
- **A preset when the switch is pressed** and the **low-pass** of the input were checked in the simulator (the switches
  with their times, and the filter's level at many frequencies) and tried once on one pedal: a preset came when its switch
  was pressed, before it was let go, and two switches together still stepped the bank; the low-pass was heard at 3 kHz
  and at 12 kHz, and no click was reported when it was turned. Not tried: saving by a hold while a preset comes at the
  press.
- **Steps and bank steps** as they are from 1.3.0 (a step that leaves what plays alone; the next and the previous bank for
  two switches together) were checked in the simulator and tried on one pedal with an earlier build of 1.3.0: the bank
  steps of two switches together went to the same place in the bank before and in the next and left an empty place alone,
  and a step with one scene left a turned knob where it was.
- **Footswitches** on that pedal, with a later build: the tap of a switch that also has a block on while held did its
  action, where an earlier build did nothing; **Don't save** after a change of what two switches do together put back
  what was saved; and the list of presets followed a bank step made on the pedal. The note in Custom where the part for
  two switches was missing was checked on the page only.
- Editing over Bluetooth was tried on one Windows computer with its USB Bluetooth adapter. The Android app edits over Bluetooth;
  the app of this version was checked offline only, not with a phone and a pedal. There is no app for iPhone and iPad yet.
- The second flash memory that some TANK-MINIs have (ID `0x856014`) is known to the loader and the installer from 1.1.0, in
  simulation only: no such pedal was tried.
- **MIDI** goes over the USB cable, to a computer or a USB MIDI host, and over Bluetooth; a controller plugged into
  the pedal itself is not heard. Over the cable it was tried with one computer and a MIDI monitor, over Bluetooth
  with one wireless controller.
- **USB audio**, recording and playing along, was tried with one Windows computer.
- While a device is connected over Bluetooth the pedal has less time for the blocks: a heavy preset that fits
  over the cable may have a block eased or switched off, and the editor says which.
- The copies of your presets, and your own actions that Custom brings back, are kept on the computer that made
  them, not on the pedal.
- Headphones, charging, very long sessions and a comparison with the original firmware by ear
  were not tried. In the original the pedal switches itself off three minutes after the
  battery is empty; HyperRig does not.
- The global EQ has one channel: in stereo it is mono.
- Of a chain of more than 10 blocks without the amp, the last ten are in stereo in the headphones;
  the first ones are mono. The editor says when a block becomes mono.
- The tuner needs 7 KB of the memory that the effects share. Beside a preset that leaves less it has
  none, and the editor says so.
- A preset that is tried can still be loud, through a block of its own for example: keep a hand on
  the wheel.
- The acoustic block is one sound in stereo. A preset with it is for a HyperRig that has it:
  an older one, and UltraRig, make a room reverb of it.
- Octaver, Swell, Reverse Delay, Vintage Delay, Ensemble, Pitch Glide, Ambience and Dual Delay are one sound in stereo too. An older HyperRig leaves
  them out of a preset and keeps the rest.
- The harmonizer is one sound in stereo. A preset with it is for a
  HyperRig that has it: an older one, and UltraRig, make a pitch shifter of it. In a preset of an
  old UltraRig its first pitch shifter is a harmonizer.
- The first start of HyperRig makes room for its presets where the original has its amp
  models. They come back with the original firmware.
