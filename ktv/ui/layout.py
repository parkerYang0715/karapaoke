"""Tkinter window layout, tabs, queue tree, video surfaces, and view refreshers."""

import tkinter as tk
from tkinter import ttk


class LayoutMixin:
    """Builds the split-pane UI and refreshes list views."""

    def _build_ui(self):
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True)

        left = ttk.Frame(paned, width=320)
        right = ttk.Frame(paned)
        paned.add(left, weight=0)
        paned.add(right, weight=1)

        self._build_left_panel(left)
        self._build_right_panel(right)

    def _build_left_panel(self, parent: ttk.Frame):
        # Tabbed notebook for Search / History / Favorites
        self.notebook = ttk.Notebook(parent)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=(5, 2))

        self._build_search_tab()
        self._build_history_tab()
        self._build_favorites_tab()

        # Queue section (always visible below tabs)
        queue_frame = ttk.LabelFrame(parent, text="Queue", padding=5)
        queue_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=(2, 5))

        self.queue_tree = ttk.Treeview(
            queue_frame, columns=("pos",), show="tree headings", selectmode="browse"
        )
        self.queue_tree.heading("#0", text="Title", anchor=tk.W)
        self.queue_tree.heading("pos", text="#")
        self.queue_tree.column("#0", width=250, stretch=True)
        self.queue_tree.column("pos", width=30, stretch=False)
        self.queue_tree.pack(fill=tk.BOTH, expand=True)

        queue_btns = ttk.Frame(queue_frame)
        queue_btns.pack(fill=tk.X, pady=(4, 0))

        ttk.Button(
            queue_btns, text="Remove", command=self._remove_from_queue
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(
            queue_btns, text="▲ Up", command=self._move_up
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(
            queue_btns, text="▼ Down", command=self._move_down
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

    def _build_search_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="Search")

        entry_row = ttk.Frame(tab)
        entry_row.pack(fill=tk.X, pady=(0, 4))

        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(entry_row, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 5))

        self.search_btn = ttk.Button(entry_row, text="Search", command=self._on_search)
        self.search_btn.pack(side=tk.RIGHT)

        self.results_tree = ttk.Treeview(
            tab, columns=("duration",), show="tree headings", selectmode="browse"
        )
        self.results_tree.heading("#0", text="Title", anchor=tk.W)
        self.results_tree.heading("duration", text="Duration")
        self.results_tree.column("#0", width=220, stretch=True)
        self.results_tree.column("duration", width=60, stretch=False)
        self.results_tree.pack(fill=tk.BOTH, expand=True)
        self.results_tree.bind("<Double-1>", lambda e: self._add_selected_to_queue())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_selected_to_queue
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(
            btn_row, text="★ Favorite", command=self._favorite_from_search
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

    def _build_history_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="History")

        self.history_tree = ttk.Treeview(
            tab, columns=("played_at",), show="tree headings", selectmode="browse"
        )
        self.history_tree.heading("#0", text="Title", anchor=tk.W)
        self.history_tree.heading("played_at", text="Played")
        self.history_tree.column("#0", width=200, stretch=True)
        self.history_tree.column("played_at", width=80, stretch=False)
        self.history_tree.pack(fill=tk.BOTH, expand=True)
        self.history_tree.bind("<Double-1>", lambda e: self._add_from_history())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_from_history
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(
            btn_row, text="★ Favorite", command=self._favorite_from_history
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        self._refresh_history_view()

    def _build_favorites_tab(self):
        tab = ttk.Frame(self.notebook, padding=5)
        self.notebook.add(tab, text="★ Favorites")

        self.favorites_tree = ttk.Treeview(
            tab, columns=("duration",), show="tree headings", selectmode="browse"
        )
        self.favorites_tree.heading("#0", text="Title", anchor=tk.W)
        self.favorites_tree.heading("duration", text="Duration")
        self.favorites_tree.column("#0", width=220, stretch=True)
        self.favorites_tree.column("duration", width=60, stretch=False)
        self.favorites_tree.pack(fill=tk.BOTH, expand=True)
        self.favorites_tree.bind("<Double-1>", lambda e: self._add_from_favorites())

        btn_row = ttk.Frame(tab)
        btn_row.pack(fill=tk.X, pady=(4, 0))
        ttk.Button(
            btn_row, text="Add to Queue", command=self._add_from_favorites
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        ttk.Button(
            btn_row, text="Remove", command=self._remove_favorite_selected
        ).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))

        self._refresh_favorites_view()

    def _build_right_panel(self, parent: ttk.Frame):
        # Single video surface bound to the single VLC player
        self.video_frame = tk.Frame(parent, bg="black", relief=tk.SUNKEN, borderwidth=2)
        self.video_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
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
        )
        # Upper-left: top-left corner ~1/5 in from left/top edges.
        # NW anchor keeps long 下一首 titles from clipping off the left.
        self.caption_label.place(relx=0.2, rely=0.2, anchor=tk.NW)

        # Controls bar
        controls = ttk.Frame(parent)
        controls.pack(fill=tk.X, padx=5, pady=(0, 5))

        self.now_playing_var = tk.StringVar(value="Nothing playing")
        ttk.Label(
            controls, textvariable=self.now_playing_var, font=("Segoe UI", 11, "bold")
        ).pack(side=tk.LEFT, padx=(0, 10))

        self.pause_btn = ttk.Button(
            controls, text="⏸ Pause", command=self._toggle_pause, state=tk.DISABLED
        )
        self.pause_btn.pack(side=tk.LEFT, padx=2)

        self.skip_btn = ttk.Button(
            controls, text="⏭ Skip", command=self._skip, state=tk.DISABLED
        )
        self.skip_btn.pack(side=tk.LEFT, padx=2)

        self.fav_btn = ttk.Button(
            controls, text="★ Fav", command=self._favorite_current, state=tk.DISABLED
        )
        self.fav_btn.pack(side=tk.LEFT, padx=2)

        ttk.Label(controls, text="Vol:").pack(side=tk.LEFT, padx=(10, 2))
        self.volume_var = tk.IntVar(value=80)
        vol_slider = ttk.Scale(
            controls, from_=0, to=100, variable=self.volume_var, command=self._on_volume_change
        )
        vol_slider.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.player.audio_set_volume(80)

        # Status bar
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(
            self.root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W
        ).pack(fill=tk.X, side=tk.BOTTOM)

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
