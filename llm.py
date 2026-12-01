"""Cliente de IA para qualquer API compatível com OpenAI (OpenRouter, OpenCode Zen, 9Router, Gemini...).

Os provedores formam uma fila: o app tenta o primeiro ativo; se falhar ou ficar sem
crédito, tenta o próximo. As chaves vêm do .env / variáveis de ambiente (prioridade) ou
do Cofre de Credenciais do Windows (keyring), indexadas pela URL base. Provedores com a
mesma URL compartilham a chave.
"""
import base64
import json
import os
import time
import urllib.error
import urllib.request
import uuid

import keyring

KEYRING_SERVICE = "WhisperPrompt"
FREE_OPENROUTER_MODEL = "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free"

PRESETS = {
    "OpenRouter": {"base_url": "https://openrouter.ai/api/v1", "model": "google/gemini-3.8-flash"},
    "OpenCode Zen": {"base_url": "https://opencode.ai/zen/v1", "model": ""},
    "9Router (local)": {"base_url": "http://localhost:20128/v1", "model": ""},
    "Gemini": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "gemini-flash-latest"},
    "Personalizado": {"base_url": "", "model": ""},
}


def new_provider(preset="OpenRouter", **override):
    p = {"id": uuid.uuid4().hex[:8], "name": preset, "base_url": PRESETS[preset]["base_url"],
         "model": PRESETS[preset]["model"], "enabled": True}
    p.update(override)
    return p


def is_openrouter(base_url):
    return "openrouter.ai" in (base_url or "")


# ---------- chaves ----------
# Variável de ambiente (ou .env) de cada provedor conhecido. Tem prioridade sobre o Cofre.
ENV_KEYS = {
    "openrouter.ai": "OPENROUTER_API_KEY",
    "opencode.ai": "OPENCODE_API_KEY",
    "localhost:20128": "NINEROUTER_API_KEY",
    "127.0.0.1:20128": "NINEROUTER_API_KEY",
    "generativelanguage.googleapis.com": "GEMINI_API_KEY",
}


def env_var_for(base_url):
    for host, var in ENV_KEYS.items():
        if host in (base_url or ""):
            return var
    return None


def _key_user(base_url):
    return "key:" + base_url.strip().rstrip("/").lower()


def key_source(base_url):
    """'.env', 'cofre' ou None: de onde vem a chave desse provedor."""
    var = env_var_for(base_url)
    if var and os.environ.get(var):
        return ".env"
    if base_url and keyring.get_password(KEYRING_SERVICE, _key_user(base_url)):
        return "cofre"
    return None


def get_api_key(base_url):
    if not base_url:
        return None
    var = env_var_for(base_url)
    if var and os.environ.get(var):
        return os.environ[var]
    return keyring.get_password(KEYRING_SERVICE, _key_user(base_url))


def set_api_key(base_url, key):
    if key:
        keyring.set_password(KEYRING_SERVICE, _key_user(base_url), key)
    else:
        try:
            keyring.delete_password(KEYRING_SERVICE, _key_user(base_url))
        except keyring.errors.PasswordDeleteError:
            pass


def migrate(cfg):
    """Config antiga (um provedor só) -> fila de provedores. Devolve True se mudou algo."""
    if cfg.get("providers"):
        return False
    base = PRESETS["OpenRouter"]["base_url"]
    legacy = keyring.get_password(KEYRING_SERVICE, "openrouter_api_key")
    if legacy:
        if not get_api_key(base):
            set_api_key(base, legacy)
        keyring.delete_password(KEYRING_SERVICE, "openrouter_api_key")
    cfg["providers"] = [
        new_provider("OpenRouter", model=cfg.get("openrouter_model") or PRESETS["OpenRouter"]["model"]),
        new_provider("OpenRouter", name="OpenRouter (grátis)",
                     model=cfg.get("openrouter_fallback_model") or FREE_OPENROUTER_MODEL),
    ]
    for old in ("provider", "openrouter_model", "openrouter_fallback_model", "gemini_model"):
        cfg.pop(old, None)
    return True


# ---------- erros ----------
class AudioRejected(Exception):
    """O provedor recusou o áudio; vale tentar de novo só com texto."""


class OutOfCredits(Exception):
    """HTTP 402: saldo insuficiente no provedor."""


def short_error(e):
    msg = str(e).strip()
    return msg.splitlines()[0][:140] if msg else type(e).__name__


def _request(url, key, body=None, timeout=60):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if is_openrouter(url):
        headers["X-Title"] = "Whisper Prompt"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        try:
            parsed = json.loads(detail)
            err = parsed[0]["error"] if isinstance(parsed, list) else parsed["error"]
            detail = err.get("message", str(err)) if isinstance(err, dict) else str(err)
        except (ValueError, KeyError, TypeError, IndexError):
            detail = detail[:200]
        if body and e.code in (400, 402, 415, 422) and _has_audio(body) and "audio" in detail.lower():
            raise AudioRejected(detail) from None
        if e.code == 402:
            raise OutOfCredits(detail) from None
        if e.code == 401:
            raise RuntimeError("chave inválida ou ausente") from None
        raise RuntimeError(f"HTTP {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"sem conexão ({e.reason})") from None


def _has_audio(body):
    for msg in body.get("messages", []):
        if isinstance(msg.get("content"), list):
            if any(part.get("type") == "input_audio" for part in msg["content"]):
                return True
    return False


# ---------- chamadas ----------
def _strip_fence(text):
    """Remove um bloco ``` que envolva a resposta inteira."""
    lines = text.strip().splitlines()
    if len(lines) >= 2 and lines[0].startswith("```") and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return text.strip()


def _user_message(transcript, vocab, has_audio):
    msg = f'Transcrição automática (pode conter erros):\n"""\n{transcript}\n"""'
    if vocab:
        msg += f"\n\nNomes e termos que podem aparecer: {vocab}"
    if has_audio:
        msg += "\n\nO áudio original do ditado está anexado."
    return msg


def _content_text(message):
    content = message.get("content") or ""
    if isinstance(content, list):  # alguns provedores devolvem partes
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return _strip_fence(content)


def chat(provider, key, system, user_text, audio_ogg=None, temperature=0.4,
         reasoning_effort="low", max_tokens=2048):
    content = [{"type": "text", "text": user_text}]
    if audio_ogg:
        content.insert(0, {"type": "input_audio", "input_audio": {
            "data": base64.b64encode(audio_ogg).decode("ascii"), "format": "ogg"}})
    body = {
        "model": provider["model"],
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": content}],
        "temperature": temperature,
        "max_tokens": max_tokens,  # teto de custo
    }
    if reasoning_effort and is_openrouter(provider["base_url"]):
        body["reasoning"] = {"effort": reasoning_effort, "exclude": True}
    data = _request(provider["base_url"].rstrip("/") + "/chat/completions", key, body)
    if "error" in data:
        raise RuntimeError(data["error"].get("message", str(data["error"])))
    text = _content_text(data["choices"][0]["message"])
    if not text:
        raise RuntimeError("resposta vazia")
    return text


def test_provider(provider, key):
    """Pedido mínimo. Devolve (ok, mensagem)."""
    t0 = time.time()
    try:
        chat(provider, key, "Responda apenas com a palavra OK.", "Teste de conexão.",
             temperature=0, max_tokens=300)
        return True, f"Funcionando ({time.time() - t0:.1f}s)"
    except OutOfCredits:
        return False, "Sem créditos nesse provedor"
    except Exception as e:
        return False, short_error(e)


def list_models(base_url, key):
    data = _request(base_url.rstrip("/") + "/models", key, timeout=20)
    items = data.get("data", data) if isinstance(data, dict) else data
    return sorted(m["id"] for m in items if isinstance(m, dict) and "id" in m)


def openrouter_status(key):
    """Saldo em US$ e cota diária de modelos grátis do OpenRouter."""
    base = PRESETS["OpenRouter"]["base_url"]
    credits = _request(base + "/credits", key, timeout=15)["data"]
    info = _request(base + "/key", key, timeout=15)["data"]
    free = info.get("free_model_daily_requests") or {}
    return {
        "balance": float(credits["total_credits"]) - float(credits["total_usage"]),
        "free_left": free.get("remaining"),
        "free_limit": free.get("limit"),
    }


class LLM:
    def process(self, providers, system, transcript, audio_ogg=None, vocab="",
                temperature=0.4, reasoning_effort="low", on_event=None):
        """Percorre a fila de provedores. Devolve (texto, usou_audio, nome_do_provedor).

        on_event(tipo, dado): "trying" (nome do próximo) e "out_of_credits" (provedor).
        """
        active = [p for p in providers if p.get("enabled") and p.get("base_url") and p.get("model")]
        if not active:
            raise RuntimeError("nenhum provedor ativo; configure em Provedores")
        errors = []
        for p in active:
            if errors and on_event:
                on_event("trying", p["name"])
            key = get_api_key(p["base_url"])
            try:
                if audio_ogg:
                    try:
                        text = chat(p, key, system, _user_message(transcript, vocab, True), audio_ogg,
                                    temperature, reasoning_effort)
                        return text, True, p["name"]
                    except AudioRejected:
                        pass
                text = chat(p, key, system, _user_message(transcript, vocab, False), None,
                            temperature, reasoning_effort)
                return text, False, p["name"]
            except OutOfCredits:
                errors.append(f"{p['name']}: sem créditos")
                if on_event:
                    on_event("out_of_credits", p)
            except Exception as e:
                errors.append(f"{p['name']}: {short_error(e)}")
        raise RuntimeError(" | ".join(errors))
