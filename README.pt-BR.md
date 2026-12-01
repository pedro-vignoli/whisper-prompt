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

[English](README.md) | **Português**

## Sobre

App de ditado por voz para Windows. Você segura uma tecla, fala, e o texto é colado no app que está aberto. O Whisper roda no seu computador. Depois, uma IA pode corrigir a transcrição ou transformar o que você falou em um prompt bem estruturado.

## Como funciona

1. **Gravar**: segure `F9` (ou aperte `F8` uma vez para ligar e desligar).
2. **Transcrever**: o [faster-whisper](https://github.com/SYSTRAN/faster-whisper) roda no seu computador, na GPU quando tem e na CPU quando não tem.
3. **Melhorar** (opcional): a transcrição e o áudio original (OGG/Opus) vão para um modelo de IA.
4. **Colar**: o resultado vai para a área de transferência e é colado na janela ativa.

São três modos. Aperte `F10` para trocar:

| Modo | O que faz | Usa IA |
|------|-----------|--------|
| Ditado | Só transcreve | Não, tudo local |
| Corrigir | Corrige ortografia, pontuação e palavras mal ouvidas, mantendo o seu jeito de falar | Sim |
| Prompt | Transforma o ditado em um prompt, usando a persona escolhida | Sim |

## Destaques

- **Qualquer provedor compatível com OpenAI**: OpenRouter, OpenCode Zen, 9Router, Gemini ou uma URL própria.
- **Fila de fallback**: os provedores são tentados de cima para baixo. Se um falhar ou ficar sem crédito, o próximo é usado. Se todos falharem, o texto do Whisper é colado.
- **Aviso de crédito**: mostra o saldo do OpenRouter e avisa quando ele está acabando.
- **Personas editáveis**: vêm três prontas (engenheiro de prompt, prompt para código, prompt para imagem). Crie as suas no `personas.json`.
- **Leve no disco**: o áudio nunca é gravado em disco. O histórico guarda só texto e apaga os itens antigos sozinho (200 itens ou 30 dias).
- **Chaves protegidas**: no Gerenciador de Credenciais do Windows ou num `.env` local, nunca no código.

## Requisitos

- Windows 10 ou 11 e Python 3.10 ou mais novo.
- Um microfone.
- Para os modos com IA: a chave de API de pelo menos um provedor. O modo Ditado funciona sem chave.

## Como executar

```
git clone https://github.com/pedro-vignoli/projeto-whisper-prompt.git
cd projeto-whisper-prompt
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
run.bat
```

Na primeira vez, o Whisper baixa o modelo escolhido (o `small` tem cerca de 460 MB).

GPU NVIDIA (opcional, bem mais rápido):

```
.venv\Scripts\pip install nvidia-cublas-cu12 nvidia-cudnn-cu12
```

## Configurações

| Onde | O quê |
|------|-------|
| Botão `Provedores de IA` | Adicionar provedores, mudar a ordem, testar a conexão e escolher modelos |
| Botão `Personas` | Abre o `personas.json` para editar as personas |
| `.env` | Chaves de API (opcional, veja abaixo) |
| `%APPDATA%\WhisperPrompt\config.json` | Teclas, modelos, limite do aviso de crédito e do histórico |

As chaves de API podem ser salvas no app (Gerenciador de Credenciais do Windows) ou num arquivo `.env`. A chave do `.env` tem prioridade:

```
copy .env.example .env
```

| Variável | Provedor |
|----------|----------|
| `OPENROUTER_API_KEY` | OpenRouter |
| `OPENCODE_API_KEY` | OpenCode Zen |
| `NINEROUTER_API_KEY` | 9Router (local, `http://localhost:20128/v1`) |
| `GEMINI_API_KEY` | Google Gemini |

## Estrutura

```
|-- app.py            janela, atalhos e o fluxo do ditado
|-- audio.py          gravação do microfone e conversão para OGG/Opus
|-- transcriber.py    Whisper local (GPU, com a CPU de reserva)
|-- llm.py            cliente compatível com OpenAI e fila de provedores
|-- widgets.py        janela de provedores e avisos
|-- history.py        histórico só de texto em SQLite
|-- config.py         configurações, personas e leitura do .env
|-- run.bat           abre o app sem console
|-- requirements.txt
`-- .env.example
```

## Privacidade

No modo Ditado nada sai do seu computador. Nos modos Corrigir e Prompt, o texto e o áudio vão para o provedor que você configurou. Dá para desligar o envio do áudio na opção `Enviar áudio à IA`.

## Licença

MIT. Use, modifique e compartilhe à vontade.
