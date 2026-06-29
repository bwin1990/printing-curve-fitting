"""基于 tkinter 的圆弧补偿桌面界面。"""

from __future__ import annotations

import csv
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .core import ArcFitError, FitConfig, FitResult, SlopeSample, fit_arc, movecirc_parameters


DEFAULT_ROWS = [
    ("Head 1", 137.40, 44.80, 0.00020, 1.0),
    ("Head 2", 99.40, 6.80, 0.00010, 1.0),
    ("Head 3", 61.40, -31.20, 0.00000, 1.0),
    ("Head 4", 23.40, -69.20, -0.00010, 1.0),
    ("Head 5", -14.60, -107.20, -0.00020, 1.0),
]

DEFAULT_FIRST_START = DEFAULT_ROWS[0][1]
DEFAULT_INTERVAL_OFFSETS = tuple(
    (start - DEFAULT_FIRST_START, end - DEFAULT_FIRST_START)
    for _, start, end, _, _ in DEFAULT_ROWS
)


def translated_intervals(first_start: float) -> tuple[tuple[float, float], ...]:
    """Translate all measurement intervals from the first interval's start."""
    return tuple(
        (round(first_start + start_offset, 2), round(first_start + end_offset, 2))
        for start_offset, end_offset in DEFAULT_INTERVAL_OFFSETS
    )


class ArcCompensationApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("圆弧补偿轨迹计算工具")
        self.geometry("1380x860")
        self.minsize(1120, 720)
        self.result: FitResult | None = None
        self.move = None
        self._make_variables()
        self._build_ui()
        self.after(100, self.calculate)

    def _make_variables(self) -> None:
        self.x0 = tk.StringVar(value="137.40")
        self.y0 = tk.StringVar(value="0.0")
        self.slope_mode = tk.StringVar(value="measured")
        self.fit_mode = tk.StringVar(value="interval")
        self.branch = tk.StringVar(value="auto")
        self.compensation = tk.StringVar(value="50")
        self.radius_min = tk.StringVar(value="1000")
        self.radius_max = tk.StringVar(value="100000000")
        self.initial_radius = tk.StringVar(value="50000")
        self.move_xs = tk.StringVar(value="137.40")
        self.move_end_x = tk.StringVar(value="-350")
        self.status = tk.StringVar(value="请输入参数后点击“计算圆弧”")
        self.rows: list[tuple[tk.StringVar, ...]] = []
        for name, start, end, slope, weight in DEFAULT_ROWS:
            self.rows.append((
                tk.StringVar(value=name), tk.StringVar(value=f"{start:.2f}"),
                tk.StringVar(value=f"{end:.2f}"), tk.StringVar(value=f"{slope:.6f}"),
                tk.StringVar(value=f"{weight:g}"),
            ))
        self.rows[0][1].trace_add("write", self._update_intervals)

    def _update_intervals(self, *_args) -> None:
        """Keep all five intervals translated from the first start position."""
        try:
            first_start = float(self.rows[0][1].get().strip())
        except ValueError:
            return
        if not math.isfinite(first_start):
            return
        for row, (start, end) in zip(self.rows, translated_intervals(first_start)):
            if row is not self.rows[0]:
                row[1].set(f"{start:.2f}")
            row[2].set(f"{end:.2f}")

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 15, "bold"))
        style.configure("Section.TLabelframe.Label", font=("Microsoft YaHei UI", 10, "bold"))
        root = ttk.Frame(self, padding=10)
        root.pack(fill="both", expand=True)
        root.columnconfigure(1, weight=1)
        root.rowconfigure(1, weight=1)
        ttk.Label(root, text="圆弧补偿轨迹计算工具", style="Title.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        left = ttk.Frame(root)
        left.grid(row=1, column=0, sticky="nsw", padx=(0, 10))
        right = ttk.Frame(root)
        right.grid(row=1, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self._build_inputs(left)
        self._build_outputs(right)
        ttk.Label(root, textvariable=self.status, anchor="w", relief="sunken").grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0)
        )

    def _entry_row(self, parent, row, label, variable, unit=""):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(parent, textvariable=variable, width=14).grid(row=row, column=1, padx=4, pady=3)
        ttk.Label(parent, text=unit).grid(row=row, column=2, sticky="w")

    def _build_inputs(self, parent: ttk.Frame) -> None:
        fixed = ttk.LabelFrame(parent, text="固定通过点", style="Section.TLabelframe", padding=7)
        fixed.pack(fill="x", pady=(0, 7))
        self._entry_row(fixed, 0, "x0", self.x0, "mm")
        self._entry_row(fixed, 1, "y0", self.y0, "mm")

        samples = ttk.LabelFrame(parent, text="5 个喷头测量区间", style="Section.TLabelframe", padding=7)
        samples.pack(fill="x", pady=(0, 7))
        headers = ("喷头", "X 起点/mm", "X 终点/mm", "输入斜率", "权重")
        for col, text in enumerate(headers):
            ttk.Label(samples, text=text).grid(row=0, column=col, padx=3, pady=2)
        for row_index, variables in enumerate(self.rows, 1):
            for col, variable in enumerate(variables):
                width = 9 if col else 7
                state = "readonly" if col == 2 or (col == 1 and row_index > 1) else "normal"
                ttk.Entry(samples, textvariable=variable, width=width, state=state).grid(
                    row=row_index, column=col, padx=2, pady=2
                )
        ttk.Label(samples, text="只需输入第一段起点，其余区间按现有间距自动平移。",
                  foreground="#555").grid(row=6, column=0, columnspan=5, sticky="w", padx=3, pady=(4, 0))

        options = ttk.LabelFrame(parent, text="拟合设置", style="Section.TLabelframe", padding=7)
        options.pack(fill="x", pady=(0, 7))
        ttk.Label(options, text="斜率含义").grid(row=0, column=0, sticky="w", padx=3, pady=3)
        ttk.Combobox(options, textvariable=self.slope_mode, state="readonly", width=19,
                     values=("measured", "target")).grid(row=0, column=1, columnspan=2, sticky="w")
        ttk.Label(options, text="measured 自动取反").grid(row=0, column=3, sticky="w")
        ttk.Label(options, text="拟合方式").grid(row=1, column=0, sticky="w", padx=3, pady=3)
        ttk.Combobox(options, textvariable=self.fit_mode, state="readonly", width=19,
                     values=("interval", "instantaneous")).grid(row=1, column=1, columnspan=2, sticky="w")
        ttk.Label(options, text="推荐 interval 区间斜率").grid(row=1, column=3, sticky="w")
        ttk.Label(options, text="圆弧分支").grid(row=2, column=0, sticky="w", padx=3, pady=3)
        ttk.Combobox(options, textvariable=self.branch, state="readonly", width=19,
                     values=("auto", "+1", "-1")).grid(row=2, column=1, columnspan=2, sticky="w")
        ttk.Label(options, text="补偿比例").grid(row=3, column=0, sticky="w", padx=3, pady=3)
        ttk.Entry(options, textvariable=self.compensation, width=10).grid(row=3, column=1, sticky="w")
        ttk.Label(options, text="%").grid(row=3, column=2, sticky="w")
        ttk.Label(options, text="首次建议 50%").grid(row=3, column=3, sticky="w")
        ttk.Label(options, text="初始半径").grid(row=4, column=0, sticky="w", padx=3, pady=3)
        ttk.Entry(options, textvariable=self.initial_radius, width=10).grid(row=4, column=1, sticky="w")
        ttk.Label(options, text="R min").grid(row=4, column=2, sticky="e")
        ttk.Entry(options, textvariable=self.radius_min, width=10).grid(row=4, column=3, sticky="w")
        ttk.Label(options, text="R max").grid(row=5, column=2, sticky="e")
        ttk.Entry(options, textvariable=self.radius_max, width=10).grid(row=5, column=3, sticky="w")

        move = ttk.LabelFrame(parent, text="TrioMotion MOVECIRC", style="Section.TLabelframe", padding=7)
        move.pack(fill="x", pady=(0, 7))
        self._entry_row(move, 0, "起点 X", self.move_xs, "mm")
        ttk.Label(move, text="endX").grid(row=1, column=0, sticky="w", padx=4, pady=3)
        ttk.Combobox(move, textvariable=self.move_end_x, state="readonly", width=11,
                     values=("-350", "-300")).grid(row=1, column=1, sticky="w", padx=4)
        ttk.Label(move, text="mm（固定二选一）").grid(row=1, column=2, columnspan=2, sticky="w")

        buttons = ttk.Frame(parent)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="计算圆弧", command=self.calculate).pack(side="left", padx=(0, 5))
        ttk.Button(buttons, text="导入 CSV", command=self.import_csv).pack(side="left", padx=5)
        ttk.Button(buttons, text="导出结果", command=self.export_csv).pack(side="left", padx=5)

    def _build_outputs(self, parent: ttk.Frame) -> None:
        summary = ttk.LabelFrame(parent, text="计算结果", style="Section.TLabelframe", padding=7)
        summary.grid(row=0, column=0, sticky="ew", pady=(0, 7))
        summary.columnconfigure(0, weight=1)
        self.summary_text = tk.Text(summary, height=8, wrap="word", font=("Consolas", 10))
        self.summary_text.grid(row=0, column=0, sticky="ew")
        self.summary_text.configure(state="disabled")

        notebook = ttk.Notebook(parent)
        notebook.grid(row=1, column=0, sticky="nsew")
        table_tab = ttk.Frame(notebook, padding=5)
        trajectory_tab = ttk.Frame(notebook)
        slope_tab = ttk.Frame(notebook)
        command_tab = ttk.Frame(notebook, padding=7)
        notebook.add(table_tab, text="拟合表")
        notebook.add(trajectory_tab, text="轨迹图")
        notebook.add(slope_tab, text="斜率与残差")
        notebook.add(command_tab, text="MOVECIRC")
        self._build_table(table_tab)
        self.trajectory_canvas = tk.Canvas(trajectory_tab, bg="white", highlightthickness=0)
        self.trajectory_canvas.pack(fill="both", expand=True)
        self.slope_canvas = tk.Canvas(slope_tab, bg="white", highlightthickness=0)
        self.slope_canvas.pack(fill="both", expand=True)
        self.command_text = tk.Text(command_tab, wrap="word", font=("Consolas", 11))
        self.command_text.pack(fill="both", expand=True)
        ttk.Button(command_tab, text="复制 direction=0 命令", command=lambda: self.copy_command(0)).pack(side="left", pady=5)
        ttk.Button(command_tab, text="复制 direction=1 命令", command=lambda: self.copy_command(1)).pack(side="left", padx=8, pady=5)
        self.trajectory_canvas.bind("<Configure>", lambda _: self.draw_plots())
        self.slope_canvas.bind("<Configure>", lambda _: self.draw_plots())

    def _build_table(self, parent: ttk.Frame) -> None:
        parent.rowconfigure(0, weight=1)
        parent.columnconfigure(0, weight=1)
        columns = ("name", "mid", "input", "target", "fitted", "residual", "expected")
        self.table = ttk.Treeview(parent, columns=columns, show="headings")
        labels = ("喷头", "X 中点", "输入斜率", "目标斜率", "拟合斜率", "残差", "补偿后预期")
        widths = (70, 90, 105, 105, 105, 105, 110)
        for key, label, width in zip(columns, labels, widths):
            self.table.heading(key, text=label)
            self.table.column(key, width=width, anchor="center")
        self.table.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=self.table.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)

    @staticmethod
    def _number(variable: tk.StringVar, label: str) -> float:
        try:
            value = float(variable.get().strip())
        except ValueError as exc:
            raise ArcFitError(f"{label} 不是有效数字。") from exc
        if not math.isfinite(value):
            raise ArcFitError(f"{label} 必须是有限数字。")
        return value

    def _config(self) -> FitConfig:
        samples = []
        for index, row in enumerate(self.rows, 1):
            samples.append(SlopeSample(
                name=row[0].get().strip() or f"Head {index}",
                x_start=self._number(row[1], f"Head {index} X 起点"),
                x_end=self._number(row[2], f"Head {index} X 终点"),
                input_slope=self._number(row[3], f"Head {index} 斜率"),
                weight=self._number(row[4], f"Head {index} 权重"),
            ))
        branch_text = self.branch.get()
        branch = "auto" if branch_text == "auto" else int(branch_text)
        return FitConfig(
            x0=self._number(self.x0, "x0"), y0=self._number(self.y0, "y0"),
            samples=tuple(samples), slope_mode=self.slope_mode.get(),
            fit_mode=self.fit_mode.get(), branch=branch,
            compensation_ratio=self._number(self.compensation, "补偿比例") / 100.0,
            initial_radius=self._number(self.initial_radius, "初始半径"),
            radius_min=self._number(self.radius_min, "最小半径"),
            radius_max=self._number(self.radius_max, "最大半径"),
        )

    def calculate(self) -> None:
        try:
            self.result = fit_arc(self._config())
            self.move = movecirc_parameters(
                self.result, self._number(self.move_xs, "MOVECIRC 起点 X"),
                self._number(self.move_end_x, "MOVECIRC endX"),
            )
            self._show_result()
            self.status.set("计算完成。MOVECIRC direction 必须在设备上低速空跑确认。")
        except (ArcFitError, OverflowError) as exc:
            self.status.set(f"计算失败：{exc}")
            messagebox.showerror("计算失败", str(exc), parent=self)

    def _show_result(self) -> None:
        assert self.result is not None and self.move is not None
        r = self.result
        warnings = "\n".join(f"警告：{w}" for w in r.warnings) or "警告：无"
        text = (
            f"圆心: xc={r.xc:.9f} mm, yc={r.yc:.9f} mm    "
            f"半径 R={r.radius:.9f} mm    q={r.q:+d}\n"
            f"加权 Loss={r.loss:.6e}    RMSE={r.rmse_slope:.6e}    "
            f"最大残差={r.max_abs_residual:.6e}\n"
            f"固定点误差={r.fixed_point_error:.3e} mm（严格通过）\n{warnings}"
        )
        self.summary_text.configure(state="normal")
        self.summary_text.delete("1.0", "end")
        self.summary_text.insert("1.0", text)
        self.summary_text.configure(state="disabled")
        for item in self.table.get_children():
            self.table.delete(item)
        for point in r.points:
            expected = "-" if point.expected_print_slope is None else f"{point.expected_print_slope:.8f}"
            self.table.insert("", "end", values=(
                point.name, f"{point.x_mid:.3f}", f"{point.input_slope:.8f}",
                f"{point.target_slope:.8f}", f"{point.fitted_slope:.8f}",
                f"{point.residual:.3e}", expected,
            ))
        direction = "顺时针" if self.move.clockwise else "逆时针"
        command_text = (
            f"起点: ({self.move.xs:.6f}, {self.move.ys:.6f}) mm\n"
            f"终点: ({self.move.xe:.6f}, {self.move.ye:.6f}) mm\n"
            f"几何方向: {direction}\n\n"
            f"候选命令（direction=0）:\n{self.move.command_direction_0}\n\n"
            f"候选命令（direction=1）:\n{self.move.command_direction_1}\n\n"
            "重要：0/1 与顺逆时针的映射取决于控制器型号/固件和 BASE 轴顺序。\n"
            "请先低速空跑验证；若 Y 补偿方向相反，立即停止并切换 0/1。"
        )
        self.command_text.delete("1.0", "end")
        self.command_text.insert("1.0", command_text)
        self.draw_plots()

    def draw_plots(self) -> None:
        if self.result is None:
            return
        self._draw_trajectory()
        self._draw_slopes()

    @staticmethod
    def _map(value, low, high, pixel_low, pixel_high):
        if high == low:
            return (pixel_low + pixel_high) / 2
        return pixel_low + (value - low) * (pixel_high - pixel_low) / (high - low)

    def _draw_trajectory(self) -> None:
        canvas = self.trajectory_canvas
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 300), max(canvas.winfo_height(), 200)
        r = self.result
        assert r is not None
        xs = [r.x0] + [v for p in r.points for v in (p.x_start, p.x_end)]
        if self.move:
            xs.extend((self.move.xs, self.move.xe))
        xmin, xmax = min(xs), max(xs)
        pad_x = max(1.0, (xmax - xmin) * 0.05)
        xmin, xmax = xmin - pad_x, xmax + pad_x
        curve_x = [xmin + (xmax - xmin) * i / 300 for i in range(301)]
        try:
            curve_y = [r.y(x) for x in curve_x]
        except ArcFitError:
            return
        ymin, ymax = min(curve_y), max(curve_y)
        pad_y = max(1e-6, (ymax - ymin) * 0.15)
        ymin, ymax = ymin - pad_y, ymax + pad_y
        left, top, right, bottom = 65, 25, width - 25, height - 45
        canvas.create_rectangle(left, top, right, bottom, outline="#888")
        coords = []
        for x, y in zip(curve_x, curve_y):
            coords.extend((self._map(x, xmin, xmax, left, right), self._map(y, ymin, ymax, bottom, top)))
        canvas.create_line(*coords, fill="#0068b5", width=2)
        for p in r.points:
            x, y = p.x_mid, r.y(p.x_mid)
            px, py = self._map(x, xmin, xmax, left, right), self._map(y, ymin, ymax, bottom, top)
            canvas.create_line(px, top, px, bottom, fill="#dddddd", dash=(3, 3))
            canvas.create_oval(px - 4, py - 4, px + 4, py + 4, fill="#f39c12", outline="")
            canvas.create_text(px, py - 12, text=p.name, font=("Arial", 8))
        p0x = self._map(r.x0, xmin, xmax, left, right)
        p0y = self._map(r.y0, ymin, ymax, bottom, top)
        canvas.create_oval(p0x - 5, p0y - 5, p0x + 5, p0y + 5, fill="#d62728", outline="")
        canvas.create_text(p0x, p0y + 15, text="固定点", fill="#d62728")
        canvas.create_text(width / 2, height - 12, text="X / mm")
        canvas.create_text(15, height / 2, text="Y / mm", angle=90)
        canvas.create_text(left, bottom + 16, text=f"{xmin:.1f}", anchor="w")
        canvas.create_text(right, bottom + 16, text=f"{xmax:.1f}", anchor="e")
        canvas.create_text(left - 5, top, text=f"{ymax:.6f}", anchor="e")
        canvas.create_text(left - 5, bottom, text=f"{ymin:.6f}", anchor="e")

    def _draw_slopes(self) -> None:
        canvas = self.slope_canvas
        canvas.delete("all")
        width, height = max(canvas.winfo_width(), 300), max(canvas.winfo_height(), 240)
        r = self.result
        assert r is not None
        points = sorted(r.points, key=lambda p: p.x_mid)
        xs = [p.x_mid for p in points]
        values = [v for p in points for v in (p.target_slope, p.fitted_slope)]
        residuals = [p.residual for p in points]
        xmin, xmax = min(xs), max(xs)
        xpad = max(1.0, (xmax - xmin) * 0.1)
        xmin, xmax = xmin - xpad, xmax + xpad
        vmax = max(1e-8, max(abs(v) for v in values)) * 1.25
        rmax = max(1e-10, max(abs(v) for v in residuals)) * 1.35
        left, right = 70, width - 25
        top1, bottom1 = 25, height * 0.58
        top2, bottom2 = height * 0.69, height - 42
        for top, bottom in ((top1, bottom1), (top2, bottom2)):
            canvas.create_rectangle(left, top, right, bottom, outline="#888")
            zero = (top + bottom) / 2
            canvas.create_line(left, zero, right, zero, fill="#bbb")
        for p in points:
            px = self._map(p.x_mid, xmin, xmax, left, right)
            ty = self._map(p.target_slope, -vmax, vmax, bottom1, top1)
            fy = self._map(p.fitted_slope, -vmax, vmax, bottom1, top1)
            canvas.create_oval(px - 5, ty - 5, px + 5, ty + 5, fill="#d62728", outline="")
            canvas.create_rectangle(px - 4, fy - 4, px + 4, fy + 4, fill="#0068b5", outline="")
            ry = self._map(p.residual, -rmax, rmax, bottom2, top2)
            zero = self._map(0, -rmax, rmax, bottom2, top2)
            canvas.create_rectangle(px - 7, min(ry, zero), px + 7, max(ry, zero), fill="#f39c12", outline="")
            canvas.create_text(px, bottom2 + 14, text=f"{p.x_mid:.1f}", font=("Arial", 8))
        canvas.create_text(left, 10, anchor="w", text="● 目标斜率    ■ 拟合斜率", fill="#333")
        canvas.create_text(left, top2 - 10, anchor="w", text="残差")
        canvas.create_text(width / 2, height - 10, text="X 中点 / mm")
        canvas.create_text(left - 6, top1, anchor="e", text=f"{vmax:.2e}")
        canvas.create_text(left - 6, bottom1, anchor="e", text=f"{-vmax:.2e}")
        canvas.create_text(left - 6, top2, anchor="e", text=f"{rmax:.2e}")
        canvas.create_text(left - 6, bottom2, anchor="e", text=f"{-rmax:.2e}")

    def copy_command(self, direction: int) -> None:
        if self.move is None:
            return
        command = self.move.command_direction_0 if direction == 0 else self.move.command_direction_1
        self.clipboard_clear()
        self.clipboard_append(command)
        self.status.set(f"已复制 direction={direction} 命令。")

    def import_csv(self) -> None:
        path = filedialog.askopenfilename(parent=self, filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", newline="", encoding="utf-8-sig") as file:
                rows = list(csv.DictReader(file))
            if len(rows) != 5:
                raise ArcFitError("CSV 必须包含恰好 5 行喷头数据。")
            for variables, data in zip(self.rows, rows):
                keys = ("name", "x_start", "x_end", "input_slope", "weight")
                for variable, key in zip(variables, keys):
                    variable.set(data[key])
            self._update_intervals()
            self.status.set(f"已导入：{path}")
            self.calculate()
        except (OSError, KeyError, ArcFitError) as exc:
            messagebox.showerror("导入失败", str(exc), parent=self)

    def export_csv(self) -> None:
        if self.result is None or self.move is None:
            messagebox.showwarning("没有结果", "请先计算圆弧。", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv",
                                            filetypes=[("CSV 文件", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(("xc", "yc", "R", "q", "loss", "rmse", "max_residual"))
                writer.writerow((self.result.xc, self.result.yc, self.result.radius, self.result.q,
                                 self.result.loss, self.result.rmse_slope, self.result.max_abs_residual))
                writer.writerow(())
                writer.writerow(("name", "x_start", "x_end", "x_mid", "input_slope", "target_slope",
                                 "fitted_slope", "residual", "expected_print_slope"))
                for p in self.result.points:
                    writer.writerow((p.name, p.x_start, p.x_end, p.x_mid, p.input_slope,
                                     p.target_slope, p.fitted_slope, p.residual, p.expected_print_slope))
                writer.writerow(())
                writer.writerow(("MOVECIRC direction=0", self.move.command_direction_0))
                writer.writerow(("MOVECIRC direction=1", self.move.command_direction_1))
            self.status.set(f"已导出：{path}")
        except OSError as exc:
            messagebox.showerror("导出失败", str(exc), parent=self)


def main() -> None:
    app = ArcCompensationApp()
    app.mainloop()


if __name__ == "__main__":
    main()
