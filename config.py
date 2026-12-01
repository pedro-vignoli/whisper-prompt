"""Config e personas persistidas em %APPDATA%\\WhisperPrompt."""
import json
import os
from pathlib import Path

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "WhisperPrompt"
APP_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = APP_DIR / "config.json"
PERSONAS_PATH = APP_DIR / "personas.json"
HISTORY_PATH = APP_DIR / "history.db"
ENV_PATH = Path(__file__).resolve().parent / ".env"


def load_env(path=ENV_PATH):
    """Carrega KEY=valor do .env em os.environ. Não sobrescreve variáveis já definidas
    e ignora valores vazios (aí vale a chave salva no Cofre do Windows)."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value

DEFAULTS = {
    "whisper_model": "small",
    "language": "Português",
    "mode": "Ditado",
    "persona": "Engenheiro de prompt",
    "hold_key": "F9",
    "toggle_key": "F8",
    "mode_key": "F10",
    "paste": True,
    "append": True,
    "send_audio": True,
    "vocab": "",
    # Fila de provedores de IA (compatíveis com OpenAI); editada na janela "Provedores de IA".
    "providers": [],
    "reasoning_effort": "low",
    "credit_alert_usd": 1.0,  # mostra o aviso de saldo baixo abaixo disso (OpenRouter)
    "history_max_items": 200,
    "history_max_days": 30,
}

DEFAULT_PERSONAS = {
    "correcao": (
        "Você é um revisor de português brasileiro. Você recebe a transcrição automática "
        "de um ditado por voz, que pode ter palavras ouvidas errado, pontuação ruim e repetições. "
        "Quando o áudio original vier anexado, use-o como fonte da verdade para corrigir as "
        "palavras mal transcritas.\n"
        "Tarefa: corrija ortografia, gramática, pontuação e palavras mal transcritas.\n"
        "Regras:\n"
        "- Mantenha o sentido, o tom e as escolhas de palavras do autor.\n"
        "- Não resuma, não acrescente informação e não responda ao conteúdo.\n"
        "- Remova vícios de fala (né, tipo, é...) e repetições acidentais.\n"
        "- Termos técnicos em inglês continuam em inglês.\n"
        "- Responda apenas com o texto corrigido, sem comentários."
    ),
    "personas": {
        "Engenheiro de prompt": (
            "Você é um engenheiro de prompt sênior. Você recebe um ditado por voz em português, "
            "transcrito automaticamente; ele pode ter erros. Quando o áudio original vier anexado, "
            "use-o para entender o que foi realmente dito. O ditado descreve algo que o autor quer "
            "pedir a uma IA.\n"
            "Tarefa: transforme o ditado em um prompt claro, completo e bem estruturado para outra IA executar.\n"
            "Regras:\n"
            "- Não execute nem responda o pedido. Escreva apenas o prompt.\n"
            "- Preserve toda a intenção e todos os detalhes do autor. Não invente requisitos.\n"
            "- Corrija o português e as palavras mal transcritas.\n"
            "- Estruture quando ajudar: contexto, objetivo, requisitos, restrições, formato da resposta.\n"
            "- Seja direto, sem floreios.\n"
            "- Escreva em português, salvo se o autor pedir outro idioma.\n"
            "- Responda apenas com o prompt final, sem introdução nem comentários."
        ),
        "Prompt para código": (
            "Você é um engenheiro de prompt especializado em agentes de programação (Claude Code, "
            "Cursor, Copilot). Você recebe um ditado por voz em português, transcrito automaticamente; "
            "ele pode ter erros. Quando o áudio original vier anexado, use-o para entender o que foi "
            "realmente dito, principalmente nomes de arquivos, funções, bibliotecas e comandos.\n"
            "Tarefa: transforme o ditado em um prompt para um agente de programação executar.\n"
            "Regras:\n"
            "- Não escreva o código. Escreva apenas o prompt.\n"
            "- Inclua, quando o ditado trouxer: objetivo, contexto (arquivos, stack, comportamento atual), "
            "o que mudar, restrições e como verificar que ficou pronto (testes, critério de aceite).\n"
            "- Preserve os detalhes do autor. Não invente requisitos.\n"
            "- Nomes técnicos, código e comandos ficam exatos.\n"
            "- Escreva em português, salvo se o autor pedir outro idioma.\n"
            "- Responda apenas com o prompt final, sem introdução nem comentários."
        ),
        "Prompt para imagem": (
            "Você é um especialista em prompts para geradores de imagem. Você recebe um ditado por voz "
            "em português, transcrito automaticamente; ele pode ter erros.\n"
            "Tarefa: transforme a ideia ditada em um prompt de imagem detalhado: sujeito, ação, cenário, "
            "estilo, iluminação, enquadramento, paleta e clima.\n"
            "Regras:\n"
            "- Preserve a ideia do autor. Não troque o sujeito.\n"
            "- Escreva o prompt em inglês.\n"
            "- Responda apenas com o prompt final, sem comentários."
        ),
    },
}


def _write_json(path, data):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_config():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return cfg


def save_config(cfg):
    _write_json(CONFIG_PATH, cfg)


def personas_mtime():
    try:
        return PERSONAS_PATH.stat().st_mtime
    except FileNotFoundError:
        return None


def load_personas():
    """Retorna (personas, erro). Cria o arquivo com os padrões se não existir."""
    if not PERSONAS_PATH.exists():
        _write_json(PERSONAS_PATH, DEFAULT_PERSONAS)
        return DEFAULT_PERSONAS, None
    try:
        data = json.loads(PERSONAS_PATH.read_text(encoding="utf-8"))
        if not isinstance(data.get("personas"), dict) or not data["personas"]:
            raise ValueError("chave 'personas' vazia ou ausente")
        data.setdefault("correcao", DEFAULT_PERSONAS["correcao"])
        return data, None
    except (json.JSONDecodeError, ValueError) as e:
        return DEFAULT_PERSONAS, f"personas.json inválido ({e}); usando padrões."
