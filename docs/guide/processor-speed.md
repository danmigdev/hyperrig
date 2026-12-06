# Processor speed test

The pedal's processor starts at its standard speed, 360 MHz. Most can run faster, and a faster processor has more time for every block of sound: more effects fit beside a capture, and the music from a phone over Bluetooth plays beside a capture and its effects, which the standard speed has no time for.

The editor can ask the pedal to test faster speeds by itself, and to go on at the fastest that passes. The test runs only when you ask for it.

## Run the test

1. Connect the pedal with the **USB cable**: the test needs it.
2. Load the preset you want it tested with. The pedal tests with the sound of the preset that is loaded.
3. Open the settings, **Maintenance**. **Processor speed** says the speed the pedal runs at.
4. Press **Test this pedal…**, and **Test** in the question that follows.
5. Wait about a minute. The pedal tries three faster speeds (372, 384 and 396 MHz), about 15 seconds each. It is silent meanwhile and leaves the computer; then it comes back by itself, the editor connects again and says what the pedal found.

![Three steps: the standard speed, the pedal testing its speeds, and the result: faster, 396 MHz](images/processor-speed-steps.gif "The test in three pictures, with a simulated pedal: before, during, and what it found. No processor is tested in these pictures.")

![The question before the test starts](images/processor-speed-question.png "The question before the test, with a simulated pedal.")

A speed that does not pass is not used: the pedal goes on at the fastest that passed, and keeps that with its settings, through updates too.

## Go back to the standard speed

**Standard speed**, in the same place, makes the pedal forget what its test found and run at 360 MHz again.

![The settings after a test: faster, 396 MHz, the fastest speed this pedal passed, with Test this pedal and Standard speed](images/processor-speed-tested.png "After a test, with a simulated pedal: the speed it found, and the way back.")

If a pedal stops or sounds wrong after the test, choose **Standard speed**.

## What it is good for

- **More effects beside a capture.** A faster processor has more time for the blocks ([CPU and memory limits](limits.md)).
- **Music from a phone beside a capture.** At 360 MHz, a capture with music leaves the effects no time, and the pedal leaves them out ([music from a phone](bluetooth-audio.md)).

## What was tried, and what was not

::: tried
Processor speed was tried on one pedal: its test passed 372, 384 and 396 MHz every time it ran, and the pedal played at 396 MHz through an evening of trials with captures, effects and music from a phone.

**Not tried:** another pedal, a warm pedal on a stage, a long session, the test over a preset of every kind. A pedal that passes on the desk may not pass warm.

On that pedal, after stops that were forced at the faster speed, it started again at the standard speed for that session, kept what its test had found, and went back to the faster speed at its next normal start.

The test also ran on that pedal [without Bluetooth](bluetooth-editor.md#a-pedal-without-bluetooth) and passed as with it.
:::
