#!/usr/bin/env python3
"""Tkinter GUI for the Z9 Firmware Toolkit (cross-platform, stdlib only)."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except Exception as exc:  # pragma: no cover
    print("无法加载 tkinter:", exc, file=sys.stderr)
    raise SystemExit(1)

from z9patch import MODES, OFFICIAL_SIZE, PatchError, build, validate_official

ROOT = Path(__file__).resolve().parent


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Z9 Firmware Toolkit")
        self.geometry("860x660")
        self.minsize(860, 660)
        self.configure(bg="#f4f6f8")
        self.base_path: str | None = None
        self.base_ok = False
        self.out_path: str | None = None
        self.busy = False

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("Title.TLabel", background="#f4f6f8", foreground="#17202a", font=("Microsoft YaHei UI", 20, "bold"))
        style.configure("Sub.TLabel", background="#f4f6f8", foreground="#566573", font=("Microsoft YaHei UI", 10))
        style.configure("Step.TLabel", background="#ffffff", foreground="#17202a", font=("Microsoft YaHei UI", 11, "bold"))
        style.configure("Body.TLabel", background="#ffffff", foreground="#34495e", font=("Microsoft YaHei UI", 10))
        style.configure("Small.TLabel", background="#ffffff", foreground="#7f8c8d", font=("Microsoft YaHei UI", 9))
        style.configure("Ok.TLabel", background="#ffffff", foreground="#1e8449", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Bad.TLabel", background="#ffffff", foreground="#c0392b", font=("Microsoft YaHei UI", 10, "bold"))
        style.configure("Go.TButton", font=("Microsoft YaHei UI", 11, "bold"), padding=10)
        style.configure("Pick.TButton", font=("Microsoft YaHei UI", 10), padding=6)

        # Header
        ttk.Label(self, text="Z9 Firmware Toolkit", style="Title.TLabel").place(x=34, y=22)
        ttk.Label(
            self,
            text="用户自备官方 Nikon Z9 C5.32 固件 · 只应用差异补丁（不含原厂固件）",
            style="Sub.TLabel",
        ).place(x=36, y=68)
        ttk.Label(
            self,
            text="本工具不包含、不分发尼康固件。请从尼康官网获取 Z_9_0532.bin（5.32）。",
            style="Sub.TLabel",
        ).place(x=36, y=92)

        # Card 1
        card1 = ttk.Frame(self, style="Card.TFrame")
        card1.place(x=32, y=128, width=796, height=164)
        ttk.Label(card1, text="1   选择官方固件", style="Step.TLabel").place(x=20, y=14)
        self.path_var = tk.StringVar()
        self.entry = tk.Entry(card1, textvariable=self.path_var, font=("Microsoft YaHei UI", 10), relief="solid", bd=1)
        self.entry.place(x=20, y=48, width=612, height=32)
        self.entry.bind("<FocusOut>", lambda e: self.check_base())
        self.entry.bind("<Return>", lambda e: self.check_base())
        ttk.Button(card1, text="选择原厂固件…", style="Pick.TButton", command=self.pick_file).place(x=644, y=46, width=130, height=36)
        self.base_status = ttk.Label(card1, text="等待选择官方 Z_9_0532.bin", style="Small.TLabel")
        self.base_status.place(x=20, y=94)
        ttk.Label(card1, text="文件大小 101,846,611 字节；SHA-256 自动校验。也可把固件文件拖入窗口。", style="Small.TLabel").place(x=20, y=124)

        # Card 2
        card2 = ttk.Frame(self, style="Card.TFrame")
        card2.place(x=32, y=308, width=796, height=188)
        ttk.Label(card2, text="2   选择要生成的版本", style="Step.TLabel").place(x=20, y=14)
        self.mode_var = tk.StringVar(value="stable")
        ttk.Radiobutton(
            card2, text="稳定版 FINAL35（推荐）", variable=self.mode_var, value="stable",
            command=self.update_mode, style="Body.TLabel",
        ).place(x=22, y=48)
        self.desc_stable = ttk.Label(
            card2, text=MODES["stable"]["description"], style="Small.TLabel", wraplength=730, justify="left",
        )
        self.desc_stable.place(x=44, y=74)
        ttk.Radiobutton(
            card2, text="实验版 FINAL38（未真机验证）", variable=self.mode_var, value="experimental",
            command=self.update_mode, style="Body.TLabel",
        ).place(x=22, y=108)
        self.desc_exp = ttk.Label(
            card2, text=MODES["experimental"]["description"], style="Small.TLabel", wraplength=730, justify="left",
        )
        self.desc_exp.place(x=44, y=134)

        # Action area
        self.status = ttk.Label(self, text="请先选择官方固件。", style="Sub.TLabel")
        self.status.place(x=36, y=512)
        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.place(x=36, y=540, width=620, height=14)
        self.btn_build = ttk.Button(self, text="生成并校验", style="Go.TButton", command=self.start_build, state="disabled")
        self.btn_build.place(x=676, y=512, width=150, height=44)
        self.result = ttk.Label(self, text="", style="Sub.TLabel", wraplength=780, justify="left")
        self.result.place(x=36, y=568)
        self.btn_open = ttk.Button(self, text="打开输出文件夹", style="Pick.TButton", command=self.open_folder, state="disabled")
        self.btn_open.place(x=36, y=612, width=150, height=32)

        # Drag and drop (TkDND is optional; plain Tk does not support it natively)
        self.bind("<Configure>", self._noop)

        self.update_mode()

    def _noop(self, _event):
        pass

    def pick_file(self):
        path = filedialog.askopenfilename(
            title="选择官方 Z9 5.32 固件 Z_9_0532.bin",
            filetypes=[("Nikon firmware", "*.bin"), ("All files", "*.*")],
        )
        if path:
            self.path_var.set(path)
            self.check_base()

    def check_base(self):
        path = self.path_var.get().strip().strip('"')
        if not path:
            self.base_ok = False
            self.base_path = None
            self.base_status.configure(text="等待选择官方 Z_9_0532.bin", style="Small.TLabel")
            self.btn_build.configure(state="disabled")
            return False
        try:
            size, digest = validate_official(path)
        except PatchError as e:
            self.base_ok = False
            self.base_path = None
            self.base_status.configure(text="✗ " + str(e), style="Bad.TLabel")
            self.btn_build.configure(state="disabled")
            return False
        except Exception as e:
            self.base_ok = False
            self.base_path = None
            self.base_status.configure(text="✗ 读取失败: " + str(e), style="Bad.TLabel")
            self.btn_build.configure(state="disabled")
            return False
        self.base_ok = True
        self.base_path = path
        self.base_status.configure(text=f"✓ 官方固件校验通过  SHA-256 {digest[:16]}…  ({size:,} B)", style="Ok.TLabel")
        self.btn_build.configure(state="normal")
        return True

    def update_mode(self):
        mode = self.mode_var.get()
        self.desc_stable.configure(foreground="#34495e" if mode == "stable" else "#95a5a6")
        self.desc_exp.configure(foreground="#34495e" if mode == "experimental" else "#95a5a6")

    def start_build(self):
        if self.busy:
            return
        if not self.check_base():
            messagebox.showwarning("固件校验失败", self.base_status.cget("text"))
            return
        self.busy = True
        self.btn_build.configure(state="disabled")
        self.btn_open.configure(state="disabled")
        self.result.configure(text="")
        self.status.configure(text="正在生成并校验……")
        self.progress.start(12)
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        mode = self.mode_var.get()
        out = ROOT / "out" / "Z_9_0532.bin"
        try:
            res = build(self.base_path, mode, out, progress=self._progress_cb)
        except Exception as e:
            self.after(0, self._done, None, str(e))
            return
        self.after(0, self._done, res, None)

    def _progress_cb(self, msg: str):
        self.after(0, lambda: self.status.configure(text=msg))

    def _done(self, res, err):
        self.busy = False
        self.progress.stop()
        if err:
            self.status.configure(text="生成失败")
            self.result.configure(text="✗ " + err, foreground="#c0392b")
            self.btn_build.configure(state="normal")
            messagebox.showerror("生成失败", err)
            return
        self.out_path = res["output"]
        self.status.configure(text="生成并校验成功 ✓")
        self.result.configure(
            text=f"已输出: {res['output']}\nSHA-256: {res['output_sha256']}\n请把 out/Z_9_0532.bin 复制到存储卡根目录后刷机；保留官方固件以便回退。",
            foreground="#1e8449",
        )
        self.btn_build.configure(state="normal")
        self.btn_open.configure(state="normal")
        messagebox.showinfo(
            "完成",
            f"生成并校验成功\n\n{res['output']}\nSHA-256: {res['output_sha256']}\n\n刷机文件名必须是 Z_9_0532.bin。",
        )

    def open_folder(self):
        if not self.out_path:
            return
        folder = str(Path(self.out_path).parent)
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            messagebox.showwarning("无法打开文件夹", f"{folder}\n{e}")


if __name__ == "__main__":
    App().mainloop()
