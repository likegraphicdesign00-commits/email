import csv
import json
import random
import re
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from cleaner import CleanResult, clean_email_list
from db import CampaignDB
from mailer import SmtpConfig, send_single_email, test_smtp_connection

IS_MAC = sys.platform == "darwin"

if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    if IS_MAC:
        APP_DIR = Path.home() / "Library" / "Application Support" / "VideoRemixPool_Mailer"
        APP_DIR.mkdir(parents=True, exist_ok=True)
    else:
        APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent
    BUNDLE_DIR = APP_DIR

CONFIG_FILE = APP_DIR / "config.json"
DB_FILE = APP_DIR / "campanas.db"
ICON_PNG = BUNDLE_DIR / "icon.png"
ICON_ICO = BUNDLE_DIR / "icon.ico"

UI_FONT = "Helvetica Neue" if IS_MAC else "Segoe UI"
MONO_FONT = "Menlo" if IS_MAC else "Consolas"

IONOS_PRESETS = {
    "Cuenta nueva (0–7 días) — ~45/hora (pausa natural 65–95s)": 80,
    "Cuenta 8–14 días — ~90/hora (pausa natural 30–50s)": 40,
    "Cuenta 15–30 días — ~360/hora (pausa natural 8–12s)": 10,
    "Cuenta +30 días — ~450/hora (pausa natural 6–10s)": 8,
}

SAMPLE_DIRECT_TEXT = """Hola,

Te escribo desde VideoRemixPool para avisarte que ya subimos los nuevos video remixes de esta semana en Full HD y sin marcas de agua.

Puedes revisar el catálogo aquí: https://videoremixpool.com

Si tienes alguna consulta o buscas algún tema específico, solo respóndeme este correo.

Un saludo,
VideoRemixPool"""

SAMPLE_MINIMAL_HTML = """<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#1A1A1A;line-height:1.6;">
  <p>Hola,</p>
  <p>Te escribo desde VideoRemixPool para avisarte que ya subimos los nuevos video remixes de esta semana en Full HD y sin marcas de agua.</p>
  <p>Puedes revisar el catálogo aquí: <a href="https://videoremixpool.com">videoremixpool.com</a></p>
  <p>Si tienes alguna consulta o buscas algún tema específico, solo respóndeme este correo.</p>
  <p>Un saludo,<br>VideoRemixPool</p>
</div>"""

SPAM_TRIGGERS = [
    "gratis", "free", "oferta", "descuento", "promo", "promoción",
    "urgente", "haz clic aquí", "compra ahora", "100%", "$$$", "gana dinero",
]


def _check_spam_signals(subject: str, body: str) -> list[str]:
    warnings = []
    combined = f"{subject} {body}".lower()
    found = [w for w in SPAM_TRIGGERS if w in combined]
    if found:
        warnings.append(f"Palabras que suelen activar Promociones/Spam: {', '.join(found[:5])}")
    if subject.isupper() and len(subject) > 5:
        warnings.append("El asunto está todo en MAYÚSCULAS.")
    if "!" in subject or body.count("!") > 2:
        warnings.append("Demasiados signos de exclamación (!).")
    links = len(re.findall(r"https?://", body))
    if links > 2:
        warnings.append(f"Contiene {links} enlaces (lo ideal para Bandeja Principal es máximo 1 o 2).")
    return warnings


class EmailMarketingApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("VideoRemixPool — Limpiador y Envío Email Marketing (IONOS)")
        self.root.geometry("980x740")
        self.root.minsize(860, 650)
        self.root.configure(bg="#F4F6F9")

        if ICON_PNG.exists():
            try:
                self._icon_img = tk.PhotoImage(file=str(ICON_PNG))
                self.root.iconphoto(True, self._icon_img)
            except Exception:
                pass
        elif not IS_MAC and ICON_ICO.exists():
            try:
                self.root.iconbitmap(str(ICON_ICO))
            except Exception:
                pass

        self.db = CampaignDB(str(DB_FILE))
        self.last_clean: CleanResult | None = None
        self.worker_thread: threading.Thread | None = None
        self.stop_event = threading.Event()

        self._setup_styles()
        self._build_ui()
        self._load_config()
        self._refresh_stats()

    def _setup_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#F4F6F9")
        style.configure("Card.TFrame", background="#FFFFFF")
        style.configure("TLabel", background="#F4F6F9", foreground="#1A1A1A", font=(UI_FONT, 10))
        style.configure("Card.TLabel", background="#FFFFFF", foreground="#1A1A1A", font=(UI_FONT, 10))
        style.configure("Header.TLabel", background="#050C1F", foreground="#FFFFFF", font=(UI_FONT, 14, "bold"))
        style.configure("Primary.TButton", font=(UI_FONT, 10, "bold"), padding=8)
        style.configure("TNotebook", background="#F4F6F9")
        style.configure("TNotebook.Tab", font=(UI_FONT, 10, "bold"), padding=(14, 7))

    def _build_ui(self) -> None:
        header = tk.Frame(self.root, bg="#050C1F", height=54)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header,
            text="VIDEOREMIXPOOL  |  EMAIL MARKETING IONOS",
            bg="#050C1F",
            fg="#FFFFFF",
            font=(UI_FONT, 13, "bold"),
        ).pack(side="left", padx=18, pady=12)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=12)

        self.tab_clean = ttk.Frame(self.notebook)
        self.tab_send = ttk.Frame(self.notebook)
        self.tab_smtp = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_clean, text="1. Limpiar y Ordenar Lista")
        self.notebook.add(self.tab_send, text="2. Redactar y Enviar")
        self.notebook.add(self.tab_smtp, text="3. Configuración IONOS")

        self._build_clean_tab()
        self._build_send_tab()
        self._build_smtp_tab()

    # ---------------- TAB 1: LIMPIAR ----------------
    def _build_clean_tab(self) -> None:
        top_btns = ttk.Frame(self.tab_clean)
        top_btns.pack(fill="x", padx=10, pady=(10, 6))

        ttk.Button(top_btns, text="Cargar archivo (.txt / .csv)", command=self._load_file).pack(side="left", padx=(0, 8))
        ttk.Button(
            top_btns,
            text="Limpiar, Corregir, Ordenar y Quitar Repetidos",
            style="Primary.TButton",
            command=self._run_clean,
        ).pack(side="left", padx=(0, 8))
        ttk.Button(top_btns, text="Exportar Lista Limpia (.csv)", command=self._export_clean_csv).pack(side="left", padx=(0, 8))
        ttk.Button(top_btns, text="Agregar a Cola de Envío", command=self._push_to_queue).pack(side="right")

        self.clean_stats_var = tk.StringVar(
            value="Pega miles de correos abajo o carga un archivo para limpiarlos."
        )
        tk.Label(
            self.tab_clean,
            textvariable=self.clean_stats_var,
            bg="#E8F0FE",
            fg="#050C1F",
            font=(UI_FONT, 10, "bold"),
            anchor="w",
            padx=12,
            pady=8,
        ).pack(fill="x", padx=10, pady=(0, 8))

        paned = ttk.PanedWindow(self.tab_clean, orient="horizontal")
        paned.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        left_box = ttk.Frame(paned)
        right_box = ttk.Frame(paned)
        paned.add(left_box, weight=1)
        paned.add(right_box, weight=1)

        ttk.Label(left_box, text="Correos originales (pegar aquí):").pack(anchor="w", pady=(0, 4))
        self.raw_text = scrolledtext.ScrolledText(left_box, font=(MONO_FONT, 11 if IS_MAC else 10), wrap="word")
        self.raw_text.pack(fill="both", expand=True)

        ttk.Label(right_box, text="Resultado limpio, ordenado y correcciones:").pack(anchor="w", pady=(0, 4))
        self.clean_preview = scrolledtext.ScrolledText(
            right_box, font=(MONO_FONT, 11 if IS_MAC else 10), wrap="word", state="disabled"
        )
        self.clean_preview.pack(fill="both", expand=True)

    # ---------------- TAB 2: ENVIAR ----------------
    def _build_send_tab(self) -> None:
        stats_bar = tk.Frame(self.tab_send, bg="#FFFFFF", bd=1, relief="solid")
        stats_bar.pack(fill="x", padx=10, pady=(10, 8))

        self.queue_stats_var = tk.StringVar(value="Cola: 0 pendientes | 0 enviados | 0 fallidos")
        tk.Label(
            stats_bar,
            textvariable=self.queue_stats_var,
            bg="#FFFFFF",
            fg="#0066FF",
            font=(UI_FONT, 11, "bold"),
            padx=12,
            pady=8,
        ).pack(side="left")

        ttk.Button(stats_bar, text="Reintentar fallidos", command=self._requeue_failed).pack(side="right", padx=8, pady=6)
        ttk.Button(stats_bar, text="Vaciar cola", command=self._clear_queue).pack(side="right", padx=4, pady=6)

        form = ttk.Frame(self.tab_send)
        form.pack(fill="both", expand=True, padx=10)

        row1 = ttk.Frame(form)
        row1.pack(fill="x", pady=4)
        ttk.Label(row1, text="Asunto:", width=14).pack(side="left")
        self.subject_var = tk.StringVar(value="Nuevos video remixes disponibles esta semana")
        ttk.Entry(row1, textvariable=self.subject_var).pack(side="left", fill="x", expand=True)

        row2 = ttk.Frame(form)
        row2.pack(fill="x", pady=4)
        ttk.Label(row2, text="Ritmo IONOS:", width=14).pack(side="left")
        self.rate_var = tk.StringVar(value=list(IONOS_PRESETS.keys())[0])
        ttk.Combobox(
            row2,
            textvariable=self.rate_var,
            values=list(IONOS_PRESETS.keys()),
            state="readonly",
            width=45,
        ).pack(side="left", padx=(0, 12))

        self.is_html_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row2, text="Usar HTML", variable=self.is_html_var).pack(side="left", padx=(0, 10))

        self.list_unsub_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row2,
            text="Cabecera List-Unsubscribe (puede enviar a Promociones)",
            variable=self.list_unsub_var,
        ).pack(side="left")

        row3 = ttk.Frame(form)
        row3.pack(fill="x", pady=4)
        ttk.Label(row3, text="Nota final (opc.):", width=14).pack(side="left")
        self.unsub_var = tk.StringVar(value="")
        ttk.Entry(row3, textvariable=self.unsub_var).pack(side="left", fill="x", expand=True)

        body_hdr = ttk.Frame(form)
        body_hdr.pack(fill="x", pady=(6, 2))
        ttk.Label(body_hdr, text="Contenido del correo (Texto directo recomendado para Bandeja Principal):").pack(side="left")
        ttk.Button(body_hdr, text="Plantilla HTML mínima", command=self._insert_minimal_html).pack(side="right", padx=(6, 0))
        ttk.Button(body_hdr, text="Plantilla Texto Principal", command=self._insert_direct_text).pack(side="right", padx=(6, 0))
        ttk.Button(body_hdr, text="Vista previa", command=self._preview_html).pack(side="right")

        self.body_text = scrolledtext.ScrolledText(form, height=11, font=(UI_FONT, 11 if IS_MAC else 10))
        self.body_text.pack(fill="both", expand=True)
        self.body_text.insert("1.0", SAMPLE_DIRECT_TEXT)

        ctrl = ttk.Frame(self.tab_send)
        ctrl.pack(fill="x", padx=10, pady=8)

        ttk.Button(ctrl, text="Revisar si parece Spam", command=self._run_spam_check).pack(side="left", padx=(0, 8))
        ttk.Button(ctrl, text="Enviar 1 prueba", command=self._send_test).pack(side="left", padx=(0, 8))
        self.btn_start = ttk.Button(
            ctrl, text="Iniciar / Reanudar Envío", style="Primary.TButton", command=self._start_sending
        )
        self.btn_start.pack(side="left", padx=(0, 8))
        self.btn_pause = ttk.Button(ctrl, text="Pausar", command=self._pause_sending, state="disabled")
        self.btn_pause.pack(side="left")

        ttk.Label(self.tab_send, text="Registro en vivo:").pack(anchor="w", padx=10)
        self.log_text = scrolledtext.ScrolledText(
            self.tab_send, height=8, font=(MONO_FONT, 10 if IS_MAC else 9), state="disabled"
        )
        self.log_text.pack(fill="x", padx=10, pady=(2, 10))

    # ---------------- TAB 3: CONFIGURACIÓN IONOS ----------------
    def _build_smtp_tab(self) -> None:
        card = tk.Frame(self.tab_smtp, bg="#FFFFFF", bd=1, relief="solid", padx=20, pady=18)
        card.pack(fill="x", padx=14, pady=14)

        fields = [
            ("Servidor SMTP:", "smtp_host", "smtp.ionos.com"),
            ("Puerto:", "smtp_port", "465"),
            ("Usuario / Correo:", "smtp_user", "info@videoremixpool.com"),
            ("Contraseña del buzón:", "smtp_pass", ""),
            ("Nombre remitente:", "sender_name", "VideoRemixPool"),
            ("Responder a (Reply-To):", "reply_to", "videoremixpool@gmail.com"),
        ]
        self.cfg_vars: dict[str, tk.StringVar] = {}

        for idx, (label, key, default) in enumerate(fields):
            tk.Label(card, text=label, bg="#FFFFFF", fg="#1A1A1A", font=(UI_FONT, 10, "bold")).grid(
                row=idx, column=0, sticky="w", pady=6, padx=(0, 14)
            )
            var = tk.StringVar(value=default)
            self.cfg_vars[key] = var
            show_char = "*" if key == "smtp_pass" else ""
            ttk.Entry(card, textvariable=var, width=44, show=show_char).grid(row=idx, column=1, sticky="w", pady=6)

        self.use_ssl_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(card, text="Usar SSL/TLS directo (recomendado para puerto 465)", variable=self.use_ssl_var).grid(
            row=len(fields), column=1, sticky="w", pady=6
        )

        btns = tk.Frame(card, bg="#FFFFFF")
        btns.grid(row=len(fields) + 1, column=1, sticky="w", pady=(10, 0))
        ttk.Button(btns, text="Guardar Configuración", style="Primary.TButton", command=self._save_config).pack(
            side="left", padx=(0, 10)
        )
        ttk.Button(btns, text="Probar Conexión IONOS", command=self._test_smtp).pack(side="left")

    # ---------------- LÓGICA ----------------
    def _insert_direct_text(self) -> None:
        self.body_text.delete("1.0", "end")
        self.body_text.insert("1.0", SAMPLE_DIRECT_TEXT)
        self.is_html_var.set(False)
        self.list_unsub_var.set(False)

    def _insert_minimal_html(self) -> None:
        self.body_text.delete("1.0", "end")
        self.body_text.insert("1.0", SAMPLE_MINIMAL_HTML)
        self.is_html_var.set(True)

    def _preview_html(self) -> None:
        content = self.body_text.get("1.0", "end").strip()
        if not content:
            messagebox.showwarning("Vacío", "Escribe o carga una plantilla primero.")
            return
        if not self.is_html_var.get():
            content = f"<pre style='font-family:Arial,sans-serif;white-space:pre-wrap;font-size:14px;'>{content}</pre>"
        tmp = Path(tempfile.gettempdir()) / "videoremixpool_preview.html"
        tmp.write_text(content, encoding="utf-8")
        webbrowser.open(tmp.as_uri())

    def _run_spam_check(self) -> None:
        subject = self.subject_var.get().strip()
        body = self.body_text.get("1.0", "end").strip()
        warnings = _check_spam_signals(subject, body)
        if self.is_html_var.get():
            warnings.append("Tienes marcado 'Usar HTML'. En texto plano es más probable caer en Bandeja Principal.")
        if self.list_unsub_var.get():
            warnings.append("Tienes marcada 'Cabecera List-Unsubscribe', lo que suele enviar a Promociones.")
        if not warnings:
            messagebox.showinfo("Limpio", "Tu correo luce natural y sin señales obvias de Spam o Promociones.")
        else:
            messagebox.showwarning("Sugerencias anti-Spam", "\n\n• " + "\n• ".join(warnings))

    def _get_smtp_config(self) -> SmtpConfig:
        try:
            port = int(self.cfg_vars["smtp_port"].get().strip())
        except ValueError:
            port = 465
        return SmtpConfig(
            host=self.cfg_vars["smtp_host"].get().strip(),
            port=port,
            use_ssl=self.use_ssl_var.get(),
            username=self.cfg_vars["smtp_user"].get().strip(),
            password=self.cfg_vars["smtp_pass"].get(),
            sender_name=self.cfg_vars["sender_name"].get().strip(),
            reply_to=self.cfg_vars["reply_to"].get().strip(),
        )

    def _save_config(self) -> None:
        data = {k: v.get() for k, v in self.cfg_vars.items()}
        data["use_ssl"] = self.use_ssl_var.get()
        CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        messagebox.showinfo("Guardado", f"Configuración guardada en:\n{CONFIG_FILE}")

    def _load_config(self) -> None:
        if not CONFIG_FILE.exists():
            return
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            for k, var in self.cfg_vars.items():
                if k in data:
                    var.set(str(data[k]))
            if "use_ssl" in data:
                self.use_ssl_var.set(bool(data["use_ssl"]))
        except Exception:
            pass

    def _test_smtp(self) -> None:
        cfg = self._get_smtp_config()
        if not cfg.password:
            messagebox.showwarning("Falta contraseña", "Escribe la contraseña de tu buzón Mail Basic en IONOS.")
            return
        try:
            test_smtp_connection(cfg)
            messagebox.showinfo("Conexión exitosa", f"Conectado correctamente a {cfg.host} como {cfg.username}.")
        except Exception as exc:
            messagebox.showerror("Error de conexión", f"No se pudo conectar:\n{exc}")

    def _load_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Selecciona tu archivo de correos",
            filetypes=[("Archivos de texto o CSV", "*.txt *.csv"), ("Todos", "*.*")],
        )
        if not path:
            return
        content = Path(path).read_text(encoding="utf-8", errors="ignore")
        self.raw_text.delete("1.0", "end")
        self.raw_text.insert("1.0", content)

    def _run_clean(self) -> None:
        raw = self.raw_text.get("1.0", "end")
        res = clean_email_list(raw)
        self.last_clean = res
        self.clean_stats_var.set(
            f"Leídos: {res.total_raw}  |  Únicos válidos (A–Z): {res.valid_unique}  |  "
            f"Repetidos quitados: {res.duplicates_removed}  |  Extensiones corregidas: {res.corrected_count}  |  "
            f"Inválidos: {res.invalid_count}"
        )

        lines = []
        if res.corrected_items:
            lines.append("=== EXTENSIONES / DOMINIOS CORREGIDOS ===")
            for old, new in res.corrected_items[:200]:
                lines.append(f"  {old}  ->  {new}")
            if len(res.corrected_items) > 200:
                lines.append(f"  ... y {len(res.corrected_items) - 200} más")
            lines.append("")

        lines.append("=== LISTA FINAL ORDENADA (A–Z) ===")
        lines.extend(res.emails)

        self.clean_preview.configure(state="normal")
        self.clean_preview.delete("1.0", "end")
        self.clean_preview.insert("1.0", "\n".join(lines))
        self.clean_preview.configure(state="disabled")

    def _export_clean_csv(self) -> None:
        if not self.last_clean or not self.last_clean.emails:
            messagebox.showwarning("Sin datos", "Primero limpia una lista de correos.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV", "*.csv"), ("Texto", "*.txt")],
            initialfile="emails_limpios.csv",
        )
        if not path:
            return
        if path.lower().endswith(".csv"):
            with open(path, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["email"])
                for email in self.last_clean.emails:
                    writer.writerow([email])
        else:
            Path(path).write_text("\n".join(self.last_clean.emails), encoding="utf-8")
        messagebox.showinfo("Exportado", f"Se guardaron {len(self.last_clean.emails)} correos en:\n{path}")

    def _push_to_queue(self) -> None:
        if not self.last_clean or not self.last_clean.emails:
            messagebox.showwarning("Sin datos", "Primero haz clic en 'Limpiar, Corregir, Ordenar y Quitar Repetidos'.")
            return
        added, skipped = self.db.add_emails(self.last_clean.emails)
        self._refresh_stats()
        messagebox.showinfo(
            "Cola actualizada",
            f"Agregados a la cola: {added}\nYa estaban en la base de datos: {skipped}",
        )
        self.notebook.select(self.tab_send)

    def _refresh_stats(self) -> None:
        s = self.db.get_stats()
        self.queue_stats_var.set(
            f"Cola: {s['pending']} pendientes  |  {s['sent']} enviados  |  {s['failed']} fallidos  |  Total: {s['total']}"
        )

    def _requeue_failed(self) -> None:
        count = self.db.requeue_failed()
        self._refresh_stats()
        messagebox.showinfo("Listo", f"Se volvieron a poner en cola {count} correos fallidos.")

    def _clear_queue(self) -> None:
        if messagebox.askyesno("Confirmar", "¿Seguro que deseas vaciar toda la cola de correos?"):
            self.db.clear_queue()
            self._refresh_stats()

    def _append_log(self, msg: str) -> None:
        def _write() -> None:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        self.root.after(0, _write)

    def _send_test(self) -> None:
        cfg = self._get_smtp_config()
        if not cfg.password:
            messagebox.showwarning("Falta contraseña", "Configura tu contraseña de IONOS en la pestaña 3.")
            return
        subject = self.subject_var.get().strip()
        body = self.body_text.get("1.0", "end").strip()
        if not subject or not body:
            messagebox.showwarning("Faltan datos", "Escribe el asunto y el contenido del correo.")
            return
        target = cfg.reply_to or cfg.username
        try:
            send_single_email(
                cfg,
                target,
                subject,
                body,
                is_html=self.is_html_var.get(),
                unsubscribe_note=self.unsub_var.get(),
                include_list_unsubscribe=self.list_unsub_var.get(),
            )
            messagebox.showinfo("Prueba enviada", f"Se envió un correo de prueba a {target}.")
        except Exception as exc:
            messagebox.showerror("Error", f"No se pudo enviar la prueba:\n{exc}")

    def _start_sending(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            return
        cfg = self._get_smtp_config()
        if not cfg.password:
            messagebox.showwarning("Falta contraseña", "Configura tu contraseña de IONOS en la pestaña 3.")
            return
        subject = self.subject_var.get().strip()
        body = self.body_text.get("1.0", "end").strip()
        if not subject or not body:
            messagebox.showwarning("Faltan datos", "Escribe el asunto y el contenido del correo.")
            return

        base_delay = IONOS_PRESETS.get(self.rate_var.get(), 80)
        is_html = self.is_html_var.get()
        unsub = self.unsub_var.get()
        include_unsub_hdr = self.list_unsub_var.get()

        self.stop_event.clear()
        self.btn_start.configure(state="disabled")
        self.btn_pause.configure(state="normal")

        def worker() -> None:
            self._append_log(f"Iniciando envío (ritmo base ~{base_delay}s con variación natural)...")
            while not self.stop_event.is_set():
                next_email = self.db.get_next_pending()
                if not next_email:
                    self._append_log("Cola completada: no quedan correos pendientes.")
                    break

                sent_ok = False
                last_err = ""
                for attempt in range(2):
                    try:
                        send_single_email(
                            cfg,
                            next_email,
                            subject,
                            body,
                            is_html=is_html,
                            unsubscribe_note=unsub,
                            include_list_unsubscribe=include_unsub_hdr,
                        )
                        sent_ok = True
                        break
                    except Exception as exc:
                        last_err = str(exc)
                        if "450" in last_err or "limit exceeded" in last_err.lower() or "535" in last_err:
                            break
                        if attempt == 0 and not self.stop_event.is_set():
                            time.sleep(10)

                if sent_ok:
                    self.db.mark_sent(next_email)
                    self._append_log(f"[OK] Enviado a {next_email}")
                else:
                    self.db.mark_failed(next_email, last_err)
                    self._append_log(f"[ERROR] {next_email}: {last_err}")
                    if "450" in last_err or "limit exceeded" in last_err.lower():
                        self._append_log("Límite por hora de IONOS alcanzado. Pausando automáticamente.")
                        break

                self.root.after(0, self._refresh_stats)

                jitter = random.randint(max(2, int(base_delay * 0.8)), int(base_delay * 1.25))
                for _ in range(jitter):
                    if self.stop_event.is_set():
                        break
                    time.sleep(1)

            self.root.after(0, self._on_worker_finished)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def _pause_sending(self) -> None:
        self.stop_event.set()
        self._append_log("Pausando envío tras finalizar el correo actual...")

    def _on_worker_finished(self) -> None:
        self.btn_start.configure(state="normal")
        self.btn_pause.configure(state="disabled")
        self._refresh_stats()


if __name__ == "__main__":
    root = tk.Tk()
    app = EmailMarketingApp(root)
    root.mainloop()
