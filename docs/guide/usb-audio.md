# USB recording and playback

The pedal is a sound card over the USB cable. What it plays goes to the computer or the phone as an input, to record it; and what the computer plays comes out of the pedal, beside its own sound, to play along with a song or a backing track.

## What it is

- **Recording:** an input of two channels at 48 kHz. The recording has the pedal's sound alone, without what the computer plays.
- **Playing along:** what the computer plays comes out of the pedal, beside the guitar. The computer's volume sets how loud that is.

## Turn it on

1. Connect the pedal with the USB cable and open the editor.
2. In the settings, **Connections**, **USB audio**: **On**, and answer **Turn on and restart**.
3. The pedal restarts, which takes a few seconds and stops the sound meanwhile, and comes back as a sound card too. The editor finds it again by itself.

![The settings, category Connections: USB audio with Off and On, and under it Bluetooth, when the pedal starts, with Off and On](images/connections.png "The connections, with a simulated pedal. The simulated pedal has no USB audio: its section is drawn here as the editor shows it for a pedal that has it.")

USB audio stays on through restarts until you choose **Off**. When a computer does not take the sound card, the pedal goes on without it until it is started again.

The restart is new in 1.3.0, and it is what gives memory back: while USB audio is off, the pedal keeps the 10 KB of memory that USB audio needs for the sound instead.

## Record the pedal

1. Turn USB audio on.
2. In the recording program, choose the pedal as the input. On Windows it is **Microphone (Tank-M HyperRig)** among the inputs.
3. Record. What you hear from the computer is not in the recording.

## Play along with a song

1. Turn USB audio on.
2. Choose the pedal as the output of the computer or of the player. On Windows it is **Speakers (Tank-M HyperRig)** among the outputs.
3. Play the song, and set how loud it is with the computer's volume. It comes out of the pedal beside your guitar.

## What it costs

While it is turned on, USB audio keeps 10 KB of the pedal's memory: on the pedal it was measured on, a capture with a cab IR, a delay and Ambience left 29 KB free with USB audio off and 19 KB with it on. While a computer records, and while it plays, it also takes a little of the room for blocks ([CPU and memory limits](limits.md)).

While it is off, that memory is with the sound: after **Off**, from the pedal's next start.

## Without a cable

For a backing track without the cable, the pedal also plays [music from a phone](bluetooth-audio.md) over Bluetooth.

::: tried
USB audio, recording and playing along, was tried with one Windows computer on an earlier version. On 1.3.0, turning it on and off with the restart was tried on one pedal, which came back as a sound card of that computer; nothing was recorded or played through it in that trial.
:::
