"""Whisper local (faster-whisper) com fallback GPU -> CPU."""
import os
import sys
import threading

# Torna as DLLs CUDA (pip nvidia-*) visiveis ao ctranslate2 no Windows.
_nv = os.path.join(sys.prefix, "Lib", "site-packages", "nvidia")
if os.path.isdir(_nv):
    for _pkg in os.listdir(_nv):
        _bin = os.path.join(_nv, _pkg, "bin")
        if os.path.isdir(_bin):
            os.add_dll_directory(_bin)
            os.environ["PATH"] = _bin + os.pathsep + os.environ["PATH"]

from faster_whisper import WhisperModel


class Transcriber:
    def __init__(self):
        self.model = None
        self.name = None
        self.device = None
        self._lock = threading.Lock()

    @property
    def ready(self):
        return self.model is not None

    def load(self, name):
        """Bloqueante: chame numa thread. Devolve a descrição do dispositivo."""
        with self._lock:
            self.model = None
            try:
                model = WhisperModel(name, device="cuda", compute_type="int8_float16")
                device = "GPU"
            except Exception as e:
                model = WhisperModel(name, device="cpu", compute_type="int8")
                device = f"CPU (GPU falhou: {type(e).__name__})"
            self.model, self.name, self.device = model, name, device
            return device

    def transcribe(self, audio, language, vocab=""):
        with self._lock:
            if self.model is None:
                raise RuntimeError("modelo não carregado")
            segments, _ = self.model.transcribe(
                audio,
                language=language,
                initial_prompt=vocab or None,
                vad_filter=True,
                beam_size=5,
            )
            return " ".join(s.text.strip() for s in segments).strip()
