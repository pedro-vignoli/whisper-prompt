```
__        __ _   _  ___  ____   ____   _____  ____
\ \      / /| | | ||_ _|/ ___| |  _ \ | ____||  _ \
 \ \ /\ / / | |_| | | | \___ \ | |_) ||  _|  | |_) |
  \ V  V /  |  _  | | |  ___) ||  __/ | |___ |  _ <
   \_/\_/   |_| |_||___||____/ |_|    |_____||_| \_\

 ____   ____    ___   __  __  ____   _____
|  _ \ |  _ \  / _ \ |  \/  ||  _ \ |_   _|
| |_) || |_) || | | || |\/| || |_) |  | |
|  __/ |  _ < | |_| || |  | ||  __/   | |
|_|    |_| \_\ \___/ |_|  |_||_|      |_|
```

**English** | [Português](README.pt-BR.md)

## About

Windows desktop app for voice dictation. You hold a key, speak, and the text is pasted into the active app. Whisper runs locally. An AI model can then fix the transcription or turn what you said into a well-structured prompt.

## How it works

1. **Record**: hold `F9` (or press `F8` once to start and stop).
2. **Transcribe**: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) runs on your machine, on the GPU when available and on the CPU otherwise.
3. **Improve** (optional): the transcription and the original audio (OGG/Opus) go to an AI model.
4. **Paste**: the result is copied to the clipboard and pasted into the active window.

There are three modes. Press `F10` to switch between them:

| Mode | What it does | Uses AI |
|------|--------------|---------|
| Ditado | Plain transcription | No, fully local |
| Corrigir | Fixes spelling, punctuation and misheard words, keeping your wording | Yes |
| Prompt | Turns the dictation into a prompt, using the selected persona | Yes |

## Highlights

- **Any OpenAI-compatible provider**: OpenRouter, OpenCode Zen, 9Router, Gemini or a custom URL.
- **Fallback queue**: providers are tried top to bottom. If one fails or runs out of credits, the next one is used. If all of them fail, the Whisper text is pasted.
- **Credit warning**: shows the OpenRouter balance and a notice when it gets low.
- **Editable personas**: three come built in (prompt engineer, coding prompt, image prompt). Add your own in `personas.json`.
- **Light on disk**: audio is never written to disk. The history keeps only text and deletes old entries automatically (200 items or 30 days).
- **Keys stored safely**: in the Windows Credential Manager or in a local `.env`, never in the code.

## Requirements

- Windows 10 or 11 and Python 3.10 or newer.
- A microphone.
- For the AI modes: an API key from at least one provider. The Ditado mode works without any key.

## How to run

```
git clone https://github.com/pedro-vignoli/projeto-whisper-prompt.git
cd projeto-whisper-prompt
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.bat
```

The first time, Whisper downloads the selected model (`small` is about 460 MB).

NVIDIA GPU (optional, much faster):

```
.venv\Scripts\pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

## Settings

| Where | What |
|-------|------|
| `Provedores de IA` button | Add providers, set the order, test the connection and pick models |
| `Personas` button | Opens `personas.json` to edit the personas |
| `.env` | API keys (optional, see below) |
| `%APPDATA%\WhisperPrompt\config.json` | Hotkeys, models, credit warning limit, history limits |

API keys can be saved in the app (Windows Credential Manager) or in a `.env` file. A key in `.env` takes priority:

```
copy .env.example .env
```

| Variable | Provider |
|----------|----------|
| `OPENROUTER_API_KEY` | OpenRouter |
| `OPENCODE_API_KEY` | OpenCode Zen |
| `NINEROUTER_API_KEY` | 9Router (local, `http://localhost:20128/v1`) |
| `GEMINI_API_KEY` | Google Gemini |

## Structure

```
|-- app.py            window, hotkeys and the dictation flow
|-- audio.py          microphone recording and OGG/Opus encoding
|-- transcriber.py    local Whisper (GPU with CPU fallback)
|-- llm.py            OpenAI-compatible client and provider queue
|-- widgets.py        providers window and notices
|-- history.py        text-only history in SQLite
|-- config.py         settings, personas and .env loading
|-- run.bat           starts the app without a console
|-- requirements.txt
`-- .env.example
```

## Privacy

In the Ditado mode nothing leaves your computer. In the Corrigir and Prompt modes, the text and the audio are sent to the provider you configured. You can turn the audio off with the `Enviar áudio à IA` option.

## License

MIT. Use it, change it and share it freely.
