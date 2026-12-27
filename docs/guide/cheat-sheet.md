# HyperRig 1.5.0 cheat sheet

Clean verse. Boosted chorus. A solo with delay. On Raspberry Pi, the same scene change can bring in vocal reverb.

![Linked Guitar and Voice scenes, TANK-MINI and Pi capabilities, controls and backups. The tables below cover the graphic in text.](graphics/hyperrig-1.5.0.png "HyperRig 1.5.0 feature diagram. Open the image for the full-size cheat sheet.")

**48 effect types · 30 presets per library · Up to 8 scenes per preset · 4 guitar profiles**

## Pick your rig

| Feature | [M-VAVE TANK-MINI](first-run.md) | [Raspberry Pi 4 + Pisound](raspberry-pi.md) |
|---|---|---|
| Inputs | Mono guitar, mono or stereo output | Guitar, voice, both independently or one stereo rig |
| Chains | Up to 16 blocks plus the amp. Slots for 15 NAM captures and 8 cab IRs | Multiple amps and nested splits within CPU and memory limits |
| Live control | [Footswitches](footswitches.md) for Presets, Stomp, Scenes or custom taps, holds, doubles and pairs | Independent presets, levels and mutes. Stereo mix or separate mono outputs |
| MIDI | USB or [Bluetooth](bluetooth-midi.md) | Pisound ports or a USB controller |
| Editor | Windows over USB or Bluetooth, [Android](android.md) over Bluetooth | Windows or Android over the local network |

**New in 1.5.0** · Edit [both Pi chains](raspberry-pi.md#two-instruments-with-separate-presets) in two rows on Windows. [Link presets or scenes](raspberry-pi.md#links-in-either-direction) in either direction. Each link can trigger up to eight effect changes even with the editor closed.

## Build a sound and play it live

| Goal | Try this |
|---|---|
| Set levels | [Calibrate](chains.md#set-the-input-level) for five seconds. Review the suggested trim before applying it. Fine-tune filters, [profile gate](guitar-profiles.md) and individual capture levels. |
| Shape the tone | [Split clean and driven paths](chains.md). Try [12-string acoustic, harmonizer, Pitch Glide, Voiced Boost or Dual Delay](effects.md). Watch [CPU and memory](limits.md). |
| Find a sound | Audition [NAM A2 captures and WAV cab IRs](captures-and-irs.md) from files or TONE3000. [Try Patchstorage presets](trying-sounds.md) before saving. |
| Switch mid-song | [Scenes](scenes.md) share block order. Vary knobs, bypass, capture or cab. Enable smooth transitions and [delay and reverb tails](levels.md). |
| Run a show | [Stage view](stage-view.md) puts setlists, custom tiles, tuner and Quick EQ within reach. [MIDI Learn](midi.md), expression control, tempo sync and feedback keep controllers in step. |
| Record the pedal | [Record two channels at 48 kHz](usb-audio.md) without the computer’s backing track. Play along over USB or [Bluetooth](bluetooth-audio.md). [Match preset volumes](levels.md#level-volumes) over Windows USB. |
| Keep your work | [Export presets, back up sounds and recover earlier saves](backup.md). Keep the installer’s pedal copy for [firmware recovery](recovery.md). |

**First install** · Use Windows 10 or 11 x64. Start with [TANK-MINI original firmware 011](first-run.md) or follow the [Pisound setup](raspberry-pi.md). [Noncommercial use only. No telemetry.](about.md)
