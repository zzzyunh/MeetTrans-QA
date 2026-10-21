"""Play one second of silence to activate default output and inspect loopback.

No captured audio is stored or transcribed.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main():
    import pyaudiowpatch as pyaudio
    import numpy as np
    from audio_capture import AudioCapture
    from vad_processor import VADProcessor
    capture = AudioCapture(sample_rate=16000, chunk_duration=.032)
    vad = VADProcessor(chunk_duration=.032)
    playback = None
    count, samples = 0, 0
    try:
        capture.start()
        wasapi = capture._get_wasapi_info()
        device = capture._pa.get_device_info_by_index(wasapi["defaultOutputDevice"])
        channels, rate = min(2, device["maxOutputChannels"]), int(device["defaultSampleRate"])
        playback = capture._pa.open(format=pyaudio.paInt16, channels=channels, rate=rate,
                                    output=True, output_device_index=device["index"])
        playback.write(np.zeros(rate * channels, dtype=np.int16).tobytes())
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            chunk = capture.get_audio(timeout=.2)
            if chunk is not None:
                chunk = chunk[0] if isinstance(chunk, tuple) else chunk
                vad.process_chunk(chunk)
                count += 1
                samples += len(chunk)
        print(f"Default output -> WASAPI -> Silero: chunks={count}, samples={samples}")
        if not count:
            raise RuntimeError("No loopback packets received; check output device and active playback")
    finally:
        if playback:
            playback.stop_stream()
            playback.close()
        capture.stop()


if __name__ == "__main__":
    main()
