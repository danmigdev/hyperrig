# HyperRig on a Raspberry Pi

HyperRig also runs on a Raspberry Pi 4 with a Blokas Pisound: the pedal's own firmware, with its presets, its effects, its captures and its cab IRs, played through the Pisound and edited with the same Windows program and Android app, over your network instead of a cable.

::: note New in 1.5.0
Development builds were tried on a Raspberry Pi 4 with a Pisound, with the Windows editor and Android app connected separately and a guitar played through one line. Audio starts automatically. Turn down your amplifier or headphones and the Pisound volume knob before first use.

Use the Windows program and Pi package from the same release. Save any live preset edits before updating. Restarting the service reloads the last saved sound.
:::

## What you need

- A Raspberry Pi 4 (it was tried with 4 GB), its power supply, and a microSD card of 8 GB or more.
- A Blokas Pisound on the Pi.
- Raspberry Pi OS Lite (64-bit) on the card, written with Raspberry Pi Imager. In its settings: the host name `hyperrig`, a user and a password, SSH with a password, and your Wi-Fi if the Pi has no network cable.
- The Pi and the computer on the same network.

## Install HyperRig on the Pi

1. Start the Windows program. In the box that asks to connect, choose **Install HyperRig on a Raspberry Pi…**.
2. Type the Pi's name, `hyperrig.local`, or its address. Below, type the Pi's user and that user's password, and choose **Install HyperRig on it**. It takes about ten seconds.
3. The program connects to the Pi. From then on it finds the Pi and connects by itself, as with a pedal on its cable: nothing to type, no code. With a pedal on USB, the pedal comes first; the device menu in the header lists the devices found and switches between them.

The password is used for the install and is not kept. To update HyperRig on the Pi, install again from a newer program: your presets, captures and cab IRs stay on the Pi.

::: note Your network
As installed, the Pi takes any editor of your network, one at a time, as a pedal takes the computer it is plugged into. What an editor and the Pi say to each other is not hidden: use it on a network of your own.
:::

## The sound

HyperRig plays through the Pisound as soon as the Pi has started, as a pedal does when it is switched on: there is nothing to turn on and no switch to turn it off. If the input distorts, turn the Pisound's gain knob down.

The Pi's own settings are in the editor: **Settings**, **Connections**, **Raspberry Pi**. At the top they say whether the Pisound is playing. When it cannot be used, they say why, and HyperRig tries it again by itself every two seconds.

| Setting | What it does |
|---|---|
| **Active inputs** | Choose **Guitar only**, **Voice only**, **Guitar + voice** or **Stereo · one rig**. |
| **Guitar input** or **Voice input** | Pick the physical jack. With both instruments active the other one takes the remaining jack. |
| **Outputs** | Choose **Stereo mix** for both instruments together or **Separate mono outputs** for guitar on the left and voice on the right. |
| **MIDI device** | Use the Pisound MIDI ports or a USB MIDI controller connected to the Pi. |

The Pi remembers the inputs, output routing, levels and mute settings across preset changes and restarts. On older software the editor offers the previous routing controls. Update both the Windows program and HyperRig on the Pi to use the new options.

## Set the input level

Select **Input** at the start of the Guitar or Voice chain. **Input trim** changes the level before the filters, gate and effects, even with no amp in the chain. Start at 0 dB. The Pi remembers each instrument's trim across preset changes and restarts. If you swap the jacks, the settings follow the instruments. In **Stereo · one rig**, the same trim applies to both sides.

1. Watch **Raw** as you play or sing at your loudest. If it shows **CLIP**, turn down the audio interface's gain first. Digital trim cannot repair clipping at the converter.
2. Select **Calibrate** and play or sing for five seconds. The editor suggests a trim between −30 and +12 dB to bring the loudest peak close to −12 dBFS. Select **Apply** to accept it, or turn the knob yourself.
3. Check **Trimmed** for the result. In stereo the meters show the louder peak from either side. Double-click the knob to return to 0 dB.

The high-pass and low-pass filters are the same controls as in Sound settings. The gate uses the active guitar profile. Choose a profile to enable its gate. Use **Save global settings** to keep changes to filters and the gate. Trim saves automatically.

Click the meters at the top to change the current preset's input and output gains. **Capture trim** in an AMP block adjusts the level reaching just that capture after the preceding effects. Neither setting changes the input trim. If the editor asks for an update in the Input panel, install the matching Pi service from the new desktop build.

## Two instruments with separate presets

Choose **Guitar + voice** above the chain or in the Raspberry Pi settings. In Windows, set **View** to **Both chains**. Guitar occupies the upper row and Voice the lower one. Each row has its own bank, three slots, scene selector, level and mute. Click any block to edit it in the panel below.

- Choose **Guitar** or **Voice** in **View** to concentrate on one instrument. Both keep playing and following links.
- Choose **Guitar only** or **Voice only** in **Active inputs** to silence the other instrument and suspend links. Voice always opens the vocal library, including when it uses the left jack.
- With **Separate mono outputs**, each instrument sends the left side of its processed sound to its assigned mixer channel. Use **Stereo mix** to hear both sides of stereo effects.
- Give the two instruments different MIDI channels for independent control. The Pisound shares input gain between its two jacks. A microphone may need its own preamplifier.

A second editor holding one of the connections can prevent simultaneous editing. Release that connection to use both rows in Windows. On a phone the other chain is a summary. Tap it to change which library you edit.

### Saving and switching

Guitar 1A and Voice 1A are different sounds. Each library has ten banks of three slots. Browsing a bank leaves the sound playing. Selecting a slot recalls that instrument alone unless you assigned a link. Each slot contains its own chain and up to eight scenes, subject to available space. Scenes share the block order.

Use **Save rig** on Guitar or **Save preset** on Voice to write changes for that row. The other row keeps its edits. Save changes before loading a different sound on the same row. The Pi stores links separately, indexed by source slot and optional scene.

### Links in either direction

1. Save both sounds. With both instruments active, click **Links** on the source row. Choose the whole rig or preset, or one of its saved scenes.
2. Select the destination sound and optionally a scene. Select **Only act if this sound is already playing** to skip the link when the other instrument is on a different sound.
3. Use **Add action** to enable or bypass a block or set a parameter. A link can contain up to eight actions.
4. Click **Save link**, then select the source sound or scene to try it. **Remove link** restores independent selection.

A direct recall runs only the link for that selection. The Pi selects the destination sound if needed, selects its requested scene and applies the actions. A linked recall never runs a second link. The Pi can run the links with the editor closed. Existing guitar-to-voice recalls work as simple links.

**Clear** restores the affected block values. **Keep in scene** adopts them as local edits. Save that row to make them permanent. Neither command switches back to the previous preset. A linked recall that would discard edits reported by the editor is skipped.

Check links after replacing a saved slot or rearranging blocks. The Pi checks the destination slot, scene, block position, effect type and parameter range. It cannot distinguish two instances of the same effect after a swap or recognize a replacement with an identical layout.

## Two inputs in one preset

Choose **Stereo · one rig** to share one guitar rig and its scenes across the two inputs. The left input feeds **A** and the right input feeds **B** in a split at the start of the chain. Add blocks on either branch. Blocks after the join process the mixed signal. Save once for both branches and the shared blocks.

An empty branch passes its input through. With both empty, the inputs mix equally before the chain. A split farther down the chain works as usual. Choosing **Guitar only** feeds one jack through the saved chain, including both branches. **Mono/Stereo** below the chain sets the output separately.

## MIDI

With a **MIDI device** chosen, program changes choose presets and controllers do what they do on the pedal: see [MIDI mapping and feedback](midi.md). The Pi also sends its own changes to the device's MIDI output, as the pedal does over its port: the preset, the scene, the bypass, the blocks and the tuner, so a controller's lights follow it. When the device is chosen it gets the whole state at once. A device with no MIDI output is only heard.

## As many blocks as the Pi takes

On the Pi a chain has none of the pedal's limits on blocks: no sixteen in all, no ten before or after the AMP block, no three splits on a side, as many AMP blocks, IR blocks and effects as the Pi's processor and memory take. The editor's processor meter shows what is left.

- **More AMP blocks.** Add **Capture (NAM/AM)** among the amps, anywhere in the chain, in a branch of a split too. Each one is the AMP block, with its capture from your library, its input trim and calibration, its gain and tone, and its bypass: select it and its panel is its own.
- **Captures you add to the library** go into it without changing what an AMP block plays; replacing the capture an AMP block plays changes that block, as on the pedal.
- **Moving an AMP block** takes its capture, its tone and its bypass with it.
- **Splits** have no count either, and any block goes in a branch: two AMP blocks side by side, each with its own effects before and after it. A split that holds an AMP block mixes its branches as any split does, with its levels, its crossover and its even gain.
- **MIDI and AMP blocks.** In the MIDI map, a block switch can name any AMP block of the chain; the **Amp** controller of the MIDI settings switches the first one. Where a split holds an AMP block, the **Blocks** controllers do not reach the blocks that share its pedal's worth of the chain (below): give those a map entry or a knob.
- **Preset files and backups** keep every AMP block with its capture, named by the capture's name and size, as an IR block keeps its IR. Imported on the Pi, a file's chain comes in whole, however long.
- **How it is done.** The Pi plays the chain as several pedals' worth of HyperRig one behind the other, in stereo between them and without losing anything at the joins; the editor lays the chain over them by itself. A branch that holds an AMP block is played by pedals' worth of its own, inside the split, in the same moment of sound: nothing is added to the delay. A Raspberry Pi 4 plays six AMP blocks at once. Presets and scenes are saved and loaded across the whole chain, a MIDI program change loads all of it, and MIDI's controllers, knobs and map reach every block of the chain, past the sixteenth too (the **Blocks** controllers go on one a place).
- **On a pedal.** A preset with more than a pedal holds, loaded on a pedal, plays only what fits there.

## From a phone

The [Android app](android.md) reaches the Pi over your Wi-Fi, not over Bluetooth. Tap **Connect**: the app looks for a Pi on the Wi-Fi first and connects to the one that answers, and looks for a pedal over Bluetooth when none does. The device menu in the header has **Use a pedal over Bluetooth**, which the app keeps as your choice until you choose a Pi there again.

## What is different from the pedal

| On the Pi | Why |
|---|---|
| No footswitches, lights or battery | The Pi has none: play it with MIDI. |
| No Bluetooth, no USB audio, no processor speed test | Those are the pedal's hardware; the editor does not show them for a Pi. |
| **pitchpro** and **spectral** can sound slightly different | They use a part of the pedal's chip that the Pi does not have; the Pi does that work in software, close to the chip but not identical. |
| No limit on blocks | The Pi's processor and memory are the only limits: see above. Each pedal's worth of the chain has about 3.5 MB of memory for its effects, where the pedal has about 120 KB. |

## If it does not connect

- **The editor does not find the Pi**: the Pi and the computer or phone have to be on the same network, and some networks do not pass the editor's search (a guest Wi-Fi, for example). In the app, the box that asks to connect then offers to type the Pi's name, `hyperrig.local`, or its address; your router shows the address.
- **The Raspberry Pi is in use by another editor**: one editor at a time. Disconnect the other one.
