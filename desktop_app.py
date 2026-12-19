"""RoboPower 桌面入口。流程状态和日志来自真实的本机子进程。"""
from __future__ import annotations

import json
import math
import os
import queue
import subprocess
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import quick_start as core


BG = "#0b1220"
PANEL = "#121d2d"
PANEL_ALT = "#172438"
TEXT = "#eef4fb"
MUTED = "#9bacbf"
ACCENT = "#42d6c4"
BLUE = "#69a9ff"
GREEN = "#63d7a4"
ORANGE = "#f1bc69"
RED = "#ff7e84"


class RoboPowerDesktop:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("RoboPower · 机器人分电板（外骨骼应用）")
        screen_width = root.winfo_screenwidth()
        screen_height = root.winfo_screenheight()
        window_width = min(1380, max(1040, screen_width - 80))
        window_height = min(840, max(700, screen_height - 80))
        self.root.geometry(
            f"{window_width}x{window_height}"
            f"+{max(0, (screen_width - window_width) // 2)}"
            f"+{max(0, (screen_height - window_height) // 2)}"
        )
        self.root.minsize(min(1040, window_width), min(700, window_height))
        self.root.configure(bg=BG)

        self.events: queue.Queue[tuple] = queue.Queue()
        self.running = False
        self.selected_spec = core.DEFAULT_SPEC
        self.current_phase = -1
        self.active_operation = "generate"
        self.phase_titles = ["参数与环境", "生成原生工程", "网表与评审", "完成归档"]
        self.phase_labels: list[tuple[tk.Label, tk.Label, tk.Frame]] = []
        self.path_value = tk.StringVar(value="选择一个操作开始")
        self.task_value = tk.StringVar(value="待命")
        self.spec_value = tk.StringVar(value=str(self.selected_spec.relative_to(core.ROOT)))
        self.parameter_value = tk.StringVar(value="读取配置中")
        self.preview_image: tk.PhotoImage | None = None
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self.configure_styles()
        self.build_layout()
        self.refresh_config_summary()
        self.refresh_latest_result()
        self.refresh_preview()
        self.log("已就绪。可生成评审包，或查看最近一次生成的原理图。")
        self.root.after(120, self.poll_events)

    def configure_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "RP.Horizontal.TProgressbar",
            troughcolor=PANEL_ALT,
            background=ACCENT,
            bordercolor=PANEL_ALT,
            lightcolor=ACCENT,
            darkcolor=ACCENT,
        )
        style.configure(
            "RP.TButton",
            font=("Segoe UI", 10),
            padding=(12, 9),
            background=PANEL_ALT,
            foreground=TEXT,
            borderwidth=0,
        )
        style.map("RP.TButton", background=[("active", "#233750")])
        style.configure(
            "RP.Accent.TButton",
            font=("Segoe UI Semibold", 10),
            padding=(14, 11),
            background="#117e78",
            foreground="#ffffff",
            borderwidth=0,
        )
        style.map("RP.Accent.TButton", background=[("active", "#159b91")])
        style.configure("RP.TNotebook", background=PANEL, borderwidth=0)
        style.configure(
            "RP.TNotebook.Tab", background=PANEL_ALT, foreground=MUTED,
            padding=(13, 7), font=("Segoe UI", 9),
        )
        style.map(
            "RP.TNotebook.Tab",
            background=[("selected", PANEL)], foreground=[("selected", TEXT)],
        )

    def card(self, parent: tk.Widget, **kwargs) -> tk.Frame:
        return tk.Frame(parent, bg=PANEL, highlightthickness=1,
                        highlightbackground="#25344a", **kwargs)

    def build_layout(self) -> None:
        shell = tk.Frame(self.root, bg=BG, padx=20, pady=6)
        shell.pack(fill="both", expand=True)

        header = tk.Frame(shell, bg=BG)
        header.pack(fill="x", pady=(0, 12))
        title_area = tk.Frame(header, bg=BG)
        title_area.pack(side="left", fill="x", expand=True)
        tk.Label(title_area, text="RoboPower", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 22)).pack(anchor="w")
        tk.Label(title_area, text="机器人分电板设计工具  /  外骨骼应用  /  Rev D2",
                 bg=BG, fg=MUTED, font=("Segoe UI", 10)).pack(anchor="w", pady=(2, 0))
        tk.Label(header, text="本地运行  ·  工程评审模式", bg="#15323a", fg=ACCENT,
                 font=("Segoe UI Semibold", 10), padx=13, pady=8).pack(side="right", anchor="n")

        notice = tk.Frame(shell, bg="#382e20", padx=12, pady=4)
        notice.pack(fill="x", pady=(0, 10))
        tk.Label(notice, text="!", bg="#382e20", fg=ORANGE,
                 font=("Segoe UI Semibold", 14)).pack(side="left", padx=(0, 9))
        tk.Label(notice,
                 text="生成结果仅用于设计评审。载流、保护动作、回馈吸收及外骨骼整机与穿戴安全仍需实物验证。",
                 bg="#382e20", fg="#f2d7a5", anchor="w").pack(side="left", fill="x", expand=True)

        body = tk.Frame(shell, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=4, uniform="columns")
        body.columnconfigure(1, weight=6, uniform="columns")
        body.rowconfigure(0, weight=1)

        self.build_left_panel(body)
        self.build_right_panel(body)

        footer = tk.Frame(shell, bg=BG)
        footer.pack(fill="x", pady=(8, 0))
        tk.Label(footer, textvariable=self.path_value, bg=BG, fg=MUTED,
                 font=("Consolas", 8), anchor="w", wraplength=1000
                 ).pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="查看工作流程", style="RP.TButton",
                   command=self.show_workflow).pack(side="right")

    def build_left_panel(self, parent: tk.Widget) -> None:
        left = tk.Frame(parent, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_columnconfigure(0, weight=1)

        config_card = self.card(left, padx=14, pady=12)
        config_card.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(config_card, text="当前参数", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 14)).pack(anchor="w")
        tk.Label(config_card, textvariable=self.spec_value, bg=PANEL, fg=BLUE,
                 font=("Consolas", 9), anchor="w").pack(fill="x", pady=(6, 10))
        tk.Label(config_card, textvariable=self.parameter_value, bg=PANEL, fg=MUTED,
                 justify="left", anchor="w", font=("Segoe UI", 10),
                 wraplength=330).pack(fill="x", pady=(0, 12))
        self.spec_button = ttk.Button(config_card, text="选择 Rev D 参数文件", style="RP.TButton",
                                      command=self.choose_spec)
        self.spec_button.pack(anchor="w")

        action_card = self.card(left, padx=14, pady=13)
        action_card.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        tk.Label(action_card, text="常用操作", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 13)).grid(
                     row=0, column=0, columnspan=2, sticky="w", pady=(0, 9))
        action_card.grid_columnconfigure(0, weight=1, uniform="action")
        action_card.grid_columnconfigure(1, weight=1, uniform="action")
        self.build_button = ttk.Button(
            action_card, text="生成 Rev D2 评审包", style="RP.Accent.TButton",
            command=self.start_build,
        )
        self.build_button.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 6))
        self.open_button = ttk.Button(
            action_card, text="打开已有嘉立创工程", style="RP.TButton",
            command=self.select_and_open_project,
        )
        self.open_button.grid(row=2, column=0, sticky="ew", padx=(0, 3), pady=3)
        self.verify_button = ttk.Button(
            action_card, text="离线复核已有评审包", style="RP.TButton",
            command=self.select_and_verify_package,
        )
        self.verify_button.grid(row=2, column=1, sticky="ew", padx=(3, 0), pady=3)
        self.output_button = ttk.Button(
            action_card, text="打开最近结果目录", style="RP.TButton",
            command=self.open_latest_directory,
        )
        self.output_button.grid(row=3, column=0, sticky="ew", padx=(0, 3), pady=3)
        self.schematic_button = ttk.Button(
            action_card, text="预览最近原理图", style="RP.TButton",
            command=self.preview_latest_schematic,
        )
        self.schematic_button.grid(row=3, column=1, sticky="ew", padx=(3, 0), pady=3)
        self.board_pdf_button = ttk.Button(
            action_card, text="打开 PCB 评审 PDF", style="RP.TButton",
            command=lambda: self.open_latest_asset("board.pdf"),
        )
        self.board_pdf_button.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(3, 0))

        latest_card = self.card(left, padx=14, pady=11)
        latest_card.grid(row=2, column=0, sticky="ew")
        tk.Label(latest_card, text="最近结果", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 7))
        self.latest_value = tk.Label(latest_card, text="还没有结果", bg=PANEL, fg=MUTED,
                                     justify="left", anchor="w", wraplength=330,
                                     font=("Consolas", 9))
        self.latest_value.pack(fill="x")

    def build_right_panel(self, parent: tk.Widget) -> None:
        right = tk.Frame(parent, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(2, weight=1)

        flow = self.card(right, padx=12, pady=8)
        flow.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        tk.Label(flow, text="设计流程", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 12)).pack(anchor="w", pady=(0, 6))
        steps = tk.Frame(flow, bg=PANEL)
        steps.pack(fill="x")
        titles = ("参数与环境", "生成原生工程", "网表与评审", "完成归档")
        for index, title in enumerate(titles):
            item = tk.Frame(steps, bg=PANEL, width=120)
            item.pack(side="left", fill="x", expand=True)
            badge = tk.Label(item, text=f"0{index + 1}", bg=PANEL_ALT, fg=MUTED,
                             font=("Segoe UI Semibold", 10), width=4, pady=5)
            badge.pack(anchor="w")
            caption = tk.Label(item, text=title, bg=PANEL, fg=MUTED,
                               font=("Segoe UI", 9), anchor="w")
            caption.pack(anchor="w", pady=(7, 0))
            self.phase_labels.append((badge, caption, item))
        self.phase_detail = tk.Label(flow, text="待命中。生成操作启动后显示实际运行阶段。",
                                     bg=PANEL, fg=MUTED, anchor="w",
                                     font=("Segoe UI", 9))
        self.phase_detail.pack(fill="x", pady=(8, 0))

        status = self.card(right, padx=12, pady=8)
        status.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.status_dot = tk.Label(status, text="●", bg=PANEL, fg=GREEN,
                                   font=("Segoe UI", 11))
        self.status_dot.pack(side="left", padx=(0, 8))
        tk.Label(status, textvariable=self.task_value, bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 10)).pack(side="left")
        self.progress = ttk.Progressbar(status, mode="indeterminate", length=180,
                                        style="RP.Horizontal.TProgressbar")
        self.progress.pack(side="right", fill="x", expand=True, padx=(18, 0))

        content_card = self.card(right, padx=6, pady=6)
        content_card.grid(row=2, column=0, sticky="nsew", pady=(0, 8))
        content_card.grid_columnconfigure(0, weight=1)
        content_card.grid_rowconfigure(0, weight=1)
        self.content_tabs = ttk.Notebook(content_card, style="RP.TNotebook")
        self.content_tabs.grid(row=0, column=0, sticky="nsew")

        preview_tab = tk.Frame(self.content_tabs, bg=PANEL, padx=12, pady=10)
        preview_tab.grid_columnconfigure(0, weight=1)
        preview_tab.grid_rowconfigure(1, weight=1)
        self.content_tabs.add(preview_tab, text="设计预览")
        preview_header = tk.Frame(preview_tab, bg=PANEL)
        preview_header.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        tk.Label(preview_header, text="最近评审包的原理图", bg=PANEL, fg=TEXT,
                 font=("Segoe UI Semibold", 11)).pack(side="left")
        ttk.Button(preview_header, text="打开原图", style="RP.TButton",
                   command=self.open_latest_schematic).pack(side="right")
        self.preview_area = tk.Frame(
            preview_tab, bg="#f5f7fa", highlightthickness=1,
            highlightbackground="#25344a",
        )
        self.preview_area.grid(row=1, column=0, sticky="nsew")
        self.preview_area.grid_columnconfigure(0, weight=1)
        self.preview_area.grid_rowconfigure(0, weight=1)
        self.preview_label = tk.Label(
            self.preview_area,
            text="尚无原理图预览\n生成评审包后，这里会显示实际导出的工程原理图。",
            bg="#f5f7fa", fg="#526275", justify="center",
            font=("Segoe UI", 11),
        )
        self.preview_label.grid(row=0, column=0, sticky="nsew", padx=10, pady=8)

        log_tab = tk.Frame(self.content_tabs, bg=PANEL, padx=8, pady=8)
        log_tab.grid_columnconfigure(0, weight=1)
        log_tab.grid_rowconfigure(0, weight=1)
        self.content_tabs.add(log_tab, text="运行记录")
        self.log_text = tk.Text(
            log_tab, bg="#0a111c", fg="#c7d5e5", insertbackground=TEXT,
            relief="flat", wrap="word", padx=12, pady=10,
            font=("Consolas", 9), state="disabled",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(log_tab, orient="vertical", command=self.log_text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scrollbar.set)

    def log(self, text: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text.rstrip() + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def set_phase(self, index: int, detail: str) -> None:
        self.current_phase = index
        self.phase_detail.configure(text=detail)
        for number, (badge, caption, _) in enumerate(self.phase_labels):
            caption.configure(text=self.phase_titles[number])
            if number < index:
                badge.configure(bg="#173c38", fg=GREEN)
                caption.configure(fg=GREEN)
            elif number == index:
                badge.configure(bg="#15323a", fg=ACCENT)
                caption.configure(fg=TEXT)
            else:
                badge.configure(bg=PANEL_ALT, fg=MUTED)
                caption.configure(fg=MUTED)

    def refresh_config_summary(self) -> None:
        try:
            spec = json.loads(self.selected_spec.read_text(encoding="utf-8-sig"))
            battery = spec.get("battery", {})
            self.parameter_value.set(
                f"{battery.get('series', '?')}S  ·  {spec.get('voltage', '?')} V\n"
                f"{battery.get('capacity_ah', '?')} Ah  ·  电池预算 {battery.get('budget_a', '?')} A\n"
                f"{spec.get('branches', '?')} 路输出  ·  {spec.get('assembly_profile', '未设置工艺')}"
            )
        except (OSError, json.JSONDecodeError, AttributeError) as exc:
            self.parameter_value.set(f"配置暂时无法读取\n{exc}")

    def choose_spec(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择 Rev D 参数 JSON",
            initialdir=str(core.ROOT / "examples"),
            filetypes=(("JSON 配置", "*.json"), ("所有文件", "*.*")),
        )
        if path:
            try:
                selected = Path(path)
                core.validate_rev_d_spec(selected)
                self.selected_spec = selected
            except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
                messagebox.showerror("配置读取失败", str(exc), parent=self.root)
                return
            self.spec_value.set(str(self.selected_spec))
            self.refresh_config_summary()

    def start_build(self) -> None:
        if self.running:
            return
        confirm = messagebox.askyesno(
            "生成设计评审包",
            "这会调用嘉立创专业版并运行原理图、PCB 与评审导出流程。\n\n"
            "确认当前有足够空闲资源后继续。结果仅供设计评审，不能作为投产、外骨骼装机或穿戴放行。",
            parent=self.root,
        )
        if not confirm:
            return
        self.active_operation = "generate"
        self.phase_titles = ["参数与环境", "生成原生工程", "网表与评审", "完成归档"]
        self.set_phase(-1, "准备生成 Rev D2 评审包")
        spec_path = self.selected_spec
        self.start_operation("生成 Rev D2 评审包", lambda: self.build_worker(spec_path))

    def build_worker(self, spec_path: Path) -> None:
        self.events.put(("phase", 0, "检查参数和嘉立创专业版连接"))
        self.events.put(("log", f"读取配置 {spec_path}"))
        try:
            core.validate_rev_d_spec(spec_path)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.events.put(("done", False, f"参数预检未通过。{exc}"))
            return
        self.events.put(("log", "Rev D2 参数与接口规则检查通过。"))
        cli = core.lceda_cli()
        if not cli:
            self.events.put(("done", False, "没有找到嘉立创 CLI。"))
            return
        ready, detail = core.check_eda(cli)
        self.events.put(("log", detail))
        if not ready:
            self.events.put(("done", False, detail))
            return

        core.OUT.mkdir(parents=True, exist_ok=True)
        destination = core.next_output_path()
        self.events.put(("path", str(destination)))
        command = core.build_review_command(spec_path, destination)
        environment = os.environ.copy()
        environment["LCEDA_EXE"] = cli
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONUNBUFFERED"] = "1"
        self.events.put(("phase", 1, "正在生成并回读嘉立创原生工程"))
        self.events.put(("log", "开始生成双路 Rev D2 工程。"))
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            process = subprocess.Popen(
                command, cwd=core.ROOT, env=environment,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=creationflags,
            )
            assert process.stdout is not None
            for line in process.stdout:
                line = line.rstrip()
                if line.endswith(("schematic.png", "schematic.svg")) or "schematic.png " in line:
                    self.events.put(("phase", 2, "正在导出并核对评审文件"))
                if line:
                    self.events.put(("log", line))
            return_code = process.wait()
        except OSError as exc:
            self.events.put(("done", False, str(exc)))
            return
        self.events.put(("done", return_code == 0,
                         str(destination) if return_code == 0 else f"构建失败，退出码 {return_code}"))

    def start_operation(self, title: str, worker) -> None:
        self.running = True
        self.task_value.set(title)
        self.status_dot.configure(fg=ORANGE)
        self.content_tabs.select(1)
        self.progress.start(12)
        self.set_buttons_enabled(False)

        def run_guarded() -> None:
            try:
                worker()
            except Exception as exc:
                self.events.put(("log", traceback.format_exc()))
                self.events.put(("done", False, str(exc)))

        threading.Thread(target=run_guarded, daemon=True).start()

    def start_verify(self, package: Path) -> None:
        if self.running:
            return
        self.active_operation = "verify"
        self.phase_titles = ["选择评审包", "读取清单", "校验文件", "完成复核"]
        self.set_phase(-1, "准备执行离线复核")
        self.path_value.set(str(package))
        self.start_operation("离线复核评审包", lambda: self.verify_worker(package))

    def verify_worker(self, package: Path) -> None:
        self.events.put(("phase", 0, "正在验证文件完整性和评审记录"))
        self.events.put(("log", f"复核 {package}"))
        command = [str(core.ROOT / "build_review.py"), str(package), "--offline-check"]
        process_command = [core.python_console_executable(), *command]
        environment = os.environ.copy()
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONUNBUFFERED"] = "1"
        try:
            creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            process = subprocess.Popen(
                process_command, cwd=core.ROOT, env=environment,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, encoding="utf-8", errors="replace", bufsize=1,
                creationflags=creationflags,
            )
            self.events.put(("phase", 2, "正在执行文件与哈希复核"))
            assert process.stdout is not None
            for line in process.stdout:
                if line.strip():
                    self.events.put(("log", line.rstrip()))
            return_code = process.wait()
        except OSError as exc:
            self.events.put(("done", False, str(exc)))
            return
        self.events.put(("done", return_code == 0,
                         str(package) if return_code == 0 else f"离线复核失败，退出码 {return_code}"))

    def poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "log":
                    self.log(event[1])
                elif kind == "phase":
                    self.set_phase(event[1], event[2])
                elif kind == "path":
                    self.path_value.set(event[1])
                elif kind == "done":
                    self.finish_operation(event[1], event[2])
        except queue.Empty:
            pass
        self.root.after(120, self.poll_events)

    def finish_operation(self, succeeded: bool, result: str) -> None:
        self.running = False
        self.progress.stop()
        self.set_buttons_enabled(True)
        if succeeded:
            if self.active_operation == "verify":
                self.set_phase(3, "评审包文件与哈希复核已完成。")
                self.task_value.set("复核通过")
                self.log(f"离线复核通过  {result}")
            else:
                self.set_phase(3, "评审包已生成并归档到本机输出目录。")
                self.task_value.set("生成完成")
                self.log(f"生成完成  {result}")
            self.status_dot.configure(fg=GREEN)
            self.path_value.set(result)
            self.refresh_latest_result()
            self.refresh_preview()
            self.content_tabs.select(0)
        else:
            self.task_value.set("操作未完成")
            self.status_dot.configure(fg=RED)
            self.phase_detail.configure(text="请查看运行记录，根据提示处理后重试。")
            self.log(f"未完成  {result}")
            messagebox.showwarning("操作未完成", result, parent=self.root)

    def set_buttons_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for button in (self.spec_button, self.build_button, self.open_button,
                       self.verify_button, self.output_button, self.schematic_button,
                       self.board_pdf_button):
            button.configure(state=state)

    def choose_item(self, title: str, paths: list[Path]) -> Path | None:
        if not paths:
            messagebox.showinfo(title, "没有找到可用结果。", parent=self.root)
            return None
        dialog = tk.Toplevel(self.root)
        dialog.title(title)
        dialog.configure(bg=BG)
        dialog.geometry("760x390")
        dialog.transient(self.root)
        dialog.grab_set()
        tk.Label(dialog, text=title, bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 14)).pack(anchor="w", padx=18, pady=(16, 8))
        list_area = tk.Frame(dialog, bg=PANEL, padx=8, pady=8)
        list_area.pack(fill="both", expand=True, padx=18, pady=(0, 12))
        listing = tk.Listbox(list_area, bg="#0a111c", fg=TEXT, selectbackground="#176d72",
                             relief="flat", font=("Consolas", 9), activestyle="none")
        listing.pack(side="left", fill="both", expand=True)
        scroll = ttk.Scrollbar(list_area, orient="vertical", command=listing.yview)
        scroll.pack(side="right", fill="y")
        listing.configure(yscrollcommand=scroll.set)
        visible_paths = paths[:40]
        for path in visible_paths:
            try:
                label = path.relative_to(core.ROOT)
            except ValueError:
                label = path
            listing.insert("end", str(label))
        listing.selection_set(0)
        selection: list[Path | None] = [None]

        def accept(_event=None) -> None:
            chosen = listing.curselection()
            if chosen:
                selection[0] = visible_paths[chosen[0]]
                dialog.destroy()

        controls = tk.Frame(dialog, bg=BG)
        controls.pack(fill="x", padx=18, pady=(0, 15))
        ttk.Button(controls, text="取消", style="RP.TButton",
                   command=dialog.destroy).pack(side="right", padx=(8, 0))
        ttk.Button(controls, text="继续", style="RP.Accent.TButton",
                   command=accept).pack(side="right")
        listing.bind("<Double-Button-1>", accept)
        self.root.wait_window(dialog)
        return selection[0]

    def select_and_open_project(self) -> None:
        path = self.choose_item("选择要打开的嘉立创工程", core.project_files())
        if path is None:
            return
        try:
            core.open_path(path)
            self.path_value.set(str(path))
            self.log(f"已请求系统打开工程  {path}")
        except OSError as exc:
            messagebox.showerror("打开失败", f"请在嘉立创专业版中手动打开\n{path}\n\n{exc}",
                                 parent=self.root)

    def select_and_verify_package(self) -> None:
        path = self.choose_item("选择要离线复核的评审包", core.review_packages())
        if path is not None:
            self.start_verify(path)

    def refresh_latest_result(self) -> None:
        packages = core.review_packages()
        projects = core.project_files()
        if packages:
            package = packages[0]
            self.latest_value.configure(text=str(package.relative_to(core.ROOT)), fg=TEXT)
            if self.path_value.get() == "选择一个操作开始":
                self.path_value.set(str(package))
        elif projects:
            project = projects[0]
            self.latest_value.configure(text=str(project.relative_to(core.ROOT)), fg=TEXT)
        else:
            self.latest_value.configure(text="还没有结果", fg=MUTED)

    def open_latest_directory(self) -> None:
        packages = core.review_packages()
        projects = core.project_files()
        target = packages[0] if packages else (projects[0].parent if projects else None)
        if target is None:
            messagebox.showinfo("结果目录", "还没有找到工程或评审包。", parent=self.root)
            return
        try:
            core.open_path(target)
        except OSError as exc:
            messagebox.showerror("打开目录失败", str(exc), parent=self.root)

    def latest_asset(self, filename: str) -> Path | None:
        for package in core.review_packages():
            candidate = package / "exports" / filename
            if candidate.is_file():
                return candidate
        return None

    def open_latest_schematic(self) -> None:
        path = self.latest_asset("schematic.png")
        if path is None:
            messagebox.showinfo("尚无原理图", "最近的评审包中还没有原理图 PNG。", parent=self.root)
            return
        try:
            core.open_path(path)
            self.path_value.set(str(path))
            self.log(f"打开原理图原图  {path}")
        except OSError as exc:
            messagebox.showerror("打开失败", str(exc), parent=self.root)

    def refresh_preview(self) -> None:
        path = self.latest_asset("schematic.png")
        if path is None:
            self.preview_image = None
            self.preview_label.configure(
                image="", text="尚无原理图预览\n生成评审包后，这里会显示实际导出的工程原理图。",
            )
            return
        try:
            original = tk.PhotoImage(file=str(path))
        except tk.TclError as exc:
            self.preview_image = None
            self.preview_label.configure(image="", text=f"原理图预览加载失败\n{exc}")
            return
        scale = max(1, math.ceil(max(original.width() / 560, original.height() / 320)))
        self.preview_image = original.subsample(scale, scale) if scale > 1 else original
        self.preview_label.configure(
            image=self.preview_image,
            text=f"{path.parent.parent.name}  ·  原理图 PNG",
            compound="top", font=("Segoe UI", 9), fg="#526275",
        )

    def open_latest_asset(self, filename: str) -> None:
        path = self.latest_asset(filename)
        if path is None:
            messagebox.showinfo("尚无预览", f"最近的评审包中还没有 {filename}。", parent=self.root)
            return
        try:
            core.open_path(path)
            self.path_value.set(str(path))
            self.log(f"打开评审资料  {path}")
        except OSError as exc:
            messagebox.showerror("打开失败", str(exc), parent=self.root)

    def preview_latest_schematic(self) -> None:
        path = self.latest_asset("schematic.png")
        if path is None:
            messagebox.showinfo("尚无预览", "最近的评审包中还没有原理图 PNG。", parent=self.root)
            return
        try:
            original = tk.PhotoImage(file=str(path))
        except tk.TclError as exc:
            messagebox.showerror("预览加载失败", str(exc), parent=self.root)
            return

        scale = max(1, math.ceil(max(original.width() / 980, original.height() / 620)))
        preview = original.subsample(scale, scale) if scale > 1 else original
        window = tk.Toplevel(self.root)
        window.title(f"原理图预览 · {path.parent.parent.name}")
        window.geometry("1040x720")
        window.configure(bg=BG)
        window.transient(self.root)
        canvas = tk.Canvas(window, bg="#ffffff", highlightthickness=0)
        canvas.pack(side="top", fill="both", expand=True, padx=12, pady=(12, 8))
        canvas.configure(scrollregion=(0, 0, preview.width(), preview.height()))
        canvas.create_image(0, 0, anchor="nw", image=preview)
        horizontal = ttk.Scrollbar(window, orient="horizontal", command=canvas.xview)
        horizontal.pack(side="bottom", fill="x", padx=12)
        vertical = ttk.Scrollbar(canvas, orient="vertical", command=canvas.yview)
        vertical.pack(side="right", fill="y")
        canvas.configure(xscrollcommand=horizontal.set, yscrollcommand=vertical.set)
        controls = tk.Frame(window, bg=BG)
        controls.pack(side="bottom", fill="x", padx=12, pady=10)
        tk.Label(controls, text=f"{original.width()} × {original.height()} px  ·  {path}",
                 bg=BG, fg=MUTED, anchor="w", font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True)
        ttk.Button(controls, text="用系统看图打开原图", style="RP.TButton",
                   command=lambda: core.open_path(path)).pack(side="right")
        window.preview_image = preview
        window.original_image = original
        self.path_value.set(str(path))

    def show_workflow(self) -> None:
        messagebox.showinfo(
            "RoboPower 工作流程",
            "1 读取所选 Rev D 参数配置\n"
            "2 检查嘉立创专业版连接并生成原生工程\n"
            "3 回读网络与 DRC，导出 BOM、线束和工艺资料\n"
            "4 复核并保存评审文件和硬件待核实项\n\n"
            "界面显示实际子进程输出。RoboPower 是本地设计工具，不会自主决策。",
            parent=self.root,
        )

    def on_close(self) -> None:
        if self.running:
            messagebox.showwarning(
                "任务正在运行",
                "为避免工程文件不完整，请等当前生成或复核结束后再关闭窗口。",
                parent=self.root,
            )
            return
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    RoboPowerDesktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
