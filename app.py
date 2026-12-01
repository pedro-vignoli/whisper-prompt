import os
import sys
import threading
import queue
import time

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"

import numpy as np
import pyperclip
import customtkinter as ctk
from pynput import keyboard

import config as cfgmod
from audio import Recorder, to_ogg, SAMPLE_RATE
from transcriber import Transcriber
from history import History
import llm
from widgets import Toast, ProvidersWindow

CREDITS_URL = "https://openrouter.ai/settings/credits"

MODELS = ["small", "medium", "large-v3-turbo"]
LANGS = {"Português": "pt", "English": "en", "Español": "es", "Auto": None}
MODES = ["Ditado", "Corrigir", "Prompt"]
HOTKEYS = {f"F{i}": getattr(keyboard.Key, f"f{i}") for i in range(6, 13)}


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Whisper Prompt")
        self.geometry("720x660")
        ctk.set_appearance_mode("dark")

        cfgmod.load_env()
        self.cfg = cfgmod.load_config()
        if llm.migrate(self.cfg):
            cfgmod.save_config(self.cfg)
        self.personas, personas_err = cfgmod.load_personas()
        self._personas_mtime = cfgmod.personas_mtime()

        self.recorder = Recorder()
        self.transcriber = Transcriber()
        self.llm = llm.LLM()
        self._providers_win = None
        self.history = History(cfgmod.HISTORY_PATH)
        self.history.prune(self.cfg["history_max_items"], self.cfg["history_max_days"])

        self.ui_queue = queue.Queue()
        self._toggle_down = False
        self._mode_down = False
        self._history_win = None
        self._warned_low = False  # alerta de saldo baixo: 1x por sessão
        self._warned_out = False  # alerta de saldo zerado (HTTP 402): 1x por sessão

        self._build_ui()
        self._save_config()
        self._start_hotkey_listener()
        self.load_model()
        if personas_err:
            self.set_status(personas_err)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<FocusIn>", lambda e: self._reload_personas_if_changed())
        self.after(100, self._drain_queue)
        self._refresh_credits()

    # ---------- UI ----------
    def _build_ui(self):
        c = self.cfg

        top = ctk.CTkFrame(self)
        top.pack(fill="x", padx=12, pady=(12, 6))
        self.model_var = ctk.StringVar(value=c["whisper_model"])
        ctk.CTkOptionMenu(top, values=MODELS, variable=self.model_var, width=140,
                          command=lambda _: self.load_model()).pack(side="left", padx=6, pady=6)
        self.lang_var = ctk.StringVar(value=c["language"])
        ctk.CTkOptionMenu(top, values=list(LANGS), variable=self.lang_var, width=110,
                          command=lambda _: self._save_config()).pack(side="left", padx=6, pady=6)
        ctk.CTkButton(top, text="Histórico", width=80, fg_color="gray30",
                      command=self._open_history).pack(side="right", padx=4)
        ctk.CTkButton(top, text="Personas", width=80, fg_color="gray30",
                      command=self._edit_personas).pack(side="right", padx=4)
        ctk.CTkButton(top, text="Provedores de IA", width=120,
                      command=self._open_providers).pack(side="right", padx=4)

        mode = ctk.CTkFrame(self)
        mode.pack(fill="x", padx=12, pady=6)
        self.mode_var = ctk.StringVar(value=c["mode"] if c["mode"] in MODES else "Ditado")
        ctk.CTkSegmentedButton(mode, values=MODES, variable=self.mode_var,
                               command=lambda _: self._on_mode_change()).pack(side="left", padx=6, pady=6)
        ctk.CTkLabel(mode, text="Persona:").pack(side="left", padx=(12, 4))
        names = list(self.personas["personas"])
        self.persona_var = ctk.StringVar(value=c["persona"] if c["persona"] in names else names[0])
        self.persona_menu = ctk.CTkOptionMenu(mode, values=names, variable=self.persona_var, width=200,
                                              command=lambda _: self._save_config())
        self.persona_menu.pack(side="left", padx=4, pady=6)

        keys = ctk.CTkFrame(self)
        keys.pack(fill="x", padx=12, pady=6)
        self.key_var = self._key_menu(keys, "Segurar:", c["hold_key"])
        self.toggle_var = self._key_menu(keys, "Liga/desliga:", c["toggle_key"])
        self.mode_key_var = self._key_menu(keys, "Trocar modo:", c["mode_key"])

        opts = ctk.CTkFrame(self)
        opts.pack(fill="x", padx=12, pady=6)
        self.paste_var = ctk.BooleanVar(value=c["paste"])
        self.append_var = ctk.BooleanVar(value=c["append"])
        self.audio_var = ctk.BooleanVar(value=c["send_audio"])
        for text, var in (("Colar no app ativo", self.paste_var),
                          ("Acumular texto", self.append_var),
                          ("Enviar áudio à IA", self.audio_var)):
            ctk.CTkCheckBox(opts, text=text, variable=var,
                            command=self._save_config).pack(side="left", padx=10, pady=8)

        self.vocab = ctk.CTkEntry(self, placeholder_text="Vocabulário/nomes frequentes (ex: Ana, FastAPI, Python)")
        if c["vocab"]:
            self.vocab.insert(0, c["vocab"])
        self.vocab.pack(fill="x", padx=12, pady=6)
        self.vocab.bind("<FocusOut>", lambda e: self._save_config())

        self.textbox = ctk.CTkTextbox(self, wrap="word", font=("Segoe UI", 15))
        self.textbox.pack(fill="both", expand=True, padx=12, pady=6)

        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=12, pady=(0, 12))
        self.rec_btn = ctk.CTkButton(bottom, text="🎤 Segurar", height=40)
        self.rec_btn.pack(side="left", fill="x", expand=True, padx=(0, 3))
        self.rec_btn.bind("<ButtonPress-1>", lambda e: self.start_recording())
        self.rec_btn.bind("<ButtonRelease-1>", lambda e: self.stop_recording())
        self.toggle_btn = ctk.CTkButton(bottom, text="⏺ Gravar", height=40, fg_color="#2b7a4b",
                                        hover_color="#226139", command=self.toggle_recording)
        self.toggle_btn.pack(side="left", fill="x", expand=True, padx=3)
        ctk.CTkButton(bottom, text="Copiar", width=80, height=40, command=self._copy_all).pack(side="left", padx=3)
        ctk.CTkButton(bottom, text="Limpar", width=80, height=40, fg_color="gray30",
                      command=lambda: self.textbox.delete("1.0", "end")).pack(side="left", padx=3)

        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=14, pady=(0, 8))
        self.credit_label = ctk.CTkLabel(foot, text="", anchor="e", text_color="gray60")
        self.credit_label.pack(side="right")
        self.status = ctk.CTkLabel(foot, text="Iniciando...", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self._on_mode_change(save=False)

    def _key_menu(self, parent, label, value):
        ctk.CTkLabel(parent, text=label).pack(side="left", padx=(10, 4), pady=6)
        var = ctk.StringVar(value=value if value in HOTKEYS else "F9")
        ctk.CTkOptionMenu(parent, values=list(HOTKEYS), variable=var, width=70,
                          command=lambda _: self._save_config()).pack(side="left", padx=4, pady=6)
        return var

    def _on_mode_change(self, save=True):
        self.persona_menu.configure(state="normal" if self.mode_var.get() == "Prompt" else "disabled")
        if save:
            self._save_config()

    def _cycle_mode(self):
        i = MODES.index(self.mode_var.get())
        self.mode_var.set(MODES[(i + 1) % len(MODES)])
        self._on_mode_change()
        self.set_status(f"Modo: {self.mode_var.get()}")

    def set_status(self, text):
        self.ui_queue.put(("status", text))

    def _drain_queue(self):
        while not self.ui_queue.empty():
            kind, val = self.ui_queue.get()
            if kind == "status":
                self.status.configure(text=val)
            elif kind == "text":
                if not self.append_var.get():
                    self.textbox.delete("1.0", "end")
                elif self.textbox.get("1.0", "end").strip():
                    self.textbox.insert("end", "\n\n" if "\n" in val else " ")
                self.textbox.insert("end", val)
                self.textbox.see("end")
            elif kind == "credits":
                self._show_credits(val)
            elif kind == "refresh_credits":
                self._refresh_credits()
            elif kind == "credits_out" and not self._warned_out:
                self._warned_out = self._warned_low = True
                self._toast_credits(out=True, name=val)
        self.after(100, self._drain_queue)

    # ---------- creditos ----------
    def _openrouter_key(self):
        """Chave do primeiro provedor OpenRouter ativo (pra mostrar o saldo)."""
        for p in self.cfg["providers"]:
            if p.get("enabled") and llm.is_openrouter(p["base_url"]):
                return llm.get_api_key(p["base_url"])
        return None

    def _refresh_credits(self):
        """Consulta saldo do OpenRouter em segundo plano (startup e após cada uso)."""
        key = self._openrouter_key()
        if not key:
            self.credit_label.configure(text="")
            return

        def work():
            try:
                self.ui_queue.put(("credits", llm.openrouter_status(key)))
            except Exception:
                self.ui_queue.put(("credits", "erro"))

        threading.Thread(target=work, daemon=True).start()

    def _show_credits(self, st):
        if st == "erro":
            self.credit_label.configure(text="Saldo: ?", text_color="gray60")
            return
        bal, alert_at = st["balance"], self.cfg["credit_alert_usd"]
        text = f"OpenRouter: US$ {bal:.2f}".replace(".", ",")
        if st["free_left"] is not None:
            text += f" · grátis {st['free_left']}/{st['free_limit']} hoje"
        color = "#e0a030" if bal < alert_at else "gray60"
        self.credit_label.configure(text=text, text_color=color)
        if bal < alert_at and not self._warned_low:
            self._warned_low = True
            self._toast_credits(out=False, balance=bal)

    def _toast_credits(self, out, balance=0.0, name="OpenRouter"):
        provs = self.cfg["providers"]
        idx = next((i for i, p in enumerate(provs) if p["name"] == name), -1)
        nxt = next((p["name"] for p in provs[idx + 1:] if p.get("enabled")), None)
        then = (f"O app segue normalmente com o próximo da sua lista: {nxt}."
                if nxt else "O modo Ditado continua funcionando normalmente.")
        if out:
            title, body = f"Créditos do {name} esgotados", f"Tudo certo: {then[0].lower() + then[1:]}"
        else:
            title = "Seu saldo está acabando"
            body = (f"Restam US$ {balance:.2f} no OpenRouter. ".replace(".", ",", 1) +
                    f"Quando zerar, {then[0].lower() + then[1:]}")
        Toast(self, title, body, icon="💳", action_text="Adicionar créditos", action_url=CREDITS_URL,
              timeout_ms=None if out else 15000)

    # ---------- provedores ----------
    def _open_providers(self):
        if self._providers_win is not None and self._providers_win.winfo_exists():
            self._providers_win.focus()
            return

        def changed():
            cfgmod.save_config(self.cfg)
            self._refresh_credits()

        self._providers_win = ProvidersWindow(self, self.cfg["providers"], changed)

    def _copy_all(self):
        pyperclip.copy(self.textbox.get("1.0", "end").strip())
        self.set_status("Copiado.")

    # ---------- config / personas / chave ----------
    def _save_config(self):
        self.cfg.update({
            "whisper_model": self.model_var.get(),
            "language": self.lang_var.get(),
            "mode": self.mode_var.get(),
            "persona": self.persona_var.get(),
            "hold_key": self.key_var.get(),
            "toggle_key": self.toggle_var.get(),
            "mode_key": self.mode_key_var.get(),
            "paste": self.paste_var.get(),
            "append": self.append_var.get(),
            "send_audio": self.audio_var.get(),
            "vocab": self.vocab.get().strip(),
        })
        cfgmod.save_config(self.cfg)
        # Copia simples pra thread do pynput (nao le variaveis Tk fora da thread da UI).
        self._keys = {k: HOTKEYS[self.cfg[k]] for k in ("hold_key", "toggle_key", "mode_key")}

    def _edit_personas(self):
        cfgmod.load_personas()  # garante que o arquivo existe
        os.startfile(cfgmod.PERSONAS_PATH)
        self.set_status("Edite e salve o personas.json. O app recarrega ao voltar pra janela.")

    def _reload_personas_if_changed(self):
        mtime = cfgmod.personas_mtime()
        if mtime == self._personas_mtime:
            return
        self._personas_mtime = mtime
        self.personas, err = cfgmod.load_personas()
        names = list(self.personas["personas"])
        self.persona_menu.configure(values=names)
        if self.persona_var.get() not in names:
            self.persona_var.set(names[0])
        self.set_status(err or f"Personas recarregadas ({len(names)}).")

    # ---------- modelo ----------
    def load_model(self):
        name = self.model_var.get()
        self._save_config()
        self.set_status(f"Carregando modelo {name} (primeira vez baixa o arquivo)...")

        def work():
            device = self.transcriber.load(name)
            self.set_status(f"Pronto [{name} | {device}]. Segure {self.key_var.get()}, "
                            f"aperte {self.toggle_var.get()} pra ligar/desligar, "
                            f"{self.mode_key_var.get()} troca o modo.")

        threading.Thread(target=work, daemon=True).start()

    # ---------- gravacao ----------
    def start_recording(self):
        if self.recorder.active:
            return
        if not self.transcriber.ready:
            self.set_status("Modelo ainda carregando...")
            return
        try:
            self.recorder.start()
        except Exception as e:
            self.set_status(f"Erro no microfone: {e}")
            return
        self.toggle_btn.configure(text="⏹ Parar", fg_color="#b03a3a", hover_color="#8c2e2e")
        self._tick_level()

    def toggle_recording(self):
        if self.recorder.active:
            self.stop_recording()
        else:
            self.start_recording()

    def _tick_level(self):
        if not self.recorder.active:
            return
        bars = int(min(self.recorder.level * 40, 1.0) * 20)
        self.status.configure(text=f"🔴 Gravando [{self.mode_var.get()}]  " + "█" * bars + "░" * (20 - bars))
        self.after(80, self._tick_level)

    def stop_recording(self):
        if not self.recorder.active:
            return
        self.toggle_btn.configure(text="⏺ Gravar", fg_color="#2b7a4b", hover_color="#226139")
        audio = self.recorder.stop()
        if audio is None or len(audio) < SAMPLE_RATE * 0.3:
            self.set_status("Áudio muito curto.")
            return
        if np.abs(audio).max() < 0.005:
            self.set_status("Microfone mudo (nível ~0). Verifique volume/mudo em Configurações > Som > Entrada.")
            return
        self._save_config()
        # Snapshot das opções na thread da UI; o worker não toca em widgets.
        job = {
            "mode": self.mode_var.get(),
            "persona": self.persona_var.get(),
            "language": LANGS[self.lang_var.get()],
            "vocab": self.vocab.get().strip(),
            "send_audio": self.audio_var.get(),
            "paste": self.paste_var.get(),
            "providers": [dict(p) for p in self.cfg["providers"]],
            "reasoning_effort": self.cfg["reasoning_effort"],
        }
        self.set_status("Transcrevendo...")
        threading.Thread(target=self._process, args=(audio, job), daemon=True).start()

    def _process(self, audio, job):
        try:
            raw = self.transcriber.transcribe(audio, job["language"], job["vocab"])
        except Exception as e:
            self.set_status(f"Erro no Whisper: {e}")
            return
        if not raw:
            self.set_status("Nada detectado.")
            return

        final, note = raw, "Pronto. Texto copiado."
        if job["mode"] != "Ditado":
            self.set_status("Transcrito. Melhorando com IA...")
            t0 = time.time()
            try:
                if job["mode"] == "Corrigir":
                    system, temp = self.personas["correcao"], 0.2
                else:
                    system, temp = self.personas["personas"][job["persona"]], 0.5
                ogg = to_ogg(audio) if job["send_audio"] else None
                def on_event(kind, data):
                    if kind == "trying":
                        self.set_status(f"Tentando o próximo provedor: {data}...")
                    elif kind == "out_of_credits":
                        self.ui_queue.put(("credits_out", data["name"]))

                final, used_audio, via = self.llm.process(
                    job["providers"], system, raw, audio_ogg=ogg, vocab=job["vocab"], temperature=temp,
                    reasoning_effort=job["reasoning_effort"], on_event=on_event)
                extra = f" via {via}" + (" (sem áudio)" if ogg and not used_audio else "")
                note = f"Pronto [{job['mode']}] em {time.time() - t0:.1f}s{extra}. Texto copiado."
            except Exception as e:
                msg = str(e).splitlines()[0][:140] if str(e) else type(e).__name__
                note = f"IA falhou ({msg}). Usei o texto do Whisper."
            finally:
                ogg = None  # áudio nunca vai pro disco; solta da RAM
            self.ui_queue.put(("refresh_credits", None))

        self.ui_queue.put(("text", final))
        pyperclip.copy(final)
        if job["paste"]:
            ctl = keyboard.Controller()
            with ctl.pressed(keyboard.Key.ctrl):
                ctl.press("v")
                ctl.release("v")
        self.history.add(job["mode"], job["persona"] if job["mode"] == "Prompt" else "", raw, final)
        self.set_status(note)

    # ---------- historico ----------
    def _open_history(self):
        if self._history_win is not None and self._history_win.winfo_exists():
            self._history_win.focus()
            return
        win = ctk.CTkToplevel(self)
        win.title("Histórico")
        win.geometry("620x520")
        win.after(50, win.focus)
        self._history_win = win
        frame = ctk.CTkScrollableFrame(win)
        frame.pack(fill="both", expand=True, padx=8, pady=8)
        state = {"offset": 0}
        more = ctk.CTkButton(win, text="Carregar mais", fg_color="gray30")
        more.pack(pady=(0, 8))

        def use(text):
            self.ui_queue.put(("text", text))
            pyperclip.copy(text)
            self.set_status("Item do histórico copiado.")

        def load_page():
            rows = self.history.recent(limit=50, offset=state["offset"])
            state["offset"] += len(rows)
            for ts, mode, persona, raw, final in rows:
                item = ctk.CTkFrame(frame)
                item.pack(fill="x", pady=3)
                head = time.strftime("%d/%m %H:%M", time.localtime(ts)) + f" · {mode}"
                if persona:
                    head += f" · {persona}"
                ctk.CTkLabel(item, text=head, anchor="w", text_color="gray60").pack(fill="x", padx=8, pady=(4, 0))
                preview = final if len(final) <= 220 else final[:220] + "…"
                ctk.CTkLabel(item, text=preview, anchor="w", justify="left",
                             wraplength=520).pack(fill="x", padx=8)
                btns = ctk.CTkFrame(item, fg_color="transparent")
                btns.pack(fill="x", padx=8, pady=(0, 4))
                ctk.CTkButton(btns, text="Usar", width=60, height=24,
                              command=lambda t=final: use(t)).pack(side="left", padx=(0, 4))
                if raw != final:
                    ctk.CTkButton(btns, text="Usar original", width=100, height=24, fg_color="gray30",
                                  command=lambda t=raw: use(t)).pack(side="left")
            if len(rows) < 50:
                more.configure(state="disabled", text="Fim do histórico")

        more.configure(command=load_page)
        load_page()

    # ---------- atalho global ----------
    def _start_hotkey_listener(self):
        def on_press(key):
            if key == self._keys["hold_key"]:
                self.after(0, self.start_recording)
            elif key == self._keys["toggle_key"] and not self._toggle_down:
                self._toggle_down = True  # ignora auto-repeat da tecla
                self.after(0, self.toggle_recording)
            elif key == self._keys["mode_key"] and not self._mode_down:
                self._mode_down = True
                self.after(0, self._cycle_mode)

        def on_release(key):
            if key == self._keys["hold_key"]:
                self.after(0, self.stop_recording)
            elif key == self._keys["toggle_key"]:
                self._toggle_down = False
            elif key == self._keys["mode_key"]:
                self._mode_down = False

        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        self.listener.daemon = True
        self.listener.start()

    def _on_close(self):
        try:
            self._save_config()
        finally:
            self.listener.stop()
            self.destroy()


if __name__ == "__main__":
    App().mainloop()
