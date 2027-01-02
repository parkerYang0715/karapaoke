"""Responsive Tkinter window layout, tabs, queue tree, video surface, and view refreshers."""

import tkinter as tk
from tkinter import ttk


class LayoutMixin:
    """Builds a responsive split-pane UI where controls and buttons never clip."""

    def _build_ui(self):
        # Pack status bar FIRST with side=BOTTOM so shrinking the window never clips it.
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(
            self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W
        ).pack(fill=tk.X, side=tk.BOTTOM)

        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, width=320)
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
    ) -> ttk.Treeview:
        """Create a Treeview + vertical scrollbar inside a responsive container."""
        wrap = ttk.Frame(parent)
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
        tree.column("#0", width=180, minwidth=80, stretch=True)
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
        left_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Top: Search / History / Favorites notebook
        self.notebook = ttk.Notebook(left_paned)
        left_paned.add(self.notebook, weight=3)

        self._build_search_tab()
        self._build_history_tab()
        self._build_favorites_tab()

        # Bottom: Queue section (buttons pinned via grid row weight=0)
        queue_frame = ttk.LabelFrame(left_paned, text="Queue", padding=5)
        left_paned.add(queue_frame, weight=2)

        queue_frame.columnconfigure(0, weight=1)
        queue_frame.rowconfigure(0, weight=1)
        queue_frame.rowconfigure(1, weight=0)

        tree_wrap = self._make_scrolled_tree(queue_frame, "pos", "#", 34, 28)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.queue_tree = tree_wrap._tree

        queue_btns = ttk.Frame(queue_frame)
        queue_btns.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        for col in range(3):
            queue_btns.columnconfigure(col, weight=1, uniform="qbtn")

        ttk.Button(
            queue_btns, text="Remove", command=self._remove_from_queue
        ).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(
            queue_btns, text="▲ Up", command=self._move_up
        ).grid(row=0, column=1, sticky="ew", padx=2)
        ttk.Button(
            queue_btns, text="▼ Down", command=self._move_down
        ).grid(row=0, column=2, sticky="ew", padx=(2, 0))

    def _build_search_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="Search")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=0)  # search bar (fixed)
        tab.rowconfigure(1, weight=1)  # results tree (expandable)
        tab.rowconfigure(2, weight=0)  # action buttons (fixed)

        entry_row = ttk.Frame(tab)
        entry_row.grid(row=0, column=0, sticky="ew", pady=(0, 4))
        entry_row.columnconfigure(0, weight=1)
        entry_row.columnconfigure(1, weight=0)

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(entry_row, textvariable=self.search_var)
        self.search_entry.grid(row=0, column=0, sticky="ew", padx=(0, 5))

        self.search_btn = ttk.Button(entry_row, text="Search", command=self._on_search)
        self.search_btn.grid(row=0, column=1, sticky="e")

        tree_wrap = self._make_scrolled_tree(tab, "duration", "Duration", 58, 48)
        tree_wrap.grid(row=1, column=0, sticky="nsew")
        self.results_tree = tree_wrap._tree
        self.results_tree.bind("<Double-1>", lambda e: self._add_selected_to_queue())

        btn_row = ttk.Frame(tab)
        btn_row.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        btn_row.columnconfigure(0, weight=1, uniform="sbtn")
        btn_row.columnconfigure(1, weight=1, uniform="sbtn")

        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_selected_to_queue
        ).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(
            btn_row, text="★ Favorite", command=self._favorite_from_search
        ).grid(row=0, column=1, sticky="ew", padx=(2, 0))

    def _build_history_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="History")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)  # history tree (expandable)
        tab.rowconfigure(1, weight=0)  # action buttons (fixed)

        tree_wrap = self._make_scrolled_tree(tab, "played_at", "Played", 78, 60)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.history_tree = tree_wrap._tree
        self.history_tree.bind("<Double-1>", lambda e: self._add_from_history())

        btn_row = ttk.Frame(tab)
        btn_row.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        btn_row.columnconfigure(0, weight=1, uniform="hbtn")
        btn_row.columnconfigure(1, weight=1, uniform="hbtn")

        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_from_history
        ).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(
            btn_row, text="★ Favorite", command=self._favorite_from_history
        ).grid(row=0, column=1, sticky="ew", padx=(2, 0))

        self._refresh_history_view()

    def _build_favorites_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="★ Favorites")

        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(0, weight=1)  # favorites tree (expandable)
        tab.rowconfigure(1, weight=0)  # action buttons (fixed)

        tree_wrap = self._make_scrolled_tree(tab, "duration", "Duration", 58, 48)
        tree_wrap.grid(row=0, column=0, sticky="nsew")
        self.favorites_tree = tree_wrap._tree
        self.favorites_tree.bind("<Double-1>", lambda e: self._add_from_favorites())

        btn_row = ttk.Frame(tab)
        btn_row.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        btn_row.columnconfigure(0, weight=1, uniform="fbtn")
        btn_row.columnconfigure(1, weight=1, uniform="fbtn")

        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_from_favorites
        ).grid(row=0, column=0, sticky="ew", padx=(0, 2))
        ttk.Button(
            btn_row, text="Remove", command=self._remove_favorite_selected
        ).grid(row=0, column=1, sticky="ew", padx=(2, 0))

        self._refresh_favorites_view()

    def _build_right_panel(self, parent: ttk.Frame):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=1)  # video viewport (expandable)
        parent.rowconfigure(1, weight=0)  # now-playing title (fixed)
        parent.rowconfigure(2, weight=0)  # playback controls (fixed)
        parent.rowconfigure(3, weight=0)  # key & romanized lyrics bar (fixed)

        # Single video surface bound to the single VLC player
        self.video_frame = tk.Frame(parent, bg="black", relief=tk.SUNKEN, borderwidth=2)
        self.video_frame.grid(row=0, column=0, sticky="nsew", padx=5, pady=(5, 4))
        self.video_surface = tk.Frame(self.video_frame, bg="black")
        self.video_surface.place(x=0, y=0, relwidth=1, relheight=1)

        self.idle_label = tk.Label(
            self.video_frame,
            text="",  # caption_label shows 請點歌/沒歌啦 — no duplicate
            font=("Segoe UI", 16),
            bg="black",
            fg="white",
        )
        self.idle_label.place(relx=0.5, rely=0.5, anchor=tk.CENTER)
        self.caption_label = tk.Label(
            self.video_frame,
            text="",
            font=("Segoe UI", 20, "bold"),
            bg="black",
            fg="yellow",
            justify=tk.CENTER,
        )
        # Upper-left: top-left corner ~1/5 in from left/top edges.
        # NW anchor keeps long 下一首 titles from clipping off the left.
        self.caption_label.place(relx=0.2, rely=0.2, anchor=tk.NW)

        # Bottom-center: synced romanized lyrics overlay (shown during song)
        self.lyrics_label = tk.Label(
            self.video_frame,
            text="",
            font=("Segoe UI", 16, "bold"),
            bg="#0b1020",
            fg="#7dd3fc",
            justify=tk.CENTER,
            padx=12,
            pady=4,
        )

        # Wrap long captions & lyrics automatically when the video pane shrinks
        def _on_video_resize(e):
            w = max(200, e.width - 40)
            self.caption_label.config(wraplength=w)
            self.lyrics_label.config(wraplength=w)

        self.video_frame.bind("<Configure>", _on_video_resize)

        # Row 1: Now playing title (dedicated row so long titles never push buttons off-screen)
        self.now_playing_var = tk.StringVar(value="Nothing playing")
        self.now_playing_label = ttk.Label(
            parent,
            textvariable=self.now_playing_var,
            font=("Segoe UI", 10, "bold"),
            anchor=tk.W,
        )
        self.now_playing_label.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 2))
        parent.bind(
            "<Configure>",
            lambda e: self.now_playing_label.config(wraplength=max(180, e.width - 20)),
        )

        # Row 2: Playback buttons + mobile remote + volume slider (always visible)
        controls = ttk.Frame(parent)
        controls.grid(row=2, column=0, sticky="ew", padx=5, pady=(0, 5))
        controls.columnconfigure(5, weight=1)

        self.pause_btn = ttk.Button(
            controls, text="⏸ Pause", command=self._toggle_pause, state=tk.DISABLED
        )
        self.pause_btn.grid(row=0, column=0, padx=(0, 3))

        self.skip_btn = ttk.Button(
            controls, text="⏭ Skip", command=self._skip, state=tk.DISABLED
        )
        self.skip_btn.grid(row=0, column=1, padx=3)

        self.fav_btn = ttk.Button(
            controls, text="★ Fav", command=self._favorite_current, state=tk.DISABLED
        )
        self.fav_btn.grid(row=0, column=2, padx=3)

        self.remote_btn = ttk.Button(
            controls, text="📱 手機點歌", command=self._show_remote_dialog
        )
        self.remote_btn.grid(row=0, column=3, padx=3)

        ttk.Label(controls, text="Vol:").grid(row=0, column=4, padx=(8, 2))
        self.volume_var = tk.IntVar(value=80)
        vol_slider = ttk.Scale(
            controls,
            from_=0,
            to=100,
            variable=self.volume_var,
            command=self._on_volume_change,
        )
        vol_slider.grid(row=0, column=5, sticky="ew", padx=(2, 0))
        self.player.audio_set_volume(80)

        # Row 3: Key (pitch shift) & Romanized Lyrics controls
        ktv_bar = ttk.Frame(parent)
        ktv_bar.grid(row=3, column=0, sticky="ew", padx=5, pady=(0, 5))

        ttk.Label(ktv_bar, text="Key:").pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(
            ktv_bar, text="♭ -1", width=5, command=lambda: self._change_pitch(-1)
        ).pack(side=tk.LEFT, padx=1)
        self.pitch_var = tk.StringVar(value="0")
        ttk.Button(
            ktv_bar, textvariable=self.pitch_var, width=4, command=self._reset_pitch
        ).pack(side=tk.LEFT, padx=1)
        ttk.Button(
            ktv_bar, text="♯ +1", width=5, command=lambda: self._change_pitch(1)
        ).pack(side=tk.LEFT, padx=(1, 10))

        self.lyrics_toggle_btn = ttk.Button(
            ktv_bar, text="🔤 拼音: 開", command=self._toggle_lyrics
        )
        self.lyrics_toggle_btn.pack(side=tk.LEFT, padx=(0, 3))
        ttk.Button(
            ktv_bar, text="-0.5s", width=5, command=lambda: self._adjust_lyrics_offset(-0.5)
        ).pack(side=tk.LEFT, padx=1)
        self.lyrics_offset_var = tk.StringVar(value="0.0s")
        ttk.Button(
            ktv_bar,
            textvariable=self.lyrics_offset_var,
            width=6,
            command=lambda: self._adjust_lyrics_offset(0),
        ).pack(side=tk.LEFT, padx=1)
        ttk.Button(
            ktv_bar, text="+0.5s", width=5, command=lambda: self._adjust_lyrics_offset(0.5)
        ).pack(side=tk.LEFT, padx=1)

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
