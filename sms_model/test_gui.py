"""Simple GUI: type or paste an SMS, press Analyze, see the extracted data.

    python test_gui.py

The result is shown in the window AND printed as JSON in the terminal that started the script.
Uses the same load_models() / predict() as test_sms.py (local CPU, offline).
"""
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_sms import load_models, predict      # noqa: E402  (sets the offline env vars on import)

FIELDS = [("Transaction?", "is_transaction"), ("Class", "class"), ("Type", "type"), ("Amount", "amount"),
          ("Currency", "currency"), ("Direction", "direction"), ("Merchant", "merchant"),
          ("Transaction probability", "transaction_probability"), ("Reason", "reason")]


class App:
    def __init__(self, root):
        self.root, self.models = root, None
        root.title("Masroofy SMS test")
        root.geometry("760x620")
        f = ttk.Frame(root, padding=14)
        f.pack(fill="both", expand=True)

        ttk.Label(f, text="SMS message", font=("Segoe UI Semibold", 11)).pack(anchor="w")
        self.inp = tk.Text(f, height=5, wrap="word", font=("Segoe UI", 12), relief="solid", bd=1)
        self.inp.pack(fill="x", pady=(4, 8))
        self.inp.bind("<Control-Return>", lambda e: (self.analyze(), "break")[1])

        bar = ttk.Frame(f)
        bar.pack(fill="x")
        self.btn = ttk.Button(bar, text="Analyze (Ctrl+Enter)", command=self.analyze, state="disabled")
        self.btn.pack(side="left")
        ttk.Button(bar, text="Clear", command=lambda: self.inp.delete("1.0", "end")).pack(side="left", padx=6)
        self.status = ttk.Label(bar, text="Loading models …", foreground="#667085")
        self.status.pack(side="left", padx=12)

        ttk.Label(f, text="Output", font=("Segoe UI Semibold", 11)).pack(anchor="w", pady=(12, 4))
        self.out = tk.Text(f, wrap="word", font=("Consolas", 11), relief="solid", bd=1, state="disabled")
        self.out.pack(fill="both", expand=True)

        self.inp.focus_set()
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        t = time.time()
        try:
            models = load_models()
        except BaseException as e:               # SystemExit from missing model files included
            self.root.after(0, lambda: self.status.configure(text=f"Could not load models: {e}", foreground="red"))
            return
        self.models = models
        msg = f"Models loaded in {time.time() - t:.1f} s. Ready."
        print(msg, flush=True)
        self.root.after(0, lambda: (self.status.configure(text=msg, foreground="green"),
                                    self.btn.configure(state="normal")))

    def analyze(self):
        sms = self.inp.get("1.0", "end").strip()
        if not sms or self.models is None or str(self.btn["state"]) == "disabled":
            return
        self.btn.configure(state="disabled")
        self.status.configure(text="Analyzing …", foreground="#667085")
        threading.Thread(target=self._run, args=(sms,), daemon=True).start()

    def _run(self, sms):
        try:
            res = {"sms": sms, **predict(self.models, sms)}
        except Exception as e:
            self.root.after(0, self._show, None, e)
            return
        print(json.dumps(res, ensure_ascii=False, indent=1), flush=True)     # output in the terminal
        self.root.after(0, self._show, res, None)

    def _show(self, res, error):
        self.btn.configure(state="normal")
        if error:
            self.status.configure(text=f"Error: {error}", foreground="red")
            return
        self.status.configure(text="Done.", foreground="green")
        t = res["timing_ms"]
        lines = [f"{label:24s} {res[key] if res[key] is not None else '—'}" for label, key in FIELDS]
        lines.append(f"{'Time (ms)':24s} classification {t['classification']}, extraction {t['extraction']}, "
                     f"total {t['total']}")
        lines += ["", "JSON:", json.dumps(res, ensure_ascii=False, indent=1)]
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("1.0", "\n".join(lines))
        self.out.configure(state="disabled")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")          # Arabic in the Windows terminal
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
