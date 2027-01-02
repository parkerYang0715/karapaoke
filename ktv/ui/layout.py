"""Modern dark-themed responsive Tkinter UI for Karapaoke."""

import tkinter as tk
from tkinter import ttk

# ── Midnight Studio KTV Palette ─────────────────────────────────────────
BG_ROOT = "#0b1020"
BG_PANEL = "#131b31"
BG_INPUT = "#0f172a"
BG_HOVER = "#1e2a4a"
BG_BTN = "#1c2744"
BG_BTN_HOVER = "#26365e"
BORDER = "#243252"
TEXT_MAIN = "#f1f5f9"
TEXT_MUTED = "#94a3b8"
ACCENT = "#0284c7"
ACCENT_HOVER = "#0ea5e9"
ACCENT_LIGHT = "#38bdf8"
DANGER_BG = "#3f1728"
DANGER_HOVER = "#be123c"
DANGER_FG = "#fda4af"
AMBER_BG = "#2e2412"
AMBER_HOVER = "#473717"
AMBER_FG = "#fbbf24"
STATUS_BG = "#080c18"


class LayoutMixin:
    """Builds a modern dark split-pane UI where controls and buttons never clip."""

    def _apply_modern_theme(self):
        self.root.configure(bg=BG_ROOT)
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        # Base widgets
        style.configure(".", background=BG_ROOT, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.configure("TFrame", background=BG_ROOT)
        style.configure("Card.TFrame", background=BG_PANEL)
        style.configure("TLabel", background=BG_ROOT, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.configure("Card.TLabel", background=BG_PANEL, foreground=TEXT_MAIN, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=BG_PANEL, foreground=TEXT_MUTED, font=("Segoe UI", 9))
        style.configure("Title.TLabel", background=BG_PANEL, foreground=TEXT_MAIN, font=("Segoe UI", 10, "bold"))
        style.configure("Status.TLabel", background=STATUS_BG, foreground=TEXT_MUTED, font=("Segoe UI", 9), padding=(10, 5))

        # PanedWindow & LabelFrame
        style.configure("TPanedwindow", background=BG_ROOT)
        style.configure("Sash", sashthickness=5, gripcount=0, background=BG_ROOT)
        style.configure(
            "TLabelframe",
            background=BG_PANEL,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            borderwidth=1,
            relief="solid",
        )
        style.configure(
            "TLabelframe.Label",
            background=BG_PANEL,
            foreground=ACCENT_LIGHT,
            font=("Segoe UI", 9, "bold"),
            padding=(4, 0),
        )

        # Notebook tabs
        style.configure(
            "TNotebook",
            background=BG_ROOT,
            borderwidth=0,
            tabmargins=(2, 4, 2, 0),
        )
        style.configure(
            "TNotebook.Tab",
            background=BG_BTN,
            foreground=TEXT_MUTED,
            padding=(12, 7),
            borderwidth=0,
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", BG_PANEL), ("active", BG_BTN_HOVER)],
            foreground=[("selected", ACCENT_LIGHT), ("active", TEXT_MAIN)],
        )

        # Entry
        style.configure(
            "TEntry",
            fieldbackground=BG_INPUT,
            foreground=TEXT_MAIN,
            insertcolor=ACCENT_LIGHT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(8, 6),
        )
        style.map("TEntry", bordercolor=[("focus", ACCENT_LIGHT)])

        # Buttons (default / primary / danger / amber)
        style.configure(
            "TButton",
            background=BG_BTN,
            foreground=TEXT_MAIN,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            borderwidth=1,
            focusthickness=0,
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "TButton",
            background=[("disabled", "#141c30"), ("pressed", BG_HOVER), ("active", BG_BTN_HOVER)],
            foreground=[("disabled", "#475569"), ("active", "#ffffff")],
            bordercolor=[("active", ACCENT_LIGHT)],
        )

        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#ffffff",
            bordercolor=ACCENT_HOVER,
            lightcolor=ACCENT_HOVER,
            darkcolor=ACCENT,
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Primary.TButton",
            background=[("disabled", "#16354d"), ("pressed", "#0369a1"), ("active", ACCENT_HOVER)],
            foreground=[("disabled", "#64748b"), ("active", "#ffffff")],
        )

        style.configure(
            "Danger.TButton",
            background=DANGER_BG,
            foreground=DANGER_FG,
            bordercolor="#7f1d1d",
            lightcolor="#7f1d1d",
            darkcolor="#7f1d1d",
            padding=(10, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Danger.TButton",
            background=[("disabled", "#1c1724"), ("pressed", "#9f1239"), ("active", DANGER_HOVER)],
            foreground=[("disabled", "#475569"), ("active", "#ffffff")],
        )

        style.configure(
            "Amber.TButton",
            background=AMBER_BG,
            foreground=AMBER_FG,
            bordercolor="#78350f",
            lightcolor="#78350f",
            darkcolor="#78350f",
            padding=(9, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Amber.TButton",
            background=[("disabled", "#1d1c24"), ("active", AMBER_HOVER)],
            foreground=[("disabled", "#475569"), ("active", "#fde68a")],
        )

        style.configure("Compact.TButton", padding=(6, 4), font=("Segoe UI", 8, "bold"))

        # Treeview
        style.configure(
            "Treeview",
            background=BG_INPUT,
            fieldbackground=BG_INPUT,
            foreground=TEXT_MAIN,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            borderwidth=1,
            rowheight=28,
            font=("Segoe UI", 9),
        )
        style.map(
            "Treeview",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#ffffff")],
        )
        style.configure(
            "Treeview.Heading",
            background=BG_PANEL,
            foreground=TEXT_MUTED,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            relief="flat",
            padding=(6, 5),
            font=("Segoe UI", 8, "bold"),
        )
        style.map("Treeview.Heading", background=[("active", BG_HOVER)])

        # Scrollbar
        style.configure(
            "Vertical.TScrollbar",
            background=BG_BTN,
            troughcolor=BG_INPUT,
            bordercolor=BG_INPUT,
            arrowcolor=TEXT_MUTED,
            lightcolor=BG_BTN,
            darkcolor=BG_BTN,
            width=10,
        )
        style.map("Vertical.TScrollbar", background=[("active", ACCENT)])

    def _build_ui(self):
        self._apply_modern_theme()

        # Pack status bar FIRST with side=BOTTOM so shrinking the window never clips it.
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(
            self.root,
            textvariable=self.status_var,
            style="Status.TLabel",
            anchor=tk.W,
        ).pack(fill=tk.X, side=tk.BOTTOM)

        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=6, pady=(6, 4))

        left = ttk.Frame(paned, width=340)
        right = ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self._build_left_panel(left)
        self._build_right_panel(right)

    def _make_scrolled_tree(
        self,
        parent: ttk.Frame,
        col_id: str,
        col_heading: str,
        col_width: int,
        col_minwidth: int,
    ) -> ttk.Frame:
        """Create a Treeview + vertical scrollbar inside a responsive container."""
        wrap = ttk.Frame(parent, style="Card.TFrame")
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        tree = ttk.Treeview(
            wrap,
            columns=(col_id,),
            show="tree headings",
            selectmode="browse",
            height=4,
        )
        tree.heading("#0", text="Title", anchor=tk.W)
        tree.heading(col_id, text=col_heading)
        tree.column("#0", width=190, minwidth=80, stretch=True)
        tree.column(col_id, width=col_width, minwidth=col_minwidth, stretch=False)

        vsb = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)

        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        wrap._tree = tree
        return wrap

    def _build_left_panel(self, parent: ttk.Frame):
        # Vertical PanedWindow lets the user resize Search/Tabs vs Queue smoothly.
        left_paned = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        left_paned.pack(fill=tk.BOTH, expand=True, padx=(0, 4))

        # Top: Search / History / Favorites notebook
        self.notebook = ttk.Notebook(left_paned)
        left_paned.add(self.notebook, weight=3)

        self._build_search_tab()
        self._build_history_tab()
        self._build_favorites_tab()

        # Bottom: Queue section (buttons pinned via grid row weight=0)
        queue_frame = ttk.LabelFrame(left_paned, text="  Queue  ", padding=8)
        left_paned.add(queue_frame, weight=2)

        queue_frame.columnconfigure(0, weight=1)
        queue_frame.rowconfigure(0, weight=1)
        queue_frame.rowconfigure(1, weight=0)

        tree_wrap = self._make_scrolled_tree(queue_frame, "pos", "#", 34, 28)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.queue_tree = tree_wrap._tree

        queue_btns = ttk.Frame(queue_frame, style="Card.TFrame")
        queue_btns.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        for col in range(3):
            queue_btns.columnconfigure(col, weight=1, uniform="qbtn")

        ttk.Button(
            queue_btns, text="✕ Remove", style="Danger.TButton", command=self._remove_from_queue
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(
            queue_btns, text="▲ Up", command=self._move_up
        ).grid(row=0, column=1, sticky="ew", padx=3)
        ttk.Button(
            queue_btns, text="▼ Down", command=self._move_down
        ).grid(row=0, column=2, sticky="ew", padx=(3, 0))

    def _build_search_tab(self):
        tab = ttk.Frame(self.notebook, style="Card.TFrame", padding=8)
        self.notebook.add(tab, text="🔍 Search")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=0)
        tab.rowconfigure(1, weight=1)
        tab.rowconfigure(2, weight=0)

        entry_row = ttk.Frame(tab, style="Card.TFrame")
        entry_row.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        entry_row.columnconfigure(0, weight=1)
        entry_row.columnconfigure(1, weight=0)

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(entry_row, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.search_btn = ttk.Button(
            entry_row, text="Search", style="Primary.TButton", command=self._on_search
        )
        self.search_btn.grid(row=0, column=1, sticky="e")

        tree_wrap = self._make_scrolled_tree(tab, "duration", "Time", 56, 46)
        tree_wrap.grid(row=1, column=0, sticky="nsew")
        self.results_tree = tree_wrap._tree
        self.results_tree.bind("<Double-1>", lambda e: self._add_selected_to_queue())

        btn_row = ttk.Frame(tab, style="Card.TFrame")
        btn_row.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        btn_row.columnconfigure(0, weight=1, uniform="sbtn")
        btn_row.columnconfigure(1, weight=1, uniform="sbtn")

        ttk.Button(
            btn_row, text="＋ Add to Queue", style="Primary.TButton", command=self._add_selected_to_queue
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(
            btn_row, text="★ Favorite", style="Amber.TButton", command=self._favorite_from_search
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

    def _build_history_tab(self):
        tab = ttk.Frame(self.notebook, style="Card.TFrame", padding=8)
        self.notebook.add(tab, text="🕒 History")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        tab.rowconfigure(1, weight=0)

        tree_wrap = self._make_scrolled_tree(tab, "played_at", "Played", 78, 60)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.history_tree = tree_wrap._tree
        self.history_tree.bind("<Double-1>", lambda e: self._add_from_history())

        btn_row = ttk.Frame(tab, style="Card.TFrame")
        btn_row.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        btn_row.columnconfigure(0, weight=1, uniform="hbtn")
        btn_row.columnconfigure(1, weight=1, uniform="hbtn")

        ttk.Button(
            btn_row, text="＋ Add to Queue", style="Primary.TButton", command=self._add_from_history
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(
            btn_row, text="★ Favorite", style="Amber.TButton", command=self._favorite_from_history
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        self._refresh_history_view()

    def _build_favorites_tab(self):
        tab = ttk.Frame(self.notebook, style="Card.TFrame", padding=8)
        self.notebook.add(tab, text="★ Favorites")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)
        tab.rowconfigure(1, weight=0)

        tree_wrap = self._make_scrolled_tree(tab, "duration", "Time", 56, 46)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.favorites_tree = tree_wrap._tree
        self.favorites_tree.bind("<Double-1>", lambda e: self._add_from_favorites())

        btn_row = ttk.Frame(tab, style="Card.TFrame")
        btn_row.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        btn_row.columnconfigure(0, weight=1, uniform="fbtn")
        btn_row.columnconfigure(1, weight=1, uniform="fbtn")

        ttk.Button(
            btn_row, text="＋ Add to Queue", style="Primary.TButton", command=self._add_from_favorites
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))
        ttk.Button(
            btn_row, text="✕ Remove", style="Danger.TButton", command=self._remove_favorite_selected
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        self._refresh_favorites_view()

    def _build_right_panel(self, parent: ttk.Frame):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)  # video viewport (expandable)
        parent.rowconfigure(1, weight=0)  # modern bottom control dock (fixed)

        # Single video surface bound to the single VLC player
        self.video_frame = tk.Frame(
            parent,
            bg="#000000",
            highlightbackground=BORDER,
            highlightthickness=1,
            bd=0,
        )
        self.video_frame.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=(0, 6))
        self.video_surface = tk.Frame(self.video_frame, bg="#000000")
        self.video_surface.place(x=0, y=0, relwidth=1, relheight=1)

        self.idle_label = tk.Label(
            self.video_frame,
            text="",
            font=("Segoe UI", 16),
            bg="#000000",
            fg=TEXT_MAIN,
        )
        self.idle_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        self.caption_label = tk.Label(
            self.video_frame,
            text="",
            font=("Segoe UI", 20, "bold"),
            bg="#0b1020",
            fg="#fde047",
            justify=tk.CENTER,
            padx=12,
            pady=4,
        )
        # Upper-left: top-left corner ~1/5 in from left/top edges.
        self.caption_label.place(relx=0.2, rely=0.2, anchor=tk.NW)

        # Bottom-center: synced romanized lyrics overlay (shown during song)
        self.lyrics_label = tk.Label(
            self.video_frame,
            text="",
            font=("Segoe UI", 16, "bold"),
            bg="#0b1020",
            fg="#7dd3fc",
            justify=tk.CENTER,
            padx=14,
            pady=5,
        )

        def _on_video_resize(e):
            w = max(200, e.width - 40)
            self.caption_label.config(wraplength=w)
            self.lyrics_label.config(wraplength=w)

        self.video_frame.bind("<Configure>", _on_video_resize)

        # Bottom Control Dock Card
        dock = ttk.Frame(parent, style="Card.TFrame", padding=(10, 8))
        dock.grid(row=1, column=0, sticky="ew", padx=(4, 0))
        dock.columnconfigure(0, weight=1)

        # Row 1: Now playing title
        self.now_playing_var = tk.StringVar(value="Nothing playing")
        self.now_playing_label = ttk.Label(
            dock,
            textvariable=self.now_playing_var,
            style="Title.TLabel",
            anchor=tk.W,
        )
        self.now_playing_label.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        dock.bind(
            "<Configure>",
            lambda e: self.now_playing_label.config(wraplength=max(180, e.width - 24)),
        )

        # Row 2: Playback buttons + mobile remote + fixed-width volume control
        controls = ttk.Frame(dock, style="Card.TFrame")
        controls.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        controls.columnconfigure(4, weight=1)  # spacer keeps volume fixed-width

        self.pause_btn = ttk.Button(
            controls, text="⏸ Pause", command=self._toggle_pause, state=tk.DISABLED
        )
        self.pause_btn.grid(row=0, column=0, padx=(0, 4))

        self.skip_btn = ttk.Button(
            controls, text="⏭ Skip", style="Danger.TButton", command=self._skip, state=tk.DISABLED
        )
        self.skip_btn.grid(row=0, column=1, padx=4)

        self.fav_btn = ttk.Button(
            controls, text="★ Fav", style="Amber.TButton", command=self._favorite_current, state=tk.DISABLED
        )
        self.fav_btn.grid(row=0, column=2, padx=4)

        self.remote_btn = ttk.Button(
            controls, text="📱 手機點歌", style="Primary.TButton", command=self._show_remote_dialog
        )
        self.remote_btn.grid(row=0, column=3, padx=4)

        vol_box = ttk.Frame(controls, style="Card.TFrame")
        vol_box.grid(row=0, column=5, sticky="e", padx=(10, 0))

        self.mute_btn = ttk.Button(
            vol_box, text="🔊", width=3, style="Compact.TButton", command=self._toggle_mute
        )
        self.mute_btn.pack(side=tk.LEFT, padx=(0, 6))

        self.volume_var = tk.IntVar(value=80)
        self.volume_pct_var = tk.StringVar(value="80%")
        self.vol_slider = tk.Scale(
            vol_box,
            from_=0,
            to=100,
            orient=tk.HORIZONTAL,
            variable=self.volume_var,
            command=self._on_volume_change,
            length=140,
            width=10,
            sliderlength=16,
            showvalue=False,
            troughcolor="#243252",
            activebackground=ACCENT_LIGHT,
            bg=ACCENT,
            highlightthickness=0,
            bd=0,
            relief=tk.FLAT,
            cursor="hand2",
        )
        self.vol_slider.pack(side=tk.LEFT)

        ttk.Label(
            vol_box,
            textvariable=self.volume_pct_var,
            style="Title.TLabel",
            width=4,
            anchor=tk.E,
        ).pack(side=tk.LEFT, padx=(6, 0))
        self.player.audio_set_volume(80)

        # Row 3: Key (pitch shift) & Romanized Lyrics bar
        ktv_bar = ttk.Frame(dock, style="Card.TFrame")
        ktv_bar.grid(row=2, column=0, sticky="ew")

        ttk.Label(ktv_bar, text="Key", style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(
            ktv_bar, text="♭ -1", width=5, style="Compact.TButton", command=lambda: self._change_pitch(-1)
        ).pack(side=tk.LEFT, padx=2)
        self.pitch_var = tk.StringVar(value="0")
        ttk.Button(
            ktv_bar, textvariable=self.pitch_var, width=4, style="Amber.TButton", command=self._reset_pitch
        ).pack(side=tk.LEFT, padx=2)
        ttk.Button(
            ktv_bar, text="♯ +1", width=5, style="Compact.TButton", command=lambda: self._change_pitch(1)
        ).pack(side=tk.LEFT, padx=(2, 14))

        self.lyrics_toggle_btn = ttk.Button(
            ktv_bar, text="🔤 拼音: 開", style="Compact.TButton", command=self._toggle_lyrics
        )
        self.lyrics_toggle_btn.pack(side=tk.LEFT, padx=(0, 4))
        ttk.Button(
            ktv_bar, text="-0.5s", width=5, style="Compact.TButton", command=lambda: self._adjust_lyrics_offset(-0.5)
        ).pack(side=tk.LEFT, padx=2)
        self.lyrics_offset_var = tk.StringVar(value="0.0s")
        ttk.Button(
            ktv_bar,
            textvariable=self.lyrics_offset_var,
            width=6,
            style="Compact.TButton",
            command=lambda: self._adjust_lyrics_offset(0),
        ).pack(side=tk.LEFT, padx=2)
        ttk.Button(
            ktv_bar, text="+0.5s", width=5, style="Compact.TButton", command=lambda: self._adjust_lyrics_offset(0.5)
        ).pack(side=tk.LEFT, padx=2)

    def _refresh_history_view(self):
        if not hasattr(self, "history_tree"):
            return
        self.history_tree.delete(*self.history_tree.get_children())
        for entry in self.history:
            played = entry.get("played_at", "")
            if "T" in played:
                played = played.split("T")[0]
            self.history_tree.insert("", tk.END, text=entry.get("title", ""), values=(played,))

    def _refresh_favorites_view(self):
        if not hasattr(self, "favorites_tree"):
            return
        self.favorites_tree.delete(*self.favorites_tree.get_children())
        for entry in self.favorites:
            dur = self._format_duration(entry.get("duration"))
            self.favorites_tree.insert("", tk.END, text=entry.get("title", ""), values=(dur,))

    def _refresh_queue_view(self):
        self.queue_tree.delete(*self.queue_tree.get_children())
        for i, song in enumerate(self.queue):
            self.queue_tree.insert("", tk.END, text=song["title"], values=(i + 1,))
