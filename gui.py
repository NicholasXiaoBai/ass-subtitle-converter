"""Windows batch interface for local bitmap subtitle conversion."""

from dataclasses import replace
import os
from pathlib import Path
from queue import Empty, SimpleQueue
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageDraw, ImageTk

from converter import Options, RATES, TOOL_DIR, convert, parse_size
from windows_drop import ExplorerDrop

from winui import (
    ACCENT, ACCENT_DARK, BACKGROUND, EDGE, FONT, INK, MUTED, NAV, PANEL, WASH,
    Card, Hero, rounded_box, rounded_buttons,
)


def label(parent, text=None, *, variable=None, color=INK, background=PANEL, size=10, bold=False):
    return tk.Label(
        parent, text=text, textvariable=variable, background=background, foreground=color,
        font=(FONT, size, "bold" if bold else "normal"), anchor="w", borderwidth=0,
    )


def folder_summary(paths):
    parents = tuple(dict.fromkeys(path.parent for path in paths))
    if not parents:
        return "导入后显示目录"
    if len(parents) == 1:
        return str(parents[0])
    return f"分别保存到 {len(parents)} 个源目录"


def find_inputs(paths):
    """Expand dropped directories one level and ignore non-subtitle files."""
    for path in paths:
        if path.is_dir():
            entries = sorted(path.iterdir(), key=lambda item: item.name.casefold())
        else:
            entries = (path,)
        for entry in entries:
            if entry.suffix.lower() in (".ass", ".ssa") and entry.is_file():
                yield entry.resolve()


class ConverterWindow:
    def __init__(self, root):
        self.root = root
        self.paths = {}
        self.events = SimpleQueue()
        self.running = False
        self.follow_source = tk.BooleanVar(value=True)
        self.output = tk.StringVar()
        self.manual_location = ""
        self.source_summary = tk.StringVar()
        self.fonts = tk.StringVar()
        self.fps = tk.StringVar(value="50")
        self.size = tk.StringVar()
        self.sup = tk.BooleanVar(value=True)
        self.vobsub = tk.BooleanVar(value=True)
        self.status = tk.StringVar(value="等待添加字幕")
        self.file_count = tk.StringVar(value="0 个文件")
        self.progress = 0
        self.progress_maximum = 1
        self.log_open = False

        root.title("ASS 字幕转换工具")
        root.configure(background=BACKGROUND)
        root.geometry("1080x718")
        root.minsize(960, 665)
        root.protocol("WM_DELETE_WINDOW", self.close)
        icon = TOOL_DIR / "bin" / "converter.ico"
        if icon.is_file():
            root.iconbitmap(default=str(icon))
        self.configure_style()
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)
        self.build_navigation()
        self.build_header()
        self.build_workspace()
        self.build_footer()
        self.update_output()
        self.drop = ExplorerDrop(
            root, (self.dropzone, self.files), lambda paths: self.events.put(("drop", paths))
        )
        self.timer = root.after(100, self.read_events)

    def configure_style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", font=(FONT, 10), foreground=INK, background=PANEL)
        style.configure("TButton", padding=(10, 6), borderwidth=1, relief="flat",
                        lightcolor=PANEL, darkcolor=PANEL, bordercolor=EDGE, background=PANEL)
        style.map("TButton", background=[("active", WASH), ("disabled", "#F2F5F6")],
                  foreground=[("disabled", "#809399")])
        style.configure("Primary.TButton", background=ACCENT, foreground="white",
                        bordercolor=ACCENT, padding=(20, 9), font=(FONT, 10, "bold"))
        style.map("Primary.TButton", background=[("disabled", "#C9DDE8"), ("active", ACCENT_DARK)],
                  foreground=[("disabled", "#30647D"), ("active", "white")])
        style.configure("TEntry", padding=(7, 5), bordercolor=EDGE, fieldbackground=PANEL)
        style.map("TEntry", fieldbackground=[("disabled", "#F4F7F8")],
                  bordercolor=[("focus", ACCENT)])
        style.configure("TCombobox", padding=(6, 5), bordercolor=EDGE, fieldbackground=PANEL)
        style.map("TCombobox", fieldbackground=[("readonly", PANEL)],
                  selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", INK)])
        self.button_images = rounded_buttons(style)
        self.checkmarks = []
        for checked in (False, True):
            box = Image.new("RGBA", (38, 38))
            draw = ImageDraw.Draw(box)
            draw.rounded_rectangle(
                (2, 2, 35, 35), radius=8, fill=ACCENT if checked else PANEL,
                outline=ACCENT if checked else "#7B959D", width=2
            )
            if checked:
                draw.line(((10, 19), (16, 25), (27, 13)), fill="white", width=3, joint="curve")
            self.checkmarks.append(ImageTk.PhotoImage(box.resize((19, 19), Image.Resampling.LANCZOS)))
        style.element_create("App.Checkmark", "image", self.checkmarks[0], ("selected", self.checkmarks[1]))
        style.layout("TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nsew", "children": [
                ("App.Checkmark", {"side": "left", "sticky": "w"}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
        style.configure("TCheckbutton", background=PANEL, padding=(0, 3))
        style.layout("Soft.Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"sticky": "nswe"})
            ]})
        ])
        style.configure("Soft.Vertical.TScrollbar", background="#BDCFE0", troughcolor=PANEL,
                        bordercolor=PANEL, lightcolor="#BDCFE0", darkcolor="#BDCFE0",
                        borderwidth=0, arrowsize=0)
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=INK,
                        borderwidth=0, rowheight=29)
        style.configure("Treeview.Heading", background="#F0F5F7", foreground=MUTED,
                        relief="flat", borderwidth=0, font=(FONT, 9))
        style.map("Treeview", background=[("selected", WASH)], foreground=[("selected", "#074A40")])

    def build_navigation(self):
        nav = tk.Frame(self.root, width=160, bg=NAV)
        nav.grid(row=0, column=0, rowspan=3, sticky="nsw")
        nav.grid_propagate(False)
        nav.columnconfigure(0, weight=1)
        icon = tk.Canvas(nav, width=36, height=35, bg=NAV, highlightthickness=0)
        icon.grid(row=0, column=0, sticky="w", padx=17, pady=(22, 3))
        rounded_box(icon, 1, 1, 34, 34, 8, fill="#C6E9F0", outline="")
        icon.create_rectangle(9, 10, 26, 24, outline=ACCENT, width=2)
        icon.create_line(12, 19, 23, 19, fill=ACCENT, width=2, dash=(4, 2))
        label(nav, "字幕工具", background=NAV, size=12, bold=True).grid(
            row=1, sticky="w", padx=17, pady=(0, 21)
        )
        self.nav_convert = ttk.Button(nav, text="批量转换", style="NavActive.TButton",
                                      command=lambda: self.set_page(False))
        self.nav_convert.grid(row=2, sticky="ew", padx=10, pady=(0, 5))
        self.nav_log = ttk.Button(nav, text="转换记录", style="Nav.TButton",
                                  command=lambda: self.set_page(True))
        self.nav_log.grid(row=3, sticky="ew", padx=10)
        tk.Frame(nav, width=1, bg=EDGE).place(relx=1, x=-1, relheight=1)

    def build_header(self):
        self.hero = Hero(self.root)
        self.hero.grid(row=0, column=1, sticky="ew", padx=18, pady=(16, 9))

    def build_workspace(self):
        self.workspace = tk.Frame(self.root, bg=BACKGROUND)
        self.workspace.grid(row=1, column=1, sticky="nsew", padx=18, pady=(3, 4))
        self.workspace.columnconfigure(0, weight=3, minsize=392)
        self.workspace.columnconfigure(1, weight=2, minsize=300)
        self.workspace.rowconfigure(0, weight=1)
        left = Card(self.workspace)
        right = Card(self.workspace)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        right.grid(row=0, column=1, sticky="nsew")
        self.build_queue(left.body)
        self.build_settings(right.body)

    def build_queue(self, card):
        card.columnconfigure(0, weight=1)
        card.rowconfigure(3, weight=1)
        bar = tk.Frame(card, bg=PANEL)
        bar.grid(row=0, sticky="ew", pady=(0, 9))
        label(bar, "待转换字幕", size=13, bold=True).pack(side="left")
        label(bar, variable=self.file_count, color=MUTED, size=9).pack(side="right")

        self.dropzone = tk.Canvas(card, height=113, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.dropzone.grid(row=1, sticky="ew")
        self.dropzone.bind("<Configure>", self.paint_dropzone)
        self.dropzone.bind("<Button-1>", lambda _: self.add_files())
        actions = tk.Frame(card, bg=PANEL)
        actions.grid(row=2, sticky="ew", pady=(9, 8))
        ttk.Button(actions, text="添加文件", command=self.add_files).pack(side="left")
        ttk.Button(actions, text="添加文件夹", command=self.add_folder).pack(side="left", padx=7)
        self.remove_button = ttk.Button(actions, text="移除所选", command=self.remove, state="disabled")
        self.remove_button.pack(side="right")

        queue = tk.Frame(card, bg=PANEL, highlightthickness=1, highlightbackground=EDGE)
        queue.grid(row=3, sticky="nsew")
        queue.columnconfigure(0, weight=1)
        queue.rowconfigure(0, weight=1)
        self.files = ttk.Treeview(queue, show="headings", columns=("name", "parent"), height=5)
        self.files.heading("name", text="字幕文件", anchor="w")
        self.files.heading("parent", text="来源文件夹", anchor="w")
        self.files.column("name", width=310, minwidth=180)
        self.files.column("parent", width=96, minwidth=72)
        self.files.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(queue, orient="vertical", command=self.files.yview,
                               style="Soft.Vertical.TScrollbar")
        scroll.grid(row=0, column=1, sticky="ns")
        self.files.configure(yscrollcommand=scroll.set)
        self.files.bind("<<TreeviewSelect>>", self.on_selected)
        self.files.bind("<Delete>", lambda _: self.remove())

    def paint_dropzone(self, event):
        canvas = self.dropzone
        center = event.width // 2
        canvas.delete("all")
        rounded_box(canvas, 2, 2, event.width - 2, event.height - 2, 10,
                    outline="#9BBECA", fill=WASH, width=1, dash=(5, 4))
        canvas.create_oval(center - 17, 11, center + 17, 45, fill="#D8EDF4", outline="")
        canvas.create_line(center - 9, 34, center - 9, 38, center + 9, 38, center + 9, 34,
                           fill=ACCENT_DARK, width=2)
        canvas.create_line(center, 34, center, 19, fill=ACCENT_DARK, width=2)
        canvas.create_line(center - 5, 24, center, 19, center + 5, 24, fill=ACCENT_DARK, width=2)
        canvas.create_text(center, 63, text="拖入字幕文件或文件夹", fill=INK, font=(FONT, 12, "bold"))
        canvas.create_text(center, 89, text="ASS / SSA · 支持多选", fill=MUTED, font=(FONT, 9))

    def build_settings(self, card):
        card.columnconfigure(0, weight=1)
        label(card, "输出设置", size=13, bold=True).grid(row=0, sticky="w", pady=(0, 12))
        label(card, "输出格式", size=10, bold=True).grid(row=1, sticky="w")
        formats = tk.Frame(card, bg=PANEL)
        formats.grid(row=2, sticky="ew", pady=(3, 12))
        ttk.Checkbutton(formats, text="SUP 单文件", variable=self.sup).pack(side="left")
        ttk.Checkbutton(formats, text="IDX + SUB", variable=self.vobsub).pack(side="left", padx=12)

        grid = tk.Frame(card, bg=PANEL)
        grid.grid(row=3, sticky="ew", pady=(0, 13))
        grid.columnconfigure(1, weight=1)
        label(grid, "采样帧率", size=10, bold=True).grid(row=0, column=0, sticky="w")
        label(grid, "画布尺寸", size=10, bold=True).grid(row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Combobox(grid, textvariable=self.fps, values=tuple(RATES), state="readonly", width=8).grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )
        ttk.Entry(grid, textvariable=self.size, width=13).grid(
            row=1, column=1, sticky="ew", padx=(12, 0), pady=(4, 0)
        )
        label(grid, "留空自动匹配", size=8, color=MUTED).grid(row=2, column=1, sticky="w", padx=(12, 0))
        ttk.Separator(card).grid(row=4, sticky="ew", pady=(2, 11))
        output_header = tk.Frame(card, bg=PANEL)
        output_header.grid(row=5, sticky="ew")
        label(output_header, "保存位置", size=10, bold=True).pack(side="left")
        ttk.Checkbutton(output_header, text="跟随字幕目录", variable=self.follow_source,
                        command=self.toggle_follow).pack(side="right")
        output_controls = tk.Frame(card, bg=PANEL)
        output_controls.grid(row=6, sticky="ew", pady=(5, 0))
        output_controls.columnconfigure(0, weight=1)
        self.output_entry = ttk.Entry(output_controls, textvariable=self.output)
        self.output_entry.grid(row=0, column=0, sticky="ew")
        ttk.Button(output_controls, text="更改…", command=self.browse_output).grid(row=0, column=1, padx=(6, 0))
        label(card, variable=self.source_summary, color=MUTED, size=8).grid(row=7, sticky="w", pady=(5, 10))
        label(card, "额外字体文件夹", size=10, bold=True).grid(row=8, sticky="w")
        font_controls = tk.Frame(card, bg=PANEL)
        font_controls.grid(row=9, sticky="ew", pady=(5, 0))
        font_controls.columnconfigure(0, weight=1)
        ttk.Entry(font_controls, textvariable=self.fonts).grid(row=0, column=0, sticky="ew")
        ttk.Button(font_controls, text="浏览…", command=self.browse_fonts).grid(row=0, column=1, padx=(6, 0))

    def build_footer(self):
        self.drawer = Card(self.root)
        self.drawer.grid(row=1, column=1, sticky="nsew", padx=18, pady=(3, 4))
        body = self.drawer.body
        body.columnconfigure(0, weight=1)
        body.rowconfigure(1, weight=1)
        label(body, "转换记录", size=13, bold=True).grid(row=0, sticky="w", pady=(0, 9))
        self.log = tk.Text(body, height=6, wrap="word", font=(FONT, 9),
                           bg=PANEL, fg=INK, highlightthickness=1, highlightbackground=EDGE,
                           relief="flat", padx=9, pady=7, state="disabled")
        self.log.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(body, command=self.log.yview, style="Soft.Vertical.TScrollbar")
        scroll.grid(row=1, column=1, sticky="ns")
        self.log.configure(yscrollcommand=scroll.set)
        self.drawer.grid_remove()

        footer = tk.Frame(self.root, bg=BACKGROUND, padx=18, pady=12)
        footer.grid(row=2, column=1, sticky="ew")
        footer.columnconfigure(0, weight=1)
        label(footer, variable=self.status, color=MUTED, background=BACKGROUND, size=9).grid(
            row=0, column=0, sticky="w"
        )
        self.bar = tk.Canvas(footer, height=5, bg="#D8E5EF", highlightthickness=0)
        self.bar.grid(row=1, column=0, sticky="ew", padx=(0, 14), pady=(6, 0))
        self.bar.bind("<Configure>", lambda _: self.draw_progress())
        ttk.Button(footer, text="打开目录", command=self.open_output).grid(row=0, column=1, rowspan=2, padx=7)
        self.start = ttk.Button(footer, text="开始转换", style="Primary.TButton",
                                command=self.begin, state="disabled")
        self.start.grid(row=0, column=2, rowspan=2)

    def add_files(self):
        selected = filedialog.askopenfilenames(
            title="添加字幕", filetypes=[("ASS / SSA 字幕", ("*.ass", "*.ssa"))], parent=self.root
        )
        if selected:
            self.add_paths(map(Path, selected))

    def add_folder(self):
        selected = filedialog.askdirectory(title="添加字幕文件夹", parent=self.root)
        if selected:
            self.add_paths([Path(selected)])

    def add_paths(self, paths):
        previous = len(self.paths)
        known = {os.path.normcase(str(path)) for path in self.paths.values()}
        try:
            for path in find_inputs(paths):
                key = os.path.normcase(str(path))
                if key in known:
                    continue
                iid = self.files.insert("", "end", values=(path.name, path.parent.name))
                self.paths[iid] = path
                known.add(key)
        except OSError as error:
            self.append_log(str(error))
            self.status.set("部分文件无法读取，详情见转换记录")
        self.update_queue()
        if not self.running and len(self.paths) == previous:
            self.status.set("未找到新的 ASS / SSA 文件")

    def remove(self):
        for iid in self.files.selection():
            del self.paths[iid]
            self.files.delete(iid)
        self.on_selected()
        self.update_queue()

    def on_selected(self, _event=None):
        self.remove_button.configure(state="normal" if self.files.selection() else "disabled")

    def update_queue(self):
        self.file_count.set(f"{len(self.paths)} 个文件")
        if self.follow_source.get():
            self.update_output()
        if not self.running:
            self.start.configure(state="normal" if self.paths else "disabled")
            self.status.set("准备转换" if self.paths else "等待添加字幕")

    def update_output(self):
        if self.follow_source.get():
            self.output.set(folder_summary(self.paths.values()))
            self.output_entry.state(["readonly"])
            self.source_summary.set("自动保存到各字幕所在文件夹")
        else:
            self.output_entry.state(["!readonly"])
            self.output.set(self.manual_location)
            self.source_summary.set("所有选中的字幕使用此目录")
        self.output_entry.xview_moveto(1)

    def toggle_follow(self):
        if self.follow_source.get():
            self.manual_location = self.output.get()
        self.update_output()

    def browse_output(self):
        start = (next(iter(self.paths.values())).parent if self.paths else Path.home())
        if not self.follow_source.get() and self.output.get().strip():
            candidate = Path(self.output.get().strip()).expanduser()
            if candidate.is_dir():
                start = candidate
        selected = filedialog.askdirectory(initialdir=str(start), parent=self.root)
        if selected:
            self.manual_location = selected
            self.follow_source.set(False)
            self.update_output()

    def browse_fonts(self):
        selected = filedialog.askdirectory(title="选择额外字体文件夹", parent=self.root)
        if selected:
            self.fonts.set(selected)

    def open_output(self):
        if self.follow_source.get():
            selected = self.files.selection()
            source = self.paths.get(selected[0]) if selected else next(iter(self.paths.values()), None)
            path = source.parent if source else None
        else:
            value = self.output.get().strip()
            path = Path(value).expanduser() if value else None
        if path and path.is_dir():
            os.startfile(path)
        else:
            messagebox.showinfo("保存位置", "请选择字幕或设置输出目录。", parent=self.root)

    def begin(self):
        if self.running or not self.paths:
            return
        follow = self.follow_source.get()
        manual = self.output.get().strip() if not follow else ""
        if not (follow or manual) or not (self.sup.get() or self.vobsub.get()):
            messagebox.showerror("输出设置", "请设置输出目录，并勾选至少一种输出格式。", parent=self.root)
            return
        try:
            size = parse_size(self.size.get()) if self.size.get().strip() else None
        except ValueError as error:
            messagebox.showerror("尺寸设置", str(error), parent=self.root)
            return
        paths = tuple(self.paths.values())
        fonts = self.fonts.get().strip()
        output = paths[0].parent if follow else Path(manual).expanduser()
        options = Options(output, self.fps.get(), size, Path(fonts).expanduser() if fonts else None,
                          self.sup.get(), self.vobsub.get())
        self.running = True
        self.start.configure(state="disabled")
        self.progress = 0
        self.progress_maximum = len(paths)
        self.draw_progress()
        self.append_log(f"开始处理 {len(paths)} 个字幕")
        Thread(target=self.convert_batch, args=(paths, options, follow)).start()

    def convert_batch(self, paths, options, follow):
        failed = 0
        for index, path in enumerate(paths, 1):
            self.events.put(("status", f"正在转换 {index} / {len(paths)}"))
            settings = replace(options, output=path.parent) if follow else options
            try:
                convert(path, settings, lambda message: self.events.put(("log", message)))
            except Exception as error:
                failed += 1
                self.events.put(("log", f"失败 {path.name}\n{error}"))
            self.events.put(("progress", index))
        self.events.put(("done", (len(paths) - failed, failed)))

    def draw_progress(self):
        self.bar.delete("fill")
        if self.progress:
            width = self.bar.winfo_width() * self.progress / self.progress_maximum
            self.bar.create_rectangle(0, 0, width, 5, fill=ACCENT, outline="", tags="fill")

    def set_page(self, show_records):
        if show_records == self.log_open:
            return
        self.log_open = show_records
        if show_records:
            self.workspace.grid_remove()
            self.drawer.grid()
        else:
            self.drawer.grid_remove()
            self.workspace.grid()
        self.nav_convert.configure(style="Nav.TButton" if show_records else "NavActive.TButton")
        self.nav_log.configure(style="NavActive.TButton" if show_records else "Nav.TButton")

    def append_log(self, message):
        self.log.configure(state="normal")
        self.log.insert("end", message + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def read_events(self):
        while True:
            try:
                kind, value = self.events.get_nowait()
            except Empty:
                break
            if kind == "drop":
                self.add_paths(value)
            elif kind == "log":
                self.append_log(value)
            elif kind == "status":
                self.status.set(value)
            elif kind == "progress":
                self.progress = value
                self.draw_progress()
            else:
                completed, failed = value
                self.running = False
                self.status.set(f"完成 {completed} 个 · 失败 {failed} 个" if failed else f"完成 {completed} 个")
                self.start.configure(state="normal" if self.paths else "disabled")
                if failed and not self.log_open:
                    self.set_page(True)
        self.timer = self.root.after(100, self.read_events)

    def close(self):
        if self.running:
            messagebox.showinfo("转换中", "请等当前批次结束后关闭窗口。", parent=self.root)
        else:
            self.drop.close()
            self.root.after_cancel(self.timer)
            self.root.destroy()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--convert"]:
        from converter import main
        del sys.argv[1]
        raise SystemExit(main())
    window = tk.Tk()
    ConverterWindow(window)
    window.mainloop()
