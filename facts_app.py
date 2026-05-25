"""
facts_app.py
=============
YT Shorts — Educational & Historical Documentary Editor
-------------------------------------------------------
A clean, formal tool for producing documentary-style educational Shorts.
Completely separate from the rant editor. Same VideoBuilder pipeline underneath.

Run:
    python facts_app.py
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import threading
import os

from facts_script_generator import generate_facts_script, parse_facts_script
from video_builder import build_video, SubtitleStyle
from asset_manager import AssetManager


class FactsApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("YT Shorts — Educational Documentary Editor")
        self.geometry("980x840")
        self.configure(bg="#13131a")
        self.resizable(True, True)

        self.assets = AssetManager()
        self.parsed_script = None

        self._build_styles()
        self._build_ui()

    # ------------------------------------------------------------------ styles
    def _build_styles(self):
        style = ttk.Style(self)
        style.theme_use("clam")

        BG   = "#13131a"
        CARD = "#1a1a24"
        ACC  = "#c9a96e"   # warm parchment gold

        style.configure("TNotebook",         background=BG, borderwidth=0)
        style.configure("TNotebook.Tab",     background=CARD, foreground="#666",
                        padding=[16, 9],     font=("Segoe UI", 10))
        style.map("TNotebook.Tab",
                  background=[("selected", "#22222f")],
                  foreground=[("selected", ACC)])
        style.configure("TFrame",            background=BG)
        style.configure("TLabelframe",       background=BG, foreground="#444",
                        bordercolor="#282836")
        style.configure("TLabelframe.Label", background=BG, foreground="#555",
                        font=("Segoe UI", 9))
        style.configure("TScrollbar",        background=CARD,
                        troughcolor=BG, arrowcolor="#3a3a4a")
        style.configure("Treeview",          background="#111118",
                        foreground="#c0c0cc", fieldbackground="#111118", rowheight=26)
        style.configure("Treeview.Heading",  background=CARD, foreground="#666",
                        font=("Segoe UI", 9))
        style.map("Treeview", background=[("selected", "#2a2a40")])

    # ------------------------------------------------------------------ top UI
    def _build_ui(self):
        bar = tk.Frame(self, bg="#13131a", pady=16)
        bar.pack(fill="x", padx=24)

        tk.Label(bar, text="Educational Documentary Editor",
                 font=("Georgia", 15, "bold"),
                 bg="#13131a", fg="#c9a96e").pack(side="left")
        tk.Label(bar, text="  ·  YouTube Shorts",
                 font=("Segoe UI", 10),
                 bg="#13131a", fg="#3a3a4a").pack(side="left", pady=(4, 0))

        sep = tk.Frame(self, bg="#1e1e2a", height=1)
        sep.pack(fill="x", padx=0)

        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=14, pady=(8, 12))

        self.tab_script = ttk.Frame(nb)
        self.tab_assets = ttk.Frame(nb)
        self.tab_build  = ttk.Frame(nb)

        nb.add(self.tab_script, text="   Script   ")
        nb.add(self.tab_assets, text="   Assets   ")
        nb.add(self.tab_build,  text="   Build    ")

        self._build_script_tab()
        self._build_assets_tab()
        self._build_build_tab()

    # ==================================================================
    # TAB 1 — SCRIPT
    # ==================================================================
    def _build_script_tab(self):
        f = self.tab_script

        # API key
        row = tk.Frame(f, bg="#13131a")
        row.pack(fill="x", padx=18, pady=(14, 6))
        tk.Label(row, text="Groq API Key", bg="#13131a", fg="#555",
                 font=("Segoe UI", 9)).pack(side="left")
        self.api_key_var = tk.StringVar(value=os.environ.get("GROQ_API_KEY", ""))
        tk.Entry(row, textvariable=self.api_key_var, show="*", width=52,
                 bg="#1a1a24", fg="#bbb", insertbackground="#bbb",
                 relief="flat", font=("Segoe UI", 9)).pack(
                 side="left", padx=(10, 0), ipady=5, ipadx=5)

        # Topic
        self._label(f, "Subject")
        self.topic_var = tk.StringVar()
        self._entry(f, self.topic_var,
                    placeholder="e.g.  The shortest war in history  ·  "
                                "How the Roman Empire fell  ·  "
                                "The man who accidentally stopped World War III")

        # Research notes
        self._label(f, "Research Notes  —  key facts, dates, names, quotes  (optional but recommended)")
        self.context_text = self._textarea(f, height=5)

        # Narration style
        self._label(f, "Narration Style")
        style_row = tk.Frame(f, bg="#13131a")
        style_row.pack(fill="x", padx=18, pady=6)
        self.style_var = tk.StringVar(value="documentary")

        styles = [
            ("documentary",  "Documentary  —  calm, authoritative narrator"),
            ("storytelling", "Storytelling  —  narrative arc, character-driven"),
            ("journalistic", "Journalistic  —  factual, structured, objective"),
            ("engaging",     "Engaging  —  curious educator, rhetorical questions"),
        ]
        for i, (val, label) in enumerate(styles):
            tk.Radiobutton(style_row, text=label,
                           variable=self.style_var, value=val,
                           bg="#13131a", fg="#888",
                           selectcolor="#22222f",
                           activebackground="#13131a",
                           activeforeground="#c9a96e",
                           font=("Segoe UI", 9)).grid(
                           row=i // 2, column=i % 2,
                           sticky="w", padx=12, pady=3)

        # Sound effects
        self._label(f, "Sound Effects")
        sfx_frame = tk.Frame(f, bg="#13131a")
        sfx_frame.pack(fill="x", padx=18, pady=4)
        self.sfx_vars: dict[str, tk.BooleanVar] = {}
        sfx_list = [
            ("transition",      True),
            ("dramatic sting",  True),
            ("soft whoosh",     True),
            ("record scratch",  False),
            ("crowd ooh",       False),
            ("sad trombone",    False),
        ]
        for i, (name, default) in enumerate(sfx_list):
            v = tk.BooleanVar(value=default)
            self.sfx_vars[name] = v
            tk.Checkbutton(sfx_frame, text=name, variable=v,
                           bg="#13131a", fg="#888",
                           selectcolor="#22222f",
                           activebackground="#13131a",
                           activeforeground="#c9a96e",
                           font=("Segoe UI", 9)).grid(
                           row=i // 4, column=i % 4,
                           sticky="w", padx=12, pady=2)

        # Generate
        btn_row = tk.Frame(f, bg="#13131a")
        btn_row.pack(fill="x", padx=18, pady=10)
        self.gen_btn = self._button(btn_row, "Generate Script", self._on_generate)
        self.gen_btn.pack(side="left")
        self.gen_status = tk.Label(btn_row, text="", bg="#13131a", fg="#444",
                                   font=("Segoe UI", 9))
        self.gen_status.pack(side="left", padx=14)

        # Output
        self._label(f, "Script  —  editable  ·  image cues in gold  ·  sound effects in green  ·  pauses in blue")
        self.script_out = scrolledtext.ScrolledText(
            f, height=13,
            bg="#0f0f17", fg="#d0d0dc",
            insertbackground="#d0d0dc",
            font=("Consolas", 9),
            relief="flat", wrap="word",
            padx=10, pady=10)
        self.script_out.pack(fill="both", expand=True, padx=18, pady=(0, 8))

        self.script_out.tag_config("img_tag",   foreground="#c9a96e")
        self.script_out.tag_config("sfx_tag",   foreground="#6aab7e")
        self.script_out.tag_config("pause_tag", foreground="#7090c8")

        act_row = tk.Frame(f, bg="#13131a")
        act_row.pack(fill="x", padx=18, pady=(0, 14))
        self._button(act_row, "Parse Script  →  Assets",
                     self._on_parse).pack(side="left")
        self._button(act_row, "Paste from Clipboard",
                     self._on_paste).pack(side="left", padx=8)

    # ==================================================================
    # TAB 2 — ASSETS
    # ==================================================================
    def _build_assets_tab(self):
        f = self.tab_assets

        tk.Label(f,
                 text="Assign a media file to each image cue detected in the script.\n"
                      "For historical content: archive photographs, period maps, portraits, "
                      "illustrations, and primary source documents work best.",
                 bg="#13131a", fg="#555",
                 font=("Segoe UI", 9),
                 justify="left", wraplength=900).pack(fill="x", padx=18, pady=(14, 8))

        # Scene cue assignments
        lf = ttk.LabelFrame(f, text="  Scene Cues")
        lf.pack(fill="both", expand=True, padx=18, pady=6)

        cols = ("Cue", "Description", "Type", "File", "Status")
        self.asset_tree = ttk.Treeview(lf, columns=cols, show="headings", height=10)
        for c, w in zip(cols, [80, 280, 65, 380, 70]):
            self.asset_tree.heading(c, text=c)
            self.asset_tree.column(c, width=w, anchor="w")
        self.asset_tree.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.asset_tree.yview)
        sb.pack(side="right", fill="y")
        self.asset_tree.configure(yscrollcommand=sb.set)
        self.asset_tree.bind("<Double-1>", self._on_asset_dblclick)
        tk.Label(lf, text="Double-click a row to assign a file",
                 bg="#13131a", fg="#2e2e3a", font=("Segoe UI", 8)).pack(side="bottom")

        # Background footage
        bg_lf = ttk.LabelFrame(f, text="  Background Footage")
        bg_lf.pack(fill="x", padx=18, pady=6)
        bg_row = tk.Frame(bg_lf, bg="#13131a")
        bg_row.pack(fill="x", padx=10, pady=8)
        self.bg_path_var = tk.StringVar(value="No file selected")
        tk.Label(bg_row, textvariable=self.bg_path_var,
                 bg="#13131a", fg="#666",
                 font=("Segoe UI", 9), width=66, anchor="w").pack(side="left")
        self._button(bg_row, "Browse", self._on_browse_bg).pack(side="left", padx=8)
        tk.Label(bg_lf,
                 text="Recommended: slow-panning parchment, subtle animated map, "
                      "cinematic black or dark gradient loop. Trimmed to match voiceover length.",
                 bg="#13131a", fg="#3a3a4a",
                 font=("Segoe UI", 8)).pack(padx=10, pady=(0, 8))

        # SFX files
        sfx_lf = ttk.LabelFrame(f, text="  Sound Effect Files")
        sfx_lf.pack(fill="x", padx=18, pady=6)
        self.sfx_tree = ttk.Treeview(sfx_lf,
                                     columns=("Effect", "File"),
                                     show="headings", height=4)
        self.sfx_tree.heading("Effect", text="Effect Name")
        self.sfx_tree.heading("File",   text="File Path")
        self.sfx_tree.column("Effect",  width=200)
        self.sfx_tree.column("File",    width=600)
        self.sfx_tree.pack(side="left", fill="both", expand=True)
        sb2 = ttk.Scrollbar(sfx_lf, orient="vertical", command=self.sfx_tree.yview)
        sb2.pack(side="right", fill="y")
        self.sfx_tree.configure(yscrollcommand=sb2.set)
        self.sfx_tree.bind("<Double-1>", self._on_sfx_dblclick)

        sfx_btn = tk.Frame(f, bg="#13131a")
        sfx_btn.pack(fill="x", padx=18, pady=4)
        self._button(sfx_btn, "+ Add Sound Effect", self._on_add_sfx).pack(side="left")
        tk.Label(sfx_btn,
                 text="Name must match the tag in the script exactly  (e.g.  dramatic sting)",
                 bg="#13131a", fg="#3a3a4a",
                 font=("Segoe UI", 8)).pack(side="left", padx=12)

    # ==================================================================
    # TAB 3 — BUILD
    # ==================================================================
    def _build_build_tab(self):
        f = self.tab_build

        # Voiceover
        vo_lf = ttk.LabelFrame(f, text="  Voiceover")
        vo_lf.pack(fill="x", padx=18, pady=(16, 6))

        tk.Label(vo_lf,
                 text="Provide a pre-recorded voiceover file (MP3 or WAV) from ElevenLabs, "
                      "Murf, Voicebox, or any TTS tool.\n"
                      "The background footage is trimmed automatically to match. "
                      "Leave blank to use the built-in pyttsx3 fallback (for testing only).",
                 bg="#13131a", fg="#555",
                 font=("Segoe UI", 9),
                 justify="left").pack(fill="x", padx=12, pady=(10, 6))

        vo_row = tk.Frame(vo_lf, bg="#13131a")
        vo_row.pack(fill="x", padx=12, pady=(0, 10))
        self.vo_path_var = tk.StringVar(value="")
        tk.Label(vo_row, text="File:", bg="#13131a", fg="#666",
                 font=("Segoe UI", 9)).pack(side="left")
        tk.Label(vo_row, textvariable=self.vo_path_var,
                 bg="#13131a", fg="#999",
                 font=("Segoe UI", 9), width=54, anchor="w").pack(side="left", padx=8)
        self._button(vo_row, "Browse", self._on_browse_vo).pack(side="left")
        self._button(vo_row, "Clear",
                     lambda: self.vo_path_var.set("")).pack(side="left", padx=4)

        speed_row = tk.Frame(vo_lf, bg="#13131a")
        speed_row.pack(fill="x", padx=12, pady=(0, 12))
        tk.Label(speed_row, text="Playback speed:", bg="#13131a", fg="#666",
                 font=("Segoe UI", 9)).pack(side="left")
        self.vo_speed_var = tk.DoubleVar(value=1.0)
        tk.Scale(speed_row, variable=self.vo_speed_var,
                 from_=0.5, to=2.0, resolution=0.05,
                 orient="horizontal", length=200,
                 bg="#13131a", fg="#888", troughcolor="#1a1a24",
                 highlightthickness=0,
                 font=("Segoe UI", 8)).pack(side="left", padx=(4, 6))
        self.speed_lbl = tk.Label(speed_row, text="1.00×",
                                  bg="#13131a", fg="#c9a96e",
                                  font=("Segoe UI", 9, "bold"), width=6)
        self.speed_lbl.pack(side="left")
        def _upd(*_):
            self.speed_lbl.config(text=f"{self.vo_speed_var.get():.2f}×")
        self.vo_speed_var.trace_add("write", _upd)
        for lbl, val in [("1.0×", 1.0), ("1.1×", 1.1), ("1.25×", 1.25), ("1.5×", 1.5)]:
            tk.Button(speed_row, text=lbl,
                      command=lambda v=val: self.vo_speed_var.set(v),
                      bg="#1a1a24", fg="#888", relief="flat",
                      cursor="hand2", padx=6, pady=2,
                      font=("Segoe UI", 8)).pack(side="left", padx=2)

        # Output
        out_lf = ttk.LabelFrame(f, text="  Output")
        out_lf.pack(fill="x", padx=18, pady=6)
        out_row = tk.Frame(out_lf, bg="#13131a")
        out_row.pack(fill="x", padx=12, pady=10)
        tk.Label(out_row, text="Save to:", bg="#13131a", fg="#666",
                 font=("Segoe UI", 9)).pack(side="left")
        self.out_path_var = tk.StringVar(
            value=os.path.expanduser("~/Desktop/documentary_short.mp4"))
        tk.Entry(out_row, textvariable=self.out_path_var, width=50,
                 bg="#1a1a24", fg="#ccc", insertbackground="#ccc",
                 relief="flat", font=("Segoe UI", 9)).pack(
                 side="left", padx=8, ipady=5, ipadx=5)
        self._button(out_row, "Browse", self._on_browse_out).pack(side="left")

        res_row = tk.Frame(out_lf, bg="#13131a")
        res_row.pack(fill="x", padx=12, pady=(0, 10))
        tk.Label(res_row, text="Resolution:", bg="#13131a", fg="#666",
                 font=("Segoe UI", 9)).pack(side="left")
        self.res_var = tk.StringVar(value="1080x1920")
        for r in ["1080x1920", "720x1280", "576x1024"]:
            tk.Radiobutton(res_row, text=r, variable=self.res_var, value=r,
                           bg="#13131a", fg="#888",
                           selectcolor="#22222f",
                           activebackground="#13131a",
                           activeforeground="#c9a96e",
                           font=("Segoe UI", 9)).pack(side="left", padx=10)

        # Subtitle style
        sub_lf = ttk.LabelFrame(f, text="  Subtitle Style")
        sub_lf.pack(fill="x", padx=18, pady=6)

        def _color_btn(parent, var, label):
            def pick():
                from tkinter.colorchooser import askcolor
                r = askcolor(color=var.get(), title=f"Pick {label}")
                if r and r[1]:
                    var.set(r[1])
                    btn.config(bg=r[1])
            btn = tk.Button(parent, text=label, bg=var.get(), fg="#fff",
                            relief="flat", cursor="hand2",
                            padx=8, pady=4, font=("Segoe UI", 9), command=pick)
            return btn

        r1 = tk.Frame(sub_lf, bg="#13131a")
        r1.pack(fill="x", padx=12, pady=(10, 4))
        self.sub_font_color    = tk.StringVar(value="#FFFFFF")
        self.sub_outline_color = tk.StringVar(value="#000000")
        self.sub_bg_color      = tk.StringVar(value="#000000")
        for lbl, var in [("Text", self.sub_font_color),
                         ("Outline", self.sub_outline_color),
                         ("Background", self.sub_bg_color)]:
            tk.Label(r1, text=f"{lbl}:", bg="#13131a", fg="#666",
                     font=("Segoe UI", 9)).pack(side="left")
            _color_btn(r1, var, "  ●  ").pack(side="left", padx=(4, 14))

        r2 = tk.Frame(sub_lf, bg="#13131a")
        r2.pack(fill="x", padx=12, pady=(0, 10))

        self.sub_outline_w   = tk.IntVar(value=3)
        self.sub_bg_opacity  = tk.DoubleVar(value=0.40)
        self.sub_font_size   = tk.IntVar(value=46)
        self.sub_vpos        = tk.DoubleVar(value=0.20)
        self.sub_words_chunk = tk.IntVar(value=6)

        def _spin(p, var, lo, hi, lbl):
            tk.Label(p, text=lbl, bg="#13131a", fg="#666",
                     font=("Segoe UI", 9)).pack(side="left")
            tk.Spinbox(p, from_=lo, to=hi, textvariable=var, width=4,
                       bg="#1a1a24", fg="#ccc", buttonbackground="#22222f",
                       relief="flat", font=("Segoe UI", 9)).pack(
                       side="left", padx=(4, 14), ipady=3)

        def _scl(p, var, lo, hi, res, ln, lbl):
            tk.Label(p, text=lbl, bg="#13131a", fg="#666",
                     font=("Segoe UI", 9)).pack(side="left")
            tk.Scale(p, variable=var, from_=lo, to=hi, resolution=res,
                     orient="horizontal", length=ln,
                     bg="#13131a", fg="#888", troughcolor="#1a1a24",
                     highlightthickness=0,
                     font=("Segoe UI", 8)).pack(side="left", padx=(4, 14))

        _spin(r2, self.sub_outline_w,   0, 10,  "Outline:")
        _scl( r2, self.sub_bg_opacity,  0,  1, 0.05, 100, "BG opacity:")
        _spin(r2, self.sub_font_size,  20, 120, "Font size:")
        _scl( r2, self.sub_vpos,        0,  1, 0.01, 100, "Vertical pos:")

        r3 = tk.Frame(sub_lf, bg="#13131a")
        r3.pack(fill="x", padx=12, pady=(0, 12))
        _spin(r3, self.sub_words_chunk, 1, 15, "Words per card:")
        tk.Label(r3,
                 text="Higher values suit the slower pacing of documentary narration.",
                 bg="#13131a", fg="#3a3a4a",
                 font=("Segoe UI", 8)).pack(side="left")

        # Build
        build_row = tk.Frame(f, bg="#13131a")
        build_row.pack(fill="x", padx=18, pady=14)
        self.build_btn = self._button(build_row, "Build Video",
                                      self._on_build,
                                      width=18,
                                      font=("Segoe UI", 11, "bold"))
        self.build_btn.pack(side="left")

        self.progress_var = tk.DoubleVar()
        ttk.Progressbar(f, variable=self.progress_var,
                        maximum=100, length=740).pack(padx=18, pady=4)

        self._label(f, "Build Log")
        self.build_log = scrolledtext.ScrolledText(
            f, height=10,
            bg="#0a0a10", fg="#c9a96e",
            font=("Consolas", 9),
            relief="flat", wrap="word",
            padx=10, pady=10, state="disabled")
        self.build_log.pack(fill="both", expand=True, padx=18, pady=(0, 14))

    # ==================================================================
    # HELPERS
    # ==================================================================
    def _label(self, parent, text):
        tk.Label(parent, text=text,
                 bg="#13131a", fg="#555",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(10, 2))

    def _entry(self, parent, var, placeholder=""):
        e = tk.Entry(parent, textvariable=var,
                     bg="#1a1a24", fg="#ccc",
                     insertbackground="#ccc",
                     relief="flat", font=("Segoe UI", 10))
        e.pack(fill="x", padx=18, ipady=7, ipadx=6)
        if placeholder and not var.get():
            e.insert(0, placeholder)
            e.config(fg="#3a3a4a")
            def _in(ev):
                if e.get() == placeholder:
                    e.delete(0, "end")
                    e.config(fg="#ccc")
            def _out(ev):
                if not e.get():
                    e.insert(0, placeholder)
                    e.config(fg="#3a3a4a")
            e.bind("<FocusIn>", _in)
            e.bind("<FocusOut>", _out)
        return e

    def _textarea(self, parent, height=4):
        t = tk.Text(parent, height=height,
                    bg="#1a1a24", fg="#ccc",
                    insertbackground="#ccc",
                    relief="flat", font=("Segoe UI", 10),
                    padx=10, pady=8, wrap="word")
        t.pack(fill="x", padx=18, pady=(0, 4))
        return t

    def _button(self, parent, text, cmd, width=None, font=None):
        kw = dict(
            text=text, command=cmd,
            bg="#22222f", fg="#c0c0cc",
            activebackground="#2e2e40",
            activeforeground="#c9a96e",
            relief="flat", cursor="hand2",
            padx=14, pady=7,
            font=font or ("Segoe UI", 9),
        )
        if width:
            kw["width"] = width
        return tk.Button(parent, **kw)

    def _log(self, msg: str):
        self.build_log.config(state="normal")
        self.build_log.insert("end", msg + "\n")
        self.build_log.see("end")
        self.build_log.config(state="disabled")
        self.update_idletasks()

    def _highlight(self):
        import re
        text = self.script_out.get("1.0", "end")
        for tag in ("img_tag", "sfx_tag", "pause_tag"):
            self.script_out.tag_remove(tag, "1.0", "end")
        for m in re.finditer(r'\[(Image\s*\d+[^\]]*|ListImage[^\]]*)\]', text, re.IGNORECASE):
            self.script_out.tag_add("img_tag", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(
                r'\[(transition|dramatic sting|soft whoosh|record scratch|crowd ooh|sad trombone)[^\]]*\]',
                text, re.IGNORECASE):
            self.script_out.tag_add("sfx_tag", f"1.0+{m.start()}c", f"1.0+{m.end()}c")
        for m in re.finditer(r'\[(pause|dead silence)\]', text, re.IGNORECASE):
            self.script_out.tag_add("pause_tag", f"1.0+{m.start()}c", f"1.0+{m.end()}c")

    # ==================================================================
    # EVENT HANDLERS
    # ==================================================================
    def _on_generate(self):
        placeholder = ("e.g.  The shortest war in history  ·  "
                       "How the Roman Empire fell  ·  "
                       "The man who accidentally stopped World War III")
        topic = self.topic_var.get().strip()
        if not topic or topic == placeholder:
            messagebox.showwarning("Subject required", "Please enter a subject.")
            return
        api_key = self.api_key_var.get().strip()
        if not api_key:
            messagebox.showwarning("API Key", "Please enter your Groq API key.")
            return

        sfx     = [n for n, v in self.sfx_vars.items() if v.get()]
        context = self.context_text.get("1.0", "end").strip()

        self.gen_btn.config(state="disabled", text="Generating…")
        self.gen_status.config(text="Contacting Groq…")

        def run():
            try:
                script = generate_facts_script(
                    api_key=api_key,
                    topic=topic,
                    context=context,
                    style=self.style_var.get(),
                    sfx=sfx,
                )
                self.script_out.delete("1.0", "end")
                self.script_out.insert("1.0", script)
                self._highlight()
                self.gen_status.config(text="Done")
            except Exception as ex:
                messagebox.showerror("Generation failed", str(ex))
                self.gen_status.config(text="Error")
            finally:
                self.gen_btn.config(state="normal", text="Generate Script")

        threading.Thread(target=run, daemon=True).start()

    def _on_paste(self):
        try:
            self.script_out.delete("1.0", "end")
            self.script_out.insert("1.0", self.clipboard_get())
            self._highlight()
        except Exception:
            pass

    def _on_parse(self):
        text = self.script_out.get("1.0", "end").strip()
        if not text:
            messagebox.showwarning("Empty", "Generate or paste a script first.")
            return

        self.parsed_script = parse_facts_script(text)

        for row in self.asset_tree.get_children():
            self.asset_tree.delete(row)
        for cue in self.parsed_script["cues"]:
            desc = cue.get("desc", "")
            short = desc[:50] + ("…" if len(desc) > 50 else "")
            self.asset_tree.insert("", "end",
                values=(cue["id"], short, cue["type"], "— unassigned —", ""),
                iid=cue["id"])

        for row in self.sfx_tree.get_children():
            self.sfx_tree.delete(row)
        for name in self.parsed_script["sfx_needed"]:
            existing = self.assets.sfx.get(name, "— unassigned —")
            self.sfx_tree.insert("", "end", values=(name, existing),
                                 iid=f"sfx_{name}")

        messagebox.showinfo("Parsed",
            f"{len(self.parsed_script['cues'])} image cues  ·  "
            f"{len(self.parsed_script['sfx_needed'])} sound effects\n\n"
            "Assign files in the Assets tab, then build.")

    def _on_asset_dblclick(self, _event):
        item = self.asset_tree.focus()
        if not item:
            return
        path = filedialog.askopenfilename(
            title="Select media file",
            filetypes=[
                ("Images & Video", "*.jpg *.jpeg *.png *.webp *.gif *.mp4 *.mov *.avi"),
                ("All files", "*.*"),
            ])
        if not path:
            return
        ext   = os.path.splitext(path)[1].lower()
        ftype = "video" if ext in (".mp4", ".mov", ".avi") else "image"
        vals  = self.asset_tree.item(item)["values"]
        self.asset_tree.item(item, values=(vals[0], vals[1], ftype, path, "✓"))
        self.assets.set_cue(item, path, ftype)

    def _on_sfx_dblclick(self, _event):
        item = self.sfx_tree.focus()
        if not item:
            return
        path = filedialog.askopenfilename(
            title="Select audio file",
            filetypes=[("Audio", "*.mp3 *.wav *.ogg"), ("All files", "*.*")])
        if not path:
            return
        name = self.sfx_tree.item(item)["values"][0]
        self.sfx_tree.item(item, values=(name, path))
        self.assets.set_sfx(name, path)

    def _on_add_sfx(self):
        import tkinter.simpledialog as sd
        name = sd.askstring("Add Sound Effect",
            "Enter the effect name exactly as it appears in the script\n"
            "(e.g.  dramatic sting  ·  soft whoosh  ·  transition):")
        if not name:
            return
        path = filedialog.askopenfilename(
            title="Select audio file",
            filetypes=[("Audio", "*.mp3 *.wav *.ogg"), ("All files", "*.*")])
        if not path:
            return
        iid = f"sfx_{name}"
        if self.sfx_tree.exists(iid):
            self.sfx_tree.item(iid, values=(name, path))
        else:
            self.sfx_tree.insert("", "end", values=(name, path), iid=iid)
        self.assets.set_sfx(name, path)

    def _on_browse_bg(self):
        path = filedialog.askopenfilename(
            title="Select background footage",
            filetypes=[("Video", "*.mp4 *.mov *.avi"), ("All files", "*.*")])
        if path:
            self.bg_path_var.set(path)
            self.assets.bg_video = path

    def _on_browse_vo(self):
        path = filedialog.askopenfilename(
            title="Select voiceover file",
            filetypes=[("Audio", "*.mp3 *.wav"), ("All files", "*.*")])
        if path:
            self.vo_path_var.set(path)

    def _on_browse_out(self):
        path = filedialog.asksaveasfilename(
            title="Save video as",
            defaultextension=".mp4",
            filetypes=[("MP4", "*.mp4")])
        if path:
            self.out_path_var.set(path)

    def _on_build(self):
        if not self.parsed_script:
            messagebox.showwarning("No script", "Parse a script first.")
            return
        if not self.assets.bg_video:
            messagebox.showwarning("No background", "Set a background footage file in the Assets tab.")
            return

        self.build_btn.config(state="disabled", text="Building…")
        self.progress_var.set(0)

        def run():
            try:
                vo    = self.vo_path_var.get().strip() or None
                w, h  = map(int, self.res_var.get().split("x"))
                style = SubtitleStyle(
                    font_color      = self.sub_font_color.get(),
                    outline_color   = self.sub_outline_color.get(),
                    bg_color        = self.sub_bg_color.get(),
                    outline_width   = self.sub_outline_w.get(),
                    bg_opacity      = self.sub_bg_opacity.get(),
                    font_size       = self.sub_font_size.get(),
                    vertical_pos    = self.sub_vpos.get(),
                    words_per_chunk = self.sub_words_chunk.get(),
                )
                build_video(
                    parsed_script  = self.parsed_script,
                    assets         = self.assets,
                    vo_path        = vo,
                    output_path    = self.out_path_var.get(),
                    resolution     = (w, h),
                    log_fn         = self._log,
                    progress_fn    = lambda p: self.progress_var.set(p),
                    subtitle_style = style,
                    vo_speed       = self.vo_speed_var.get(),
                )
                messagebox.showinfo("Complete", f"Saved to:\n{self.out_path_var.get()}")
            except Exception as ex:
                import traceback
                self._log(f"ERROR: {ex}")
                self._log(traceback.format_exc())
                messagebox.showerror("Build failed", str(ex))
            finally:
                self.build_btn.config(state="normal", text="Build Video")

        threading.Thread(target=run, daemon=True).start()


# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app = FactsApp()
    app.mainloop()
