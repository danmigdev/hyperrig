# Music from a phone

The pedal is a Bluetooth speaker for a phone: the music the phone plays comes out of the pedal, beside its own sound, to play along with a song or a backing track without a cable. Nothing has to be turned on in the editor.

Since 1.3.0 every HyperRig has it: there is one firmware, where 1.1.1 and 1.2.0 had one with Bluetooth audio and one without.

## Pair the phone and play

1. Hold A and B on the pedal for three seconds. Its lights pulse blue for one minute.
2. Within that minute, in the phone's Bluetooth settings, choose **HyperRig** and four characters with the headphones symbol, and accept the request to pair. The phone lists the pedal twice when it also sees it as a device to edit: the entry with the headphones is the one for music.
3. Play something on the phone. Its volume sets how loud the music is.

A phone can only pair inside that minute.

::: note A pedal that started without Bluetooth
Since 1.3.0 a pedal can [start without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth), to have its memory for the sound; nothing reaches it over Bluetooth then. Hold A and B for three seconds and let go: the pedal restarts with Bluetooth when the switches are up, and its lights then pulse blue for one minute, in which a device may pair or be let in. Take your feet off the switches for that restart: a pedal that starts with a switch held goes to its update mode instead of playing, and switching it off and on again without touching them brings it back.
:::

## After the pedal was off

A phone that has paired does not come back by itself, and choosing the pedal on the phone is not enough: the pedal takes a connection for music only within its minute.

1. Hold A and B on the pedal for three seconds. Its lights pulse blue for one minute.
2. Within that minute, choose the pedal's entry with the headphones in the phone's Bluetooth settings.
3. Play something on the phone.

## A reserve, and the music a little later

A phone that streams sends the music in groups of packets with short pauses between them. The pedal therefore keeps a reserve of about 90 ms of music before it plays it, so the music is heard that much later than on the phone, which does not matter for playing along; the guitar's own sound is not delayed.

## If the music breaks up

Bring the phone close to the pedal, turn its Wi-Fi off and play a song stored on it: in a trial on an earlier version, music that broke up played correctly that way.

## Music beside a capture needs the processor's time

Beside a capture the music also needs the processor's time. The pedal decodes it on its second processor core, and since 1.3.0 a capture with a compressor, a delay and Ambience played with music without a break on the pedal it was tried on, which ran at 396 MHz.

At the standard speed, 360 MHz, a capture with music leaves the effects no time, and the pedal leaves them out: [test the pedal's processor speed](processor-speed.md) first.

With the reserve the music played without a hole on the pedal it was tried on, also with its heaviest preset and through a change of preset.

A very heavy preset that is loaded while music plays can lose a block, since the music takes some of the time for effects: on the pedal it was measured on, the time for effects beside a capture fell from about 22,000 to about 8,000 to 12,000 of the pedal's ticks. The editor then says which block was left out, whoever loaded the preset, and that music is playing; with the music stopped, loading the preset again brings it back whole.

A preset that loaded whole can still be too much while the music plays: the pedal then lowers the oversampling of a block or switches a block off, as in any CPU overload, and that message says that music is playing too. Such a block stays as the pedal left it until the preset is loaded again: do not save the preset meanwhile.

## What it costs when no music plays

Having Bluetooth audio costs little while no music plays: on the pedal it was measured on, about 5 KB less free memory and about 1% more of the processor's time than the firmware without it; a pedal that never uses Bluetooth can [start without it](bluetooth-editor.md#a-pedal-without-bluetooth) and have all of its memory. A very heavy preset may still not fit whole, and then the block that does not fit is left out; loading a capture or a cab IR, or saving a preset, can be refused when the memory is used up ([CPU and memory limits](limits.md)).

## What was tried, and what was not

::: tried
Bluetooth audio was tried with one Android phone on one pedal.

- **On 1.3.0**, on that pedal at 396 MHz with that phone, the pedal's own counters and the ear agreed: with a capture, a compressor, a delay and Ambience every frame of the music was decoded and none was missing at the output for a minute; with the heaviest preset tried, about one short gap in twenty seconds, and that preset lost one block when it was loaded with music playing. A change of preset cost two or three short gaps.
- **A streaming app:** later, with the same phone playing from a streaming app over mobile data, the same preset had holes: 11 and then 5 in two counted minutes, about twenty heard in the first. The packets came in groups, with pauses of 30 to 56 ms about fourteen times a second, and the pedal held 30 ms of music. With the reserve of about 90 ms that the pedal keeps since then, the same source played for a counted minute on that preset and for another on the heaviest one, a change of preset between them, with no hole counted and none heard; once each, in a measuring build of the same sources.
- **Heavy presets under music** (6 December 2026, a later build of 1.3.0, the phone streaming again): a preset of a capture and five blocks loaded whole while the music played, and the pedal then turned the oversampling of its TS9 off; the music played well, by ear. The heaviest preset, with one block more, had its cab IR and then its noise gate switched off. No block was left out at a load that time, so the notice of a block left out was not seen on a pedal with what it says of the music. The overload messages did not yet say that music was playing; they do since, which was checked on the page and not on a pedal.
- **After the pedal was off** (the same day): the phone did not come back by itself; earlier that day it had connected when the minute was opened and its entry chosen.
- **At 360 MHz**, with a computer as the source, a capture with music left the effects no time and the pedal left them out.
- **A computer as the source:** the music had one or two gaps in every ten seconds that the phone's did not have: its link's. On an earlier version a Windows computer paired too, but over that computer's link only a third to a half of the stream arrived: from a computer the music would break up.
- **On earlier versions** (1.1.0, 1.1.1 and 1.2.0): pairing, and the phone's music at the output. On 1.2.0 the music played correctly with the phone close to the pedal; how much of the stream arrived was not measured there. On 1.1.1 the music broke up at first, and as much with the Bluetooth parts of 1.1.0: about half of it reached the pedal. With the phone close to the pedal, its Wi-Fi off and a song stored on it, all of it arrived and it played correctly.

**Not tried:** another phone or an iPhone, a long session, the editor over Bluetooth at the same time, and whether **Forget phones and computers…** also forgets a phone that paired for music. How much later than the phone the music is heard was not measured.
:::

## With a cable instead

Over the USB cable, a computer plays through the pedal too, and records it: see [USB recording and playback](usb-audio.md).
