"""Gravação do microfone e conversão para OGG/Opus."""
import io

import numpy as np
import sounddevice as sd
import soundfile as sf

SAMPLE_RATE = 16000


class Recorder:
    def __init__(self, sample_rate=SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.level = 0.0
        self._frames = []
        self._stream = None

    @property
    def active(self):
        return self._stream is not None

    def start(self):
        self._frames = []
        self.level = 0.0

        def on_audio(data, frames, time, status):
            self._frames.append(data.copy())
            self.level = float(np.abs(data).max())

        self._stream = sd.InputStream(samplerate=self.sample_rate, channels=1,
                                      dtype="float32", callback=on_audio)
        self._stream.start()

    def stop(self):
        """Para a gravação e devolve o áudio mono float32 (ou None se vazio)."""
        if self._stream is None:
            return None
        self._stream.stop()
        self._stream.close()
        self._stream = None
        frames, self._frames = self._frames, []  # solta os pedaços da RAM já aqui
        if not frames:
            return None
        return np.concatenate(frames).flatten()


def to_ogg(audio, sample_rate=SAMPLE_RATE):
    """Codifica o áudio em OGG/Opus (~180 KB por minuto de voz)."""
    buf = io.BytesIO()
    sf.write(buf, audio, sample_rate, format="OGG", subtype="OPUS")
    return buf.getvalue()
