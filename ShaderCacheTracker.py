import os
import json
import time
import threading
import queue
import tkinter as tk
from pathlib import Path
from tkinter import ttk, messagebox
from datetime import datetime

import customtkinter as ctk

APP = "Shader Cache Tracker"
BG = "#10151D"
PANEL = "#171F2B"
PANEL_ALT = "#1D2836"
BORDER = "#2B394A"
TEXT = "#E8EEF6"
MUTED = "#9AAABD"
ACCENT = "#3988F7"
ACCENT_HOVER = "#2874DC"
DANGER = "#D6535D"
DANGER_HOVER = "#B9434D"
FONT = "Segoe UI"


def roots():
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    roaming = Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming"))
    home = Path.home()
    candidates = [
        local / "D3DSCache",
        local / "NVIDIA/DXCache",
        local / "NVIDIA/GLCache",
        local / "NVIDIA Corporation/NV_Cache",
        home / "AppData/LocalLow/NVIDIA/DXCache",
        home / "AppData/LocalLow/NVIDIA/PerDriverVersion/DXCache",
        roaming / "NVIDIA/ComputeCache",
    ]
    return list(dict.fromkeys(p.resolve() for p in candidates if p.is_dir()))


def scan(cache_roots):
    result = {}
    for root in cache_roots:
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d != "System Volume Information"]
            for filename in files:
                path = Path(base) / filename
                try:
                    stat = path.stat()
                    if path.is_file():
                        result[str(path.resolve())] = [stat.st_size, stat.st_mtime_ns]
                except OSError:
                    pass
    return result


def human_size(number):
    for unit in ("B", "KB", "MB", "GB"):
        if number < 1024 or unit == "GB":
            return f"{number:.1f} {unit}"
        number /= 1024


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP)
        root.geometry("1120x730")
        root.minsize(900, 600)
        root.configure(fg_color=BG)

        self.cache_roots = roots()
        self.db_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ShaderCacheTracker"
        self.db_dir.mkdir(parents=True, exist_ok=True)
        self.db_file = self.db_dir / "games.json"
        try:
            self.games = json.loads(self.db_file.read_text(encoding="utf-8"))
        except Exception:
            self.games = {}

        self.events_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker = None
        self.active_game = None
        self.selected_game = None
        self.game_buttons = {}
        self.name = tk.StringVar()
        self.status = tk.StringVar(value="نام بازی را وارد کن و ثبت کش را شروع کن.")

        self.configure_tree_style()
        self.build_ui()
        self.refresh_games()
        root.after(200, self.process_events)
        root.protocol("WM_DELETE_WINDOW", self.close)

    def configure_tree_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Cache.Treeview",
            background=PANEL,
            foreground=TEXT,
            fieldbackground=PANEL,
            borderwidth=0,
            rowheight=34,
            font=(FONT, 10),
        )
        style.configure(
            "Cache.Treeview.Heading",
            background=PANEL_ALT,
            foreground="#C8D6E6",
            relief="flat",
            borderwidth=0,
            font=(FONT, 10, "bold"),
            padding=(10, 10),
        )
        style.map(
            "Cache.Treeview",
            background=[("selected", "#244B78")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.map("Cache.Treeview.Heading", background=[("active", "#26364A")])

    def save(self):
        temp = self.db_file.with_suffix(".tmp")
        temp.write_text(json.dumps(self.games, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.db_file)

    def build_ui(self):
        outer = ctk.CTkFrame(self.root, fg_color=BG, corner_radius=0)
        outer.pack(fill="both", expand=True, padx=24, pady=22)

        header = ctk.CTkFrame(outer, fg_color="transparent")
        header.pack(fill="x", pady=(0, 18))
        title_area = ctk.CTkFrame(header, fg_color="transparent")
        title_area.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            title_area, text="Shader Cache Tracker",
            font=ctk.CTkFont(FONT, 25, "bold"), text_color=TEXT
        ).pack(anchor="w")
        ctk.CTkLabel(
            title_area, text="مدیریت ساده و امن کش بازی‌ها",
            font=ctk.CTkFont(FONT, 12), text_color=MUTED
        ).pack(anchor="w", pady=(3, 0))

        entry_panel = ctk.CTkFrame(
            outer, fg_color=PANEL, corner_radius=14,
            border_width=1, border_color=BORDER
        )
        entry_panel.pack(fill="x", pady=(0, 16))
        entry_panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            entry_panel, text="نام بازی",
            font=ctk.CTkFont(FONT, 12, "bold"), text_color=MUTED
        ).grid(row=0, column=0, sticky="e", padx=(16, 12), pady=(13, 4))
        self.name_entry = ctk.CTkEntry(
            entry_panel, textvariable=self.name, height=42,
            corner_radius=9, border_color=BORDER, fg_color="#111923",
            text_color=TEXT, placeholder_text="مثلاً Phantom Blade Zero",
            placeholder_text_color="#718198",
            font=ctk.CTkFont(FONT, 12), justify="right"
        )
        self.name_entry.grid(row=1, column=0, sticky="ew", padx=(16, 10), pady=(0, 14))
        self.start_button = ctk.CTkButton(
            entry_panel, text="▶  شروع ثبت کش", command=self.begin,
            height=42, width=150, corner_radius=9,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            font=ctk.CTkFont(FONT, 12, "bold")
        )
        self.start_button.grid(row=1, column=1, padx=5, pady=(0, 14))
        self.end_button = ctk.CTkButton(
            entry_panel, text="■  پایان و ذخیره", command=self.finish,
            height=42, width=150, corner_radius=9,
            fg_color="#35465B", hover_color="#425873",
            text_color=TEXT, font=ctk.CTkFont(FONT, 12, "bold"),
            state="disabled"
        )
        self.end_button.grid(row=1, column=2, padx=(5, 16), pady=(0, 14))

        ctk.CTkLabel(
            outer,
            text="ابتدا ثبت را شروع کن، بازی کن و پس از خروج از بازی پایان را بزن. فقط فایل‌های جدید و تغییرکرده در این بازه ثبت می‌شوند.",
            font=ctk.CTkFont(FONT, 11), text_color=MUTED,
            anchor="e", justify="right"
        ).pack(fill="x", pady=(0, 14))

        content = ctk.CTkFrame(outer, fg_color="transparent")
        content.pack(fill="both", expand=True)
        content.grid_columnconfigure(0, weight=0, minsize=285)
        content.grid_columnconfigure(1, weight=1)
        content.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(
            content, fg_color=PANEL, corner_radius=14,
            border_width=1, border_color=BORDER, width=285
        )
        sidebar.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        sidebar.grid_propagate(False)
        ctk.CTkLabel(
            sidebar, text="بازی‌های ذخیره‌شده",
            font=ctk.CTkFont(FONT, 13, "bold"), text_color=TEXT,
            anchor="e"
        ).pack(fill="x", padx=16, pady=(16, 10))
        self.games_list = ctk.CTkScrollableFrame(
            sidebar, fg_color="transparent",
            scrollbar_button_color="#35465B",
            scrollbar_button_hover_color="#526A86"
        )
        self.games_list.pack(fill="both", expand=True, padx=8, pady=(0, 10))

        side_actions = ctk.CTkFrame(sidebar, fg_color="transparent")
        side_actions.pack(fill="x", padx=12, pady=(0, 13))
        ctk.CTkButton(
            side_actions, text="باز کردن پوشه کش",
            command=self.open_folder, height=38, corner_radius=9,
            fg_color=PANEL_ALT, hover_color="#2A394B",
            border_width=1, border_color=BORDER,
            text_color=TEXT, font=ctk.CTkFont(FONT, 11)
        ).pack(fill="x", pady=(0, 7))
        ctk.CTkButton(
            side_actions, text="حذف کش‌های این بازی",
            command=self.delete_game, height=38, corner_radius=9,
            fg_color="#39252B", hover_color="#513039",
            border_width=1, border_color="#67404A",
            text_color="#F1B9BE", font=ctk.CTkFont(FONT, 11)
        ).pack(fill="x")

        files_panel = ctk.CTkFrame(
            content, fg_color=PANEL, corner_radius=14,
            border_width=1, border_color=BORDER
        )
        files_panel.grid(row=0, column=1, sticky="nsew")
        files_panel.grid_rowconfigure(1, weight=1)
        files_panel.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            files_panel, text="فایل‌های کش بازی انتخاب‌شده",
            font=ctk.CTkFont(FONT, 13, "bold"), text_color=TEXT,
            anchor="e"
        ).grid(row=0, column=0, sticky="ew", padx=16, pady=(16, 10))

        table_wrap = ctk.CTkFrame(files_panel, fg_color=PANEL, corner_radius=9)
        table_wrap.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 13))
        table_wrap.grid_rowconfigure(0, weight=1)
        table_wrap.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            table_wrap, columns=("path", "size", "date"),
            show="headings", style="Cache.Treeview"
        )
        self.tree.heading("path", text="مسیر فایل کش", anchor="e")
        self.tree.heading("size", text="حجم", anchor="center")
        self.tree.heading("date", text="آخرین تغییر", anchor="center")
        self.tree.column("path", width=560, minwidth=240, anchor="w", stretch=True)
        self.tree.column("size", width=90, minwidth=75, anchor="center", stretch=False)
        self.tree.column("date", width=155, minwidth=130, anchor="center", stretch=False)
        self.tree.grid(row=0, column=0, sticky="nsew")
        y_scroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.tree.yview)
        y_scroll.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=y_scroll.set)

        footer = ctk.CTkFrame(
            outer, fg_color=PANEL, corner_radius=9,
            border_width=1, border_color=BORDER, height=38
        )
        footer.pack(fill="x", pady=(14, 0))
        footer.pack_propagate(False)
        ctk.CTkLabel(
            footer, textvariable=self.status,
            font=ctk.CTkFont(FONT, 10), text_color=MUTED,
            anchor="e"
        ).pack(fill="both", padx=12)

    def begin(self):
        game = self.name.get().strip()
        if not game:
            messagebox.showwarning("نام بازی", "اسم بازی را وارد کن.", parent=self.root)
            return
        if self.worker and self.worker.is_alive():
            return
        self.cache_roots = roots()
        if not self.cache_roots:
            messagebox.showerror("خطا", "مسیر کش شناخته‌شده‌ای پیدا نشد.", parent=self.root)
            return
        self.active_game = game
        self.stop_event.clear()
        self.start_button.configure(state="disabled")
        self.end_button.configure(state="normal")
        self.status.set(f"در حال ثبت کش برای «{game}»...")
        self.worker = threading.Thread(target=self.monitor, daemon=True)
        self.worker.start()

    def monitor(self):
        before = scan(self.cache_roots)
        started = time.time()
        self.events_queue.put(("started", None))
        self.stop_event.wait()
        after = scan(self.cache_roots)
        changes = [
            {"path": path, "size": value[0], "mtime_ns": value[1]}
            for path, value in after.items() if before.get(path) != value
        ]
        self.events_queue.put(("done", (changes, started, time.time())))

    def finish(self):
        if self.worker and self.worker.is_alive():
            self.end_button.configure(state="disabled")
            self.status.set("در حال بررسی نهایی فایل‌های کش...")
            self.stop_event.set()

    def process_events(self):
        try:
            while True:
                kind, data = self.events_queue.get_nowait()
                if kind == "started":
                    self.status.set(f"ثبت تغییرات کش برای «{self.active_game}» فعال است.")
                else:
                    changes, started, ended = data
                    game = self.active_game
                    if changes:
                        entry = self.games.setdefault(game, {"files": {}, "sessions": []})
                        for item in changes:
                            entry.setdefault("files", {})[item["path"]] = {
                                "size": item["size"], "mtime_ns": item["mtime_ns"]
                            }
                        entry.setdefault("sessions", []).append({
                            "started": started, "ended": ended, "file_count": len(changes)
                        })
                        self.save()
                        self.status.set(f"{len(changes)} فایل کش برای «{game}» ذخیره شد.")
                    else:
                        self.status.set(f"در بازه «{game}» فایل کش جدید یا تغییرکرده‌ای پیدا نشد.")
                    self.active_game = None
                    self.start_button.configure(state="normal")
                    self.end_button.configure(state="disabled")
                    self.refresh_games(select=game if changes else None)
        except queue.Empty:
            pass
        self.root.after(200, self.process_events)

    def game_names(self):
        return sorted(self.games, key=str.casefold)

    def refresh_games(self, select=None):
        for widget in self.games_list.winfo_children():
            widget.destroy()
        self.game_buttons.clear()
        names = self.game_names()
        for game in names:
            count = len(self.games[game].get("files", {}))
            label = f"{game}   ·   {count} فایل"
            selected = game == (select or self.selected_game)
            button = ctk.CTkButton(
                self.games_list, text=label, anchor="e", height=40,
                corner_radius=8, fg_color="#263D59" if selected else "transparent",
                hover_color="#26364A", text_color=TEXT,
                font=ctk.CTkFont(FONT, 11),
                command=lambda name=game: self.select_game(name)
            )
            button.pack(fill="x", pady=3, padx=2)
            self.game_buttons[game] = button
        if select and select in names:
            self.select_game(select)
        elif self.selected_game in names:
            self.select_game(self.selected_game)
        elif not names:
            self.selected_game = None
            self.clear_tree()

    def select_game(self, game):
        self.selected_game = game
        for name, button in self.game_buttons.items():
            button.configure(fg_color="#263D59" if name == game else "transparent")
        self.show_game_files(game)

    def clear_tree(self):
        self.tree.delete(*self.tree.get_children())

    def show_game_files(self, game):
        self.clear_tree()
        if game not in self.games:
            return
        for path, item in sorted(self.games[game].get("files", {}).items()):
            exists = Path(path).is_file()
            size = human_size(item.get("size", 0)) if exists else "حذف‌شده"
            timestamp = item.get("mtime_ns", 0) / 1e9
            date = datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S") if timestamp else "-"
            self.tree.insert("", "end", values=(path, size, date))
        self.status.set(f"بازی انتخاب‌شده: «{game}»")

    def open_folder(self):
        game = self.selected_game
        if not game:
            messagebox.showinfo("انتخاب بازی", "یک بازی را انتخاب کن.", parent=self.root)
            return
        folder = next(
            (Path(path).parent for path in self.games[game].get("files", {}) if Path(path).exists()),
            None
        )
        if not folder:
            messagebox.showinfo("پوشه موجود نیست", "فایل کش موجودی برای این بازی پیدا نشد.", parent=self.root)
            return
        os.startfile(str(folder))

    def delete_game(self):
        game = self.selected_game
        if not game:
            messagebox.showinfo("انتخاب بازی", "یک بازی را انتخاب کن.", parent=self.root)
            return
        files = self.games[game].get("files", {})
        confirm = messagebox.askyesno(
            "حذف کش بازی",
            f"فایل‌های کش ثبت‌شده برای «{game}» واقعاً از دیسک پاک شوند؟\n"
            f"تعداد: {len(files)}\nفایل مشترک با بازی دیگر حفظ می‌شود.",
            parent=self.root
        )
        if not confirm:
            return
        shared = set()
        for other, entry in self.games.items():
            if other != game:
                shared.update(entry.get("files", {}))
        candidates = [path for path in files if path not in shared]
        allowed_roots = [root.resolve() for root in roots()]
        deleted = missing = failed = 0
        for path in candidates:
            try:
                target = Path(path).resolve()
                if not any(target == root or root in target.parents for root in allowed_roots):
                    failed += 1
                elif target.is_file():
                    target.unlink()
                    deleted += 1
                else:
                    missing += 1
            except OSError:
                failed += 1
        kept = len(files) - len(candidates)
        del self.games[game]
        self.save()
        self.selected_game = None
        self.refresh_games()
        self.clear_tree()
        messagebox.showinfo(
            "نتیجه حذف",
            f"حذف‌شده: {deleted}\nاز قبل موجود نبود: {missing}\n"
            f"مشترک و حفظ‌شده: {kept}\nخطا: {failed}\nسابقه بازی نیز حذف شد.",
            parent=self.root
        )

    def close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno(
                "ثبت فعال است", "ثبت این بازی لغو و برنامه بسته شود؟", parent=self.root
            ):
                return
            self.stop_event.set()
        self.root.destroy()


if __name__ == "__main__":
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    App(root)
    root.mainloop()
