# Changes

What is new in each release of HyperRig. To update a pedal that has an older
HyperRig, start the new program and connect the pedal: it offers **Update now**, and the presets
stay ([installation guide](../INSTALLATION.md#update)).

## 1.5.0

[View the illustrated cheat sheet](guide/cheat-sheet.md) for the controls and a comparison of both rigs.

- **One editor for TANK-MINI and Raspberry Pi.** The same release supplies the pedal firmware
  and a service for a [Raspberry Pi 4 with Pisound](guide/raspberry-pi.md). Both use the same
  audio application. The Windows program includes both installers. The editor connects to the
  Pi over the local network.
- **Input controls.** Both devices offer pre-filter input trim, peak meters, high-pass
  and low-pass filters, guitar profiles and a profile gate. Calibrate measures five seconds
  and waits for you to apply the suggestion. Use Save global settings on TANK-MINI.
  The Pi saves trim automatically for each instrument.
- **Editor toolbar.** Tuner, Guitar, Footswitches and Stage sit above the presets.
  Serial connections stay straight when stereo processing pauses.
- **Capture calibration.** Expand Calibration in the amp block to adjust the level reaching
  a specific capture. Gain, tone and volume remain visible. Stored capture trims are preserved.
- **Pi routing.** Choose one stereo rig or separate Guitar and Voice chains. Edit both
  rows in Windows and send a stereo mix or two mono outputs. Save edits before updating.
- **Linked sounds.** [Connect a preset or scene to the other instrument](guide/raspberry-pi.md#links-in-either-direction)
  with up to eight block changes. The Pi runs these links even with the editor closed.
- **MIDI feedback.** When a controller catches up after missing changes, the pedal
  refreshes all switch LEDs along with the preset and scene.

## 1.4.0

- **Voiced Boost.** A new block among the drives: a boost of 0 to 24 dB with a voice of its own, one of three. Treble lifts
  the highs and leaves the lows as they are; Tape rounds early and evenly and softens the top; Preamp is the whole guitar on
  a slightly uneven curve. A Tone for each voice and a Level of its own. It takes about 14 % of the pedal's time for blocks
  beside a capture at the faster speed and 72 bytes of memory ([guide](guide/effects.md#voiced-boost)). Checked in the
  simulator against its arithmetic, sample for sample, and played on one pedal with a development build, where it worked.
- **A level for Chorus, Flanger, Phaser and Tremolo.** Each has a **Level** knob, -12 to +12 dB, so that a modulation
  need not be softer or louder than the sound without it. At 0 dB the block is as it was, sample for sample, and a
  preset from before reads 0; presets and scenes keep the level. Another level takes some 3 % of the pedal's time for
  blocks while the block is on, twice that for a Chorus not set to mono and a Tremolo set to stereo
  ([guide](guide/effects.md#the-level-of-chorus-flanger-phaser-and-tremolo)). Checked in the simulator: every level
  sample for sample, both channels of a block that makes two, a level that moves, blocks switched off and on, stored
  presets and scenes, and that an older build can have left nothing but 0 where the level is kept. Tried on one pedal
  with a development build: the knob worked on the four.
- **Shorter gaps when a sound changes.** A scene that brings its own capture, and a capture chosen from the library, no longer
  mute the output: only the capture is held for a moment and the rest of the chain plays on, where 1.3.0 was silent for about
  0.13 s. At the faster processor speed a preset that brings another capture or another cab IR mutes the output for about half
  as long as before: another capture about 0.1 s (0.16 before), another cab IR 0.06 to 0.09 s (0.13), both 0.2 to 0.28 s
  (0.43 to 0.48). At the standard speed those preset changes are as they were ([guide](guide/limits.md#changing-sounds-how-long-the-pedal-is-silent)).
  Measured on one pedal by its own trace of each block, ten changes of each kind, and then played on it, where the changes
  worked; not recorded at the output. Two things that were tried and measured did not go in: reads twice as large, which made the output run dry now and
  then, and saves written in small pieces, which made a save slower.
- **As much memory for presets as in 1.3.0.** The two additions took 0.9 KB of the pedal's RAM, and a preset that fills the
  memory for effects then refused a cab block that went back to the pedal's own IR. The descriptions of HyperRig's own
  effects are in the flash now, with only what the sound needs of them in the RAM, and the heap is as large as it was.
  Tried on a pedal: with the preset that showed it, the same free memory as 1.3.0 and the cab block changed four times
  without a refusal.

## 1.3.0

- **One HyperRig.** 1.1.1 and 1.2.0 came as two firmwares, with and without Bluetooth audio, because the music's parts
  took much of the pedal's memory. They no longer do: with no music playing, the firmware with Bluetooth audio now has
  about 5 KB less free memory and takes about 1% more of the processor's time than the one without, on the pedal it was
  measured on. So there is one firmware again, the program no longer asks which, and a pedal with either firmware of 1.2.0
  updates to it with its presets, captures and IRs kept.
- **Music from a phone beside a capture.** With HyperRig with Bluetooth audio the music broke up when a capture was running:
  the first of the pedal's two processor cores, which makes the sound, was full, and the music's decoding ran on it too. The
  decoding now runs on the second core, in the time between that core's own work for the capture; mixing the music into the
  sound takes two and a half times less; and the capture itself takes about 5% less of each core than on 1.2.0. On one pedal
  at 396 MHz, with one Android phone, a capture with a compressor, a delay and Ambience played with the music without a break,
  where 1.2.0 broke up. At the standard speed a capture with music leaves no time for effects, which is what the point on
  the processor's speed is for ([guide](guide/bluetooth-audio.md)).
- **A reserve for music that is streamed.** A phone playing from a streaming app sends the music in groups of packets with
  pauses of 30 to 67 ms between them, and the 30 ms of music the pedal held ran out several times a minute beside a
  capture. The pedal now keeps about 90 ms: 30 as sound and the rest as packets before the decoder, which costs 3 KB of
  the memory for effects. On the pedal it was tried on, that source then played without a hole on the heaviest preset
  too, and through a change of preset. The music is heard about 60 ms later than before; the guitar is not delayed.
- **Memory back from USB audio.** The 10 KB that USB audio needs are now taken only while it is turned on, so a pedal that
  does not use it has them for the sound: on the pedal it was measured on, a capture with a cab IR, a delay and Ambience
  left 29 KB free instead of 19 KB. For that, turning USB audio on now restarts the pedal (a few seconds), and it stays on
  through restarts until it is turned off ([guide](guide/usb-audio.md)).
- **A pedal without Bluetooth.** A pedal that is only used on the cable can start without Bluetooth, and its memory goes
  to the sound: 34 KB on the pedal it was measured on, 16 KB more room for effects and 18 KB more free. It is turned off in
  **Settings**, **Connections**, over the cable, and the pedal restarts; A and B held three seconds on the pedal and let
  go, or the same setting, bring Bluetooth back with another restart ([guide](guide/bluetooth-editor.md#a-pedal-without-bluetooth)).
- **Processor speed.** The pedal's processor starts at 360 MHz, and most can run faster. In **Settings**, under
  **Maintenance**, the editor can now ask the pedal to test three faster speeds with its own sound, which takes about a
  minute over the USB cable, and to go on at the fastest that passes: more time for effects beside a capture, and for music
  with Bluetooth audio. **Standard speed** goes back. Tried on one pedal, which passed 396 MHz; not on a warm pedal on a stage
  ([guide](guide/processor-speed.md)).
- **A preset that is not whole says so.** When the pedal has no room for a block of a preset it leaves it out; the editor
  said how many, and only after a load of its own. It now names the blocks, also after a footswitch or MIDI loaded the
  preset, and says when music over Bluetooth is what takes the time; the message of a CPU overload says the same while
  music plays. Checked on the page and by a test of both messages. On a pedal an overload was seen under music before its
  message said so; a block left out at a load was not seen there.
- **Footswitches, corrected after a trial on a pedal.** A switch with a ramp or a block on while held takes a press of up
  to a third of a second as its tap (it was a fifth, and a foot's tap was often taken for the hold, so the tap did
  nothing). **Don't save** in Footswitches and Settings puts back what two switches together do, the ramps and MIDI's
  own messages too; they stayed changed, and the editor said it could not put everything back. In Custom the part for
  two switches together says when the short presses are still those of Scenes or Stomp, where it was simply missing.
  The list of presets shows the pedal's bank when a switch, a pair or MIDI changes it, in every layout. The first two
  were found on a pedal; all four are checked in the simulator and on the page, and the tap, **Don't save** and the list
  were tried on that pedal again and held.
- **A step never loads again what plays.** The next and the previous preset, and the next and the previous scene (a
  footswitch, two switches together, the stage view, MIDI), go to another one that is there. With one preset, or one
  scene, a step came round to the one that played and loaded it again: the sound paused, and what was changed and not
  saved was gone. Now such a step does nothing. A preset or a scene chosen by its own switch or MIDI message is loaded as
  before ([guide](guide/footswitches.md)).
- **Bank steps for two switches together.** In Custom, A+B and B+C can be the next bank and the previous bank: the same
  place in that bank, as MIDI's bank steps are. A place with no preset in it is left alone. Both were checked in
  the simulator and tried on one pedal.
- **A preset when the switch is pressed.** In the Presets layout a preset can come when its switch is pressed instead of
  when it is let go: 45 ms after the press, the time two switches have to be pressed together for the bank. It is a
  choice in **Footswitches**, off at first. While it is on, holding the switch of another preset no longer saves what
  plays into it; the switch of the preset that plays, and of an empty place, still save
  ([guide](guide/footswitches.md)). Checked in the simulator, with the switches' times, and tried once on one pedal.
- **A low-pass at the input.** Beside the high-pass in **Settings**, **Sound**: off at first, or 3 to 12 kHz, 12 dB an
  octave, before the guitar's profile and the amp, for hiss and the harshness of a pick. While it is on it takes about
  3% of the pedal's time for blocks ([guide](guide/levels.md#settings-for-every-preset)). Checked in the simulator, where its
  level follows its filter within 0.1 dB and it comes and goes without a step; heard once on one pedal, at 3 and at
  12 kHz.

## 1.2.0

- **More memory for HyperRig with Bluetooth audio.** Its Bluetooth parts now run from the pedal's flash, as JieLi's SDK
  lays them out, instead of from its memory: about 73 KB free beside a capture instead of about 14 KB on 1.1.1. Cab IRs,
  Ambience and modulations get their memory there now; a delay beside a cab IR still does not fit there, where with
  **HyperRig** it does ([guide](guide/bluetooth-audio.md)).
- **A wider partition for HyperRig.** The first update to 1.2.0 widens, once, the part of the flash HyperRig may use, up to
  where the pedal keeps its loader: 128 KB more on the pedal it was tried on, for the Bluetooth parts and for later
  releases. For that the pedal gets a new loader through the original firmware, which comes back for a moment, as with
  0.6.0; presets, captures and IRs stay. It needs the copy of the original firmware saved on the computer HyperRig was
  installed with ([installation guide](../INSTALLATION.md#update)). Restoring the original firmware puts its partitions
  back.
- **Android app 1.2.0** (`versionCode` 1020001): the editor over Bluetooth, for a pedal with either firmware of 1.2.0.

## 1.1.1

- **Two firmwares to choose from.** On 1.1.0 the Bluetooth audio left the pedal with very little free memory: loading a
  capture or a cab IR, a delay or a reverb beside a capture, even saving a preset could be refused with *out of memory*.
  The program now asks which HyperRig to put on the pedal, and an update keeps the one it has:
  - **HyperRig**: all of the pedal's memory for captures, cab IRs and effects, as before 1.1.0. Everything but the music from a
    phone; the editor over Bluetooth and Bluetooth MIDI stay.
  - **HyperRig with Bluetooth audio**: the phone's music as in 1.1.0, with little memory: about 14 KB free beside a capture
    instead of about 4 KB on 1.1.0, since its Bluetooth parts no longer keep logs that nothing read, nor a send buffer larger
    than a receiver needs. Heavy presets still do not fit, and loading or saving can be refused. Change to the other one any
    time in the program; your presets stay ([guide](guide/bluetooth-audio.md)).
- **The firmware with Bluetooth audio is built from the repository.** Its Bluetooth parts come from the pinned libraries of
  JieLi's AC79 SDK and HyperRig's own sources; the release builds it twice and compares, as every other part
  ([building a release](RELEASE_BUILD.md#the-firmware-with-bluetooth-audio)).
- **Android app 1.1.1** (`versionCode` 1010101): the editor over Bluetooth, for a pedal with either firmware of 1.1.1.

## 1.1.0

From this release on there is one HyperRig version: the firmware and the loader, the Windows program with the editor, and the
Android app are released together.

- **Bluetooth audio.** The pedal plays the music of a phone over Bluetooth, mixed with the guitar at its output: a backing
  track without a cable. Hold A and B for three seconds and, within the minute, choose **HyperRig** with the headphones symbol
  in the phone's Bluetooth settings. The phone's volume sets how loud the music is ([guide](guide/bluetooth-audio.md)).
- **Settings in six categories.** Sound, Controls, Connections, Presets, App & help and Maintenance, instead of one long
  list. **Save to pedal** and the line that says what is unsaved stay in view in each ([guide](guide/editor.md#settings)).
- **A second flash memory.** Some TANK-MINIs have another flash chip (ID `0x856014`), on which the installer stopped with
  *This pedal is different*. The loader and the installer now know it. A chip they do not know is named with its ID, and
  nothing is written to it ([issue 8](https://github.com/danmigdev/hyperrig/issues/8)). This is not confirmed on such a pedal yet.
- **Android app 1.1.0** (`versionCode` 1010001): the editor over Bluetooth with this release's pages, for a pedal that has
  HyperRig 1.1.0. As before it installs no firmware and plays no music ([Android guide](../app/android/README.md)).
- **How this firmware is built.** Its Bluetooth parts and the way they are linked are not in the repository yet. The firmware of
  this release was built outside it and is a sealed input of the release, pinned by its SHA-256; the loader, the editor and the
  program are built from the commit ([building a release](RELEASE_BUILD.md#the-sealed-firmware-of-110)).

Bluetooth audio was tried on one TANK-MINI with one Android phone: pairing, and music at the output. What was not tried is
in the manual's [limits](guide/platforms.md).

## Android 1.0.0 (app-only)

This entry covers the Android app (`versionCode` 1000001), compatible with unchanged pedal firmware 0.9.0.
It does not introduce firmware 1.0.0 or a Windows update.

- **Editing over BLE on Android.** Native Bluetooth permissions and connection handling, with bounded reconnect attempts
  and connection reconciliation when the app resumes. No USB transport, firmware installation or Bluetooth music playback;
  **Level volumes** remains available only in the desktop editor over USB.
- **Browse TONE3000 and Browse Patchstorage.** Both mobile integrations are implemented and required for this release.
  TONE3000 uses browser sign-in with OAuth and PKCE; account tokens stay in memory. Native `ServiceHttp` bounds service
  responses before handing them to the editor.
- **Save through Android's document picker.** Native Storage Access Framework exports, up to 4 MiB of UTF-8 data,
  report success only after the provider accepts and closes the write. A cancelled or failed backup does not authorize restore.
- **Signed app and build records.** A stable release signing identity, independent app versioning, derived-asset provenance
  and the complete native dependency inventory and third-party notices. Signing keys and account tokens are not shipped.

Validation: 281 Python tests and 339 subtests passed, with two fixture-dependent skips; 128 Node mobile cases and
12 native JVM tests passed. Android lint completed without errors. A fresh Android 16 emulator passed native startup,
live Patchstorage browsing/download, document export/cancellation and the TONE3000 browser cancellation callback.
A completed TONE3000 account sign-in and physical phone-to-pedal BLE/audio were not covered by these checks.
See the [Android guide](../app/android/README.md) for the exact validation scope.

## 0.9.0

- **Guitar profiles.** Up to four, in a window of their own: **GUITAR** in the main row, with the name of the one in use. For
  each guitar an offset of the input, measured, a low cut and an input gate, for every preset; a profile in use brings each
  guitar to the one your presets were made with. **Next guitar** steps through them from a pair of switches, a tile of the
  stage view or MIDI ([guide](guide/guitar-profiles.md)).
- **USB audio.** The pedal as a sound card over the USB cable, two channels at 48 kHz: its sound as an input of a computer or
  a phone, to record it, and what the computer plays out of the pedal, beside its own sound, to play along. Settings, **USB
  audio** ([guide](guide/usb-audio.md)).
- **Fixed:** preset names in the stage view could become too small when the computer's reduced-motion preference was enabled.
- **Fixed:** disconnecting during a background meter read no longer produces an unhandled connection error; replies from an
  earlier connection are ignored.

## 0.8.0

- **Ambience**, a new block (Reverb): a small room that takes about half of what the lightest of the other reverbs takes, so
  it fits beside a drive, a delay and a modulation ([guide](guide/effects.md#ambience)).
- **Dual Delay**, a new block (Delay): two repeats, the first at a part of the time of the second, as a dotted eighth and a
  quarter; while you play they go down, and they come up when you rest; with Sync the time follows the tap tempo
  ([guide](guide/effects.md#dual-delay)).
- **MIDI over Bluetooth:** the pedal is a Bluetooth MIDI device too. A wireless controller, or a MIDI app on a phone, a
  tablet or a computer, pairs with it in the minute after A and B were held, and plays it with the same messages as
  the cable, both ways. A controller that asks to pair each time it connects is let in again by itself, to play the
  pedal only ([guide](guide/bluetooth-midi.md)).
- **The stage view's rows are yours:** each row shows the switches, the bank, a setlist of up to eight presets, every
  scene of the preset, up to eight tiles of your own (a scene, a preset, tap tempo, a block, the tuner, the amp…), or
  nothing. **Rows** sets them up, and Save to pedal keeps them on the pedal ([guide](guide/stage-view.md)).
- **The editor by itself:** each release has `HyperRig-<version>-editor.zip`, the editor's checked bundle, byte for byte
  the one in the program, which the builder of the Android editor takes
  ([issue #2](https://github.com/danmigdev/hyperrig/issues/2)).

## 0.7.0

- **Stage view for two metres:** large tiles in two rows that follow the layout of the switches, the bank's presets
  below, the near view for setting up, and **Quick EQ**: the global EQ and the high-pass as large sliders
  ([guide](guide/stage-view.md)).
- **On while held:** the hold of a footswitch can turn a block on for as long as it is held
  ([guide](guide/footswitches.md)).
- **A ramp can switch its block on** when it starts, and off when it is back.
- **Two switches together in Custom:** A+B and B+C can each have a tap and a hold of their own,
  so block switches and preset or bank steps live side by side ([guide](guide/footswitches.md)).
- **MIDI both ways.** What a message changed is sent out as well, so a controller's lights follow
  the pedal, and the whole state goes out when the pedal connects ([guide](guide/midi.md)).
- **Your own MIDI messages:** up to 24 messages of your controller, each to an action of the pedal,
  learnt by pressing them; what they act on is sent back ([guide](guide/midi.md)).
- **Typed values:** a click on the value under a knob lets you type it; Shift with the arrows or
  the wheel moves a knob by its finest step.
- **Undo and redo** of what you change in a preset, a step at a time (Ctrl+Z, Ctrl+Y).
- **Beside the scenes**, the editor marks only a pedal that is bypassed or in live mode; what A, B
  and C do (Stomp, Scenes, Custom) is in Footswitches.
- **Custom is always in Footswitches**: it starts from what the switches do, and after Stomp or
  Scenes it brings your own actions back.
- **Copies of your presets** on the computer, the last five versions of each, made while the pedal
  is connected by the cable without a sound; Settings, **Earlier versions…** puts one back.
- **Ten banks.** Presets 11A and 11B keep HyperRig's own settings now (the new ones of this
  version and later). What was in 11A and 11B is moved, the first time the settings are saved
  (Save to pedal), into the first free slots, with its name and scenes. With no free slot,
  nothing is written over: free one, then Save to pedal again. MIDI's program changes are 1 to
  30. A backup with presets in 11A or 11B says so when it is restored: load those from the file
  into another slot.
- **Fixed:** saving the colour of a preset's light was refused; the names of the scenes were lost
  when the pedal gave an empty answer; the state shown was not refreshed while the levels came in.
  With the builder of the Android editor, for the apps to come. Thanks to Yuri Rangel
  ([pull request #1](https://github.com/danmigdev/hyperrig/pull/1)).

## 0.6.0

- **Ramp while held.** The hold of a footswitch can move a knob of a block while it is held, and
  back when it is let go, each in its own time: a tremolo that speeds up while you stand on the
  switch, a delay that swells, a drive that grows. In Footswitches, the hold of A, B or C
  ([guide](guide/footswitches.md)).
- **Pitch Glide**, a new block: one voice whose pitch slides to an interval, up to two octaves up
  or down, and back, as its Bend moves; moved by a footswitch, by MIDI, or by hand
  ([guide](guide/effects.md#pitch-glide)).
- **Ramp on/off** for the tap of a footswitch: one press goes there, the next comes back. A ramp
  while held starts at once when the switch's tap and double press do nothing.
- **Patchstorage's list** can be sorted by the newest, the most downloaded or the most liked.
- **More room for HyperRig on a pedal with 011.** The first update to 0.6.0 goes once through the
  original firmware, by itself; the presets, captures and IRs stay
  ([installer](INSTALLER.md#the-room-of-011-once-through-the-original)).

## 0.5.0

- **Editing over Bluetooth.** The program connects to the pedal without the cable: **Connect via
  Bluetooth**, also in the menu of the connection. A computer that was connected once with the cable
  edits at once; another one is let in by holding A and B on the pedal for three seconds and pressing
  **Unlock editing** within a minute. Level volumes and updates still need the cable
  ([guide](guide/bluetooth-editor.md)).
- The pedal ends a Bluetooth link on which nothing came for 90 seconds, and when the editor
  disconnects, so that a computer that keeps the link does not hold the pedal.
- The lights stop pulsing blue as soon as the device that came is let in.
- While it connects over Bluetooth the program says so, with each new try; a lost link is reconnected
  by itself; and the program starts the way it was connected last.
- **Let another device in** and **Forget phones and computers…** in the menu of the connection reach
  the pedal.

## 0.4.0

- **A capture for each scene.** In the amp's panel, **Capture for** says **All scenes** or **This
  scene**; preset files and backups keep it. An older HyperRig shows the place as empty.
- **Another capture, a shorter gap.** A scene or a preset that brings another capture no longer
  pauses the whole sound: the amp fades out and in again, and the cab, delays and reverbs ring on.
  A preset whose cab has an IR of its own loads with a shorter pause.
- **Two new effects:** **Ensemble** (Modulation), three slightly detuned voices as in the string
  machines of the seventies, and **Vintage Delay** (Delay), repeats that grow darker and softer.
- **Presets to start with.** After HyperRig's first install, on a pedal that has none, the editor
  puts **Clean**, **Crunch** and **Lead** in 1A to 1C, with HyperRig's own cab. They are in the
  program's folder `presets` too.
- **Browse Patchstorage** has Patchstorage's logo.
- **Bluetooth.** A phone that connects no longer makes the pedal restart, and the radio is tuned with
  the pedal's own values: before, a computer's Bluetooth could not reach the pedal at all. The
  pedal's Bluetooth address is now a valid one, so it shows once under a new name. Editing over
  Bluetooth comes in a later version; until then the editor does not offer it.

## 0.3.0

- **Cab: Low cut and High cut.** Low cut takes the boom away, High cut the fizz. They can be turned
  while you play, without a pause in the sound; each takes some 3 % of the CPU while it is on. An
  older HyperRig plays such a preset without them.
- **A cab for each scene.** A scene can have a cab of its own; preset files and backups keep it.
  When there is no memory for two cabs at once, the new one takes the place of the old one.
- **Backup and restore of the whole pedal**, in Settings: the presets, the captures and cabs with
  their slots, and the settings, in one file. A restore puts back what you tick.
- **CPU overload.** When the pedal runs out of time it eases a block or switches it off by itself;
  the editor says which, and **Turn it on** switches it on again.
- **Browse Patchstorage:** presets that other players share, heard on the pedal without saving
  them, or saved as a file.
- **The tuner** opens beside heavy presets when the memory it needs is there only in pieces; when
  there is really none, the editor says so.
- **The harmonizer** moves a power chord at the interval of its root, and follows the reference of
  the tuner.
- **The battery** is shown in the editor.
- **Level volumes** says which presets it could not measure.
- **The editor** connects again by itself when the pedal is switched off and on, and its top bar
  fits narrow windows.

## 0.2.1

The first release.
