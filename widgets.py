"""Componentes de interface: aviso em card (toast) e janela de provedores de IA."""
import threading
import tkinter
import webbrowser

import customtkinter as ctk

import llm

FONT = "Segoe UI"
CARD_BG = ("#ffffff", "#1e232d")
CARD_BORDER = ("#d6dce6", "#2e3644")
MUTED = ("gray40", "gray65")


def _work_area_corner(widget):
    """Canto inferior direito da área de trabalho (sem a barra de tarefas), em pixels físicos."""
    try:
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
        return rect.right, rect.bottom
    except Exception:
        return widget.winfo_screenwidth(), widget.winfo_screenheight() - 48


class Toast(ctk.CTkToplevel):
    """Aviso discreto no canto inferior direito, sem cara de erro."""

    _TRANSPARENT = "#010203"
    _current = None

    def __init__(self, master, title, body, icon="💳", accent="#3b82f6", accent_soft=("#dbe8fd", "#1d2f4d"),
                 action_text=None, action_url=None, timeout_ms=None):
        if Toast._current is not None and Toast._current.winfo_exists():
            Toast._current.destroy()
        super().__init__(master)
        Toast._current = self
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(fg_color=self._TRANSPARENT)
        self.attributes("-transparentcolor", self._TRANSPARENT)
        self.attributes("-alpha", 0.0)

        card = ctk.CTkFrame(self, corner_radius=16, fg_color=CARD_BG,
                            border_width=1, border_color=CARD_BORDER)
        card.pack(fill="both", expand=True)

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=(18, 10), pady=(14, 0))
        ctk.CTkLabel(head, text=icon, width=40, height=40, corner_radius=20, fg_color=accent_soft,
                     font=(FONT, 18)).pack(side="left", anchor="n")
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, padx=(12, 4))
        ctk.CTkLabel(text, text=title, font=(FONT, 15, "bold"), anchor="w").pack(fill="x")
        ctk.CTkLabel(text, text=body, font=(FONT, 13), text_color=MUTED, anchor="w",
                     justify="left", wraplength=270).pack(fill="x", pady=(2, 0))
        ctk.CTkButton(head, text="✕", width=26, height=26, corner_radius=13, fg_color="transparent",
                      hover_color=("gray85", "gray25"), text_color=MUTED,
                      command=self.close).pack(side="right", anchor="n")

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(12, 16))
        if action_text and action_url:
            ctk.CTkButton(btns, text=action_text, height=32, corner_radius=8, fg_color=accent,
                          command=lambda: (webbrowser.open(action_url), self.close())).pack(side="right")
        ctk.CTkButton(btns, text="Agora não" if action_text else "Ok", height=32, width=90, corner_radius=8,
                      fg_color="transparent", border_width=1, border_color=CARD_BORDER,
                      text_color=("gray20", "gray85"), hover_color=("gray90", "gray22"),
                      command=self.close).pack(side="right", padx=(0, 8))

        # Canto inferior direito da área útil (respeita a barra de tarefas em qualquer lado).
        # Tudo em pixels físicos via wm_geometry do Tk: o geometry() do CTk escala só a
        # largura/altura pelo DPI e não a posição, o que jogava o card pra fora da tela.
        self.update_idletasks()
        right, bottom = _work_area_corner(self)
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        margin = int(20 * self.winfo_fpixels("1i") / 96)
        tkinter.Wm.wm_geometry(self, f"{w}x{h}+{right - w - margin}+{bottom - h - margin}")
        self._fade(0.0, 0.97, 0.12)
        if timeout_ms:
            self.after(timeout_ms, self.close)

    def _fade(self, start, end, step, then=None):
        alpha = start

        def tick():
            nonlocal alpha
            if not self.winfo_exists():
                return
            alpha = min(alpha + step, end) if step > 0 else max(alpha + step, end)
            self.attributes("-alpha", alpha)
            if alpha != end:
                self.after(16, tick)
            elif then:
                then()

        tick()

    def close(self):
        if self.winfo_exists():
            self._fade(self.attributes("-alpha"), 0.0, -0.14, self.destroy)


class ProvidersWindow(ctk.CTkToplevel):
    """Fila de provedores: o app tenta de cima pra baixo."""

    def __init__(self, master, providers, on_change):
        super().__init__(master)
        self.title("Provedores de IA")
        self.geometry("620x500")
        self.after(50, self.focus)
        self.providers = providers  # lista compartilhada com a config
        self.on_change = on_change

        ctk.CTkLabel(self, text="Provedores de IA", font=(FONT, 18, "bold"), anchor="w").pack(
            fill="x", padx=18, pady=(16, 0))
        ctk.CTkLabel(self, text="O app tenta de cima para baixo. Se um falhar ou ficar sem crédito, "
                                "usa o próximo da lista.", text_color=MUTED, anchor="w",
                     justify="left", wraplength=580).pack(fill="x", padx=18, pady=(2, 8))

        self.list = ctk.CTkScrollableFrame(self, fg_color="transparent")
        self.list.pack(fill="both", expand=True, padx=12)

        add = ctk.CTkFrame(self, fg_color="transparent")
        add.pack(fill="x", padx=18, pady=12)
        self.preset_var = ctk.StringVar(value="OpenCode Zen")
        ctk.CTkOptionMenu(add, values=list(llm.PRESETS), variable=self.preset_var, width=170).pack(side="left")
        ctk.CTkButton(add, text="+ Adicionar", width=110, command=self._add).pack(side="left", padx=8)
        ctk.CTkButton(add, text="Fechar", width=90, fg_color="gray30", command=self.destroy).pack(side="right")
        self._render()

    def _changed(self):
        self.on_change()
        self._render()

    def _render(self):
        for w in self.list.winfo_children():
            w.destroy()
        for i, p in enumerate(self.providers):
            row = ctk.CTkFrame(self.list, corner_radius=10, fg_color=CARD_BG,
                               border_width=1, border_color=CARD_BORDER)
            row.pack(fill="x", pady=4, padx=4)
            ctk.CTkLabel(row, text=f"{i + 1}", width=22, text_color=MUTED).pack(side="left", padx=(10, 0))
            sw = ctk.CTkSwitch(row, text="", width=40)
            sw.pack(side="left", padx=(4, 0))
            sw.select() if p.get("enabled") else sw.deselect()
            sw.configure(command=lambda p=p, sw=sw: (p.update(enabled=bool(sw.get())), self.on_change()))
            # Botões antes do texto: o pack reserva o espaço deles primeiro.
            for txt, cmd in (("🗑", lambda i=i: self._delete(i)), ("Editar", lambda p=p: self._edit(p)),
                             ("↓", lambda i=i: self._move(i, 1)), ("↑", lambda i=i: self._move(i, -1))):
                ctk.CTkButton(row, text=txt, width=34 if len(txt) < 3 else 64, height=28, fg_color="gray30",
                              command=cmd).pack(side="right", padx=(0, 6))
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=8, pady=8)
            ctk.CTkLabel(info, text=p["name"], font=(FONT, 14, "bold"), anchor="w").pack(fill="x")
            source = llm.key_source(p["base_url"])
            model = p["model"] or "sem modelo definido"
            if len(model) > 34:
                model = model[:33] + "…"
            detail = model + (f"  ·  🔑 chave no {source}" if source else "  ·  sem chave")
            ctk.CTkLabel(info, text=detail, text_color=MUTED, anchor="w", font=(FONT, 12)).pack(fill="x")
        if not self.providers:
            ctk.CTkLabel(self.list, text="Nenhum provedor. Adicione um abaixo.", text_color=MUTED).pack(pady=20)

    def _move(self, i, d):
        j = i + d
        if 0 <= j < len(self.providers):
            self.providers[i], self.providers[j] = self.providers[j], self.providers[i]
            self._changed()

    def _delete(self, i):
        del self.providers[i]
        self._changed()

    def _add(self):
        p = llm.new_provider(self.preset_var.get())
        EditProviderDialog(self, p, on_save=lambda: (self.providers.append(p), self._changed()))

    def _edit(self, p):
        EditProviderDialog(self, p, on_save=self._changed)


class EditProviderDialog(ctk.CTkToplevel):
    def __init__(self, master, provider, on_save):
        super().__init__(master)
        self.title("Provedor")
        self.geometry("520x430")
        self.resizable(False, False)
        self.transient(master)
        self.after(50, self.grab_set)
        self.p, self.on_save = provider, on_save

        form = ctk.CTkFrame(self, fg_color="transparent")
        form.pack(fill="both", expand=True, padx=18, pady=14)
        form.grid_columnconfigure(1, weight=1)

        def label(r, t):
            ctk.CTkLabel(form, text=t, anchor="w").grid(row=r, column=0, sticky="w", pady=6, padx=(0, 10))

        label(0, "Nome")
        self.name = ctk.CTkEntry(form)
        self.name.insert(0, provider["name"])
        self.name.grid(row=0, column=1, columnspan=2, sticky="ew")

        label(1, "URL base")
        self.url = ctk.CTkEntry(form, placeholder_text="https://.../v1")
        self.url.insert(0, provider["base_url"])
        self.url.grid(row=1, column=1, columnspan=2, sticky="ew")

        label(2, "Modelo")
        self.model = ctk.CTkComboBox(form, values=[provider["model"]] if provider["model"] else [])
        self.model.set(provider["model"])
        self.model.grid(row=2, column=1, sticky="ew")
        ctk.CTkButton(form, text="Buscar", width=70, fg_color="gray30",
                      command=self._fetch_models).grid(row=2, column=2, padx=(6, 0))

        label(3, "Chave API")
        has_key = bool(llm.get_api_key(provider["base_url"]))
        self.key = ctk.CTkEntry(form, show="•", placeholder_text="vazio = manter a atual" if has_key else "cole a chave aqui")
        self.key.grid(row=3, column=1, columnspan=2, sticky="ew")
        self.clear_key = ctk.BooleanVar(value=False)
        if has_key:
            ctk.CTkCheckBox(form, text="Apagar a chave salva", variable=self.clear_key).grid(
                row=4, column=1, sticky="w", pady=(2, 0))

        env_var = llm.env_var_for(provider["base_url"])
        note = ("A chave fica no Cofre de Credenciais do Windows. Provedores com a mesma URL usam a mesma chave.")
        if env_var:
            note += f" Se {env_var} estiver preenchida no .env, ela tem prioridade."
        ctk.CTkLabel(form, text=note, text_color=MUTED, wraplength=460, justify="left",
                     anchor="w", font=(FONT, 12)).grid(row=5, column=0, columnspan=3, sticky="ew", pady=(10, 0))

        self.result = ctk.CTkLabel(form, text="", anchor="w", wraplength=460, justify="left")
        self.result.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 0))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 16))
        ctk.CTkButton(btns, text="Testar", width=90, fg_color="gray30", command=self._test).pack(side="left")
        ctk.CTkButton(btns, text="Salvar", width=100, command=self._save).pack(side="right")
        ctk.CTkButton(btns, text="Cancelar", width=90, fg_color="transparent", border_width=1,
                      border_color=CARD_BORDER, command=self.destroy).pack(side="right", padx=8)

    def _draft(self):
        return {**self.p, "name": self.name.get().strip() or "Provedor",
                "base_url": self.url.get().strip().rstrip("/"), "model": self.model.get().strip()}

    def _key_for(self, draft):
        if self.clear_key.get():
            return None
        return self.key.get().strip() or llm.get_api_key(draft["base_url"])

    def _say(self, text, ok=None):
        color = ("#1f8a4c", "#4ade80") if ok else ("#b45309", "#fbbf24") if ok is False else MUTED
        if self.winfo_exists():
            self.result.configure(text=text, text_color=color)

    def _run(self, work, done):
        def go():
            res = work()
            self.after(0, lambda: done(res) if self.winfo_exists() else None)
        threading.Thread(target=go, daemon=True).start()

    def _test(self):
        d = self._draft()
        if not d["base_url"] or not d["model"]:
            return self._say("Preencha a URL base e o modelo.", False)
        key = self._key_for(d)  # lê os campos aqui, na thread da UI
        self._say("Testando...")
        self._run(lambda: llm.test_provider(d, key), lambda r: self._say(r[1], r[0]))

    def _fetch_models(self):
        d = self._draft()
        if not d["base_url"]:
            return self._say("Preencha a URL base.", False)
        key = self._key_for(d)
        self._say("Buscando modelos...")

        def work():
            try:
                return llm.list_models(d["base_url"], key), None
            except Exception as e:
                return None, llm.short_error(e)

        def done(res):
            models, err = res
            if err:
                return self._say(f"Não consegui listar: {err}", False)
            self.model.configure(values=models[:400])
            self._say(f"{len(models)} modelos encontrados. Abra a lista ou digite o nome.", True)

        self._run(work, done)

    def _save(self):
        d = self._draft()
        if not d["base_url"]:
            return self._say("Preencha a URL base.", False)
        if self.clear_key.get():
            llm.set_api_key(d["base_url"], None)
        elif self.key.get().strip():
            llm.set_api_key(d["base_url"], self.key.get().strip())
        self.p.update(d)
        self.on_save()
        self.destroy()
