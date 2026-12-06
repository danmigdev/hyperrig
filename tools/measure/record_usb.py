"""Record the pedal's output over its USB sound card, on Windows, for the measuring runs.

With USB audio turned on (the editor: Settings, Connections, USB audio; the pedal restarts with it), the pedal is the input
"Microphone (Tank-M HyperRig)": two channels of 16 bits, called 48,000 Hz, which carry the samples its output stage wrote,
the output gate and every fade applied. The recording does not hold the music from a phone, which is mixed later.

What it needs: the Python packages `sounddevice` (which brings PortAudio for Windows) and `numpy`. Nothing is installed by
this script. Where they are missing, put them beside the measuring tools and not into the system:

    python -m pip install --target build/measure-deps sounddevice numpy

A folder build/measure-deps is put on the path here when it exists. To have the pedal's own samples and not a conversion of
them, the recording is opened in the exclusive mode of WASAPI; when Windows refuses that, in the shared mode, which gives the
same samples only while the device's format in the Windows sound settings is "2 channel, 16 bit, 48000 Hz" (said in the
answer as "exclusive": false). Without Python packages, the same recording is made by ffmpeg:

    ffmpeg -f dshow -i audio="Microphone (Tank-M HyperRig)" -ac 2 -ar 48000 -c:a pcm_s16le out.wav

    python -B tools/measure/record_usb.py --list
    python -B tools/measure/record_usb.py --seconds 10 --out build/measure/try.wav [--device "Tank-M HyperRig"]

Recording listens to the pedal and changes nothing in it. Opening the sound device is the measuring session's own act."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if (ROOT / 'build/measure-deps').is_dir():
    sys.path.insert(0, str(ROOT / 'build/measure-deps'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

DEVICE, RATE, CHANNELS = 'Tank-M HyperRig', 48000, 2


def devices():
    import sounddevice as sd
    apis = sd.query_hostapis()
    return [{'index': k, 'name': d['name'], 'api': apis[d['hostapi']]['name'], 'inputs': d['max_input_channels'], 'rate': d['default_samplerate']}
            for k, d in enumerate(sd.query_devices()) if d['max_input_channels'] > 0]


def find(name=DEVICE):
    """The input whose name holds `name`, of WASAPI when there is one."""
    found = [d for d in devices() if name.lower() in d['name'].lower()]
    if not found:
        raise SystemExit(f'no recording device named like {name!r}: is USB audio on? (python -B tools/measure/record_usb.py --list)')
    return sorted(found, key=lambda d: 'WASAPI' not in d['api'])[0]


class Recorder:
    """A recording that runs while a run does its changes: frames() says how many frames have come, which is where a change
    that is made now will be in the recording (less the pedal's USB lead of 8 ms and the driver's own delay, which is why
    the analysis looks from a quarter of a second before the mark)."""

    def __init__(self, name=DEVICE):
        import numpy
        import sounddevice as sd
        self.np, self.sd, self.device, self.blocks, self.count, self.problems, self.exclusive = numpy, sd, find(name), [], 0, [], False

        def take(data, frames, when, status):
            if status:
                self.problems.append(str(status))
            self.blocks.append(data.copy())
            self.count += frames
        for exclusive in (True, False):
            try:
                extra = sd.WasapiSettings(exclusive=True) if exclusive and 'WASAPI' in self.device['api'] else None
                self.stream = sd.InputStream(device=self.device['index'], samplerate=RATE, channels=CHANNELS, dtype='int16', callback=take, extra_settings=extra)
                self.exclusive = extra is not None
                break
            except Exception as error:                   # the exclusive mode refused: the shared one
                if not exclusive:
                    raise SystemExit(f'the recording could not be opened: {error}')

    def start(self):
        self.stream.start()
        return self

    def frames(self):
        return self.count

    def stop(self):
        self.stream.stop()
        self.stream.close()
        return self.np.concatenate(self.blocks) if self.blocks else self.np.zeros((0, CHANNELS), dtype='int16')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--list', action='store_true', help='the recording devices, and nothing else')
    parser.add_argument('--device', default=DEVICE)
    parser.add_argument('--seconds', type=float, default=10)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(argv)
    if args.list:
        print(json.dumps(devices(), indent=2))
        return 0
    if not args.out:
        parser.error('--out FILE.wav')
    import sound
    recorder = Recorder(args.device).start()
    time.sleep(args.seconds)
    data = recorder.stop()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sound.write_wav(args.out, RATE, data)
    print(json.dumps({'file': str(args.out), 'frames': len(data), 'device': recorder.device['name'], 'api': recorder.device['api'],
                      'exclusive': recorder.exclusive, 'problems': recorder.problems[:5]}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
