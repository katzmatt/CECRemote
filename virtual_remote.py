"""
CEC Virtual Remote Control
Sends commands to HDMI devices via the Pulse-Eight USB-CEC adapter.

Architecture:
  Keeps ONE cec-client.exe process alive for the app's lifetime.
  Button presses write commands directly to its stdin, which guarantees
  the CEC frame is actually transmitted (no race with process exit).

Requirements:
  - Pulse-Eight USB-CEC Adapter software installed (default path)
  - Python 3 with tkinter (standard library)
"""

import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path

_CEC_CLIENT = Path(
    r"C:\Program Files (x86)\Pulse-Eight\USB-CEC Adapter\cec-client.exe"
)


# ── CEC back-end ───────────────────────────────────────────────────────────────

class CECController:
    """
    Wraps a persistent cec-client.exe process (interactive mode, no -s flag).
    Commands are written to its stdin and given 400ms to transmit before return.
    """

    def __init__(self, on_log=None):
        self._proc   = None
        self._lock   = threading.Lock()
        self._on_log = on_log or (lambda *_: None)
        self._reader  = None   # background stdout/stderr drain thread

    # ── lifecycle ──────────────────────────────────────────────────────────────

    def connect(self):
        if not _CEC_CLIENT.exists():
            return False, f"cec-client.exe not found:\n{_CEC_CLIENT}"
        try:
            self._proc = subprocess.Popen(
                [str(_CEC_CLIENT), "-d", "1"],   # interactive, errors-only log
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,         # merge stderr into stdout
                text=True,
                bufsize=1,
            )
            # Drain stdout in background so the pipe never blocks
            self._reader = threading.Thread(
                target=self._drain_output, daemon=True)
            self._reader.start()

            # Wait for the adapter to finish its startup handshake (~1.5 s)
            time.sleep(2.0)
            if self._proc.poll() is not None:
                return False, "cec-client exited unexpectedly on startup"
            return True, "Adapter connected"
        except Exception as exc:
            return False, str(exc)

    def _drain_output(self):
        try:
            for _ in self._proc.stdout:
                pass   # discard; prevents pipe buffer fill / blocking
        except Exception:
            pass

    def disconnect(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.stdin.write("q\n")
                self._proc.stdin.flush()
                self._proc.wait(timeout=2)
            except Exception:
                self._proc.kill()
        self._proc = None

    def is_connected(self):
        return self._proc is not None and self._proc.poll() is None

    # ── adapter detection (fast, no device bus traffic) ───────────────────────

    @staticmethod
    def detect_adapter():
        if not _CEC_CLIENT.exists():
            return False, f"cec-client.exe not found"
        try:
            result = subprocess.run(
                [str(_CEC_CLIENT), "-l"],
                capture_output=True, text=True, timeout=5,
            )
            out = result.stdout + result.stderr
            low = out.lower()
            if "com port" in low:
                for line in out.splitlines():
                    if "com port" in line.lower():
                        port = line.split(":")[-1].strip()
                        return True, f"Adapter on {port}"
            return False, "No CEC adapter detected (is it plugged in?)"
        except Exception as exc:
            return False, str(exc)

    # ── commands ───────────────────────────────────────────────────────────────

    def _send(self, cmd: str, label: str, delay: float = 0.4):
        """Write one command to cec-client stdin, wait for CEC to transmit."""
        if not self.is_connected():
            return False, "Not connected — click Reconnect"
        try:
            with self._lock:
                self._proc.stdin.write(cmd + "\n")
                self._proc.stdin.flush()
                time.sleep(delay)      # let the CEC frame go out on the wire
            return True, label
        except BrokenPipeError:
            self._proc = None
            return False, "Lost connection to adapter"
        except Exception as exc:
            return False, str(exc)

    def power_on(self):
        """ActiveSource broadcast — wakes TV and announces our presence."""
        return self._send("as", "Power On")

    def standby(self):
        """Send standby to all devices (broadcast)."""
        return self._send("standby 0", "Standby")

    def volume_up(self):
        return self._send("volup", "Vol +")

    def volume_down(self):
        return self._send("voldown", "Vol -")

    def mute_toggle(self):
        return self._send("mute", "Mute")

    def switch_to_address(self, phys_hex: str):
        """
        Switch TV to the device at the given physical address (e.g. "2000").
        Sends a raw ActiveSource frame (1F:82:HH:LL) without touching pa,
        so no ReportPhysicalAddress is broadcast and the TV won't bounce back.
        phys_hex is a 4-char hex string like "1000", "2000", "3000", "4000".
        """
        addr = int(phys_hex, 16)
        hi   = (addr >> 8) & 0xFF
        lo   = addr & 0xFF
        label = f"Switch → {phys_hex}"
        return self._send(f"tx 1F:82:{hi:02X}:{lo:02X}", label, delay=0.5)

    def scan(self):
        """Scan CEC bus; cec-client prints results to stdout (drained silently)."""
        return self._send("scan", "Scan started (results in cec-client log)", delay=8.0)


# ── GUI ────────────────────────────────────────────────────────────────────────

class VirtualRemote(tk.Tk):
    # ── palette ────────────────────────────────────────────────────────────────
    C_WIN_BG  = "#111827"
    C_BODY    = "#1f2937"
    C_DIV     = "#374151"
    C_TEXT    = "#f9fafb"
    C_DIM     = "#9ca3af"
    C_ACCENT  = "#f59e0b"

    C_PWR_ON  = "#991b1b";  C_PWR_ON_H = "#dc2626"
    C_STBY    = "#581c23";  C_STBY_H   = "#7f1d1d"
    C_VOL     = "#1e3a8a";  C_VOL_H    = "#1d4ed8"
    C_MUTE    = "#78350f";  C_MUTE_H   = "#92400e"
    C_HDMI    = "#14532d";  C_HDMI_H   = "#15803d"
    C_SCAN    = "#312e81";  C_SCAN_H   = "#4338ca"

    C_LOG_BG  = "#0f172a"
    C_LOG_OK  = "#86efac"
    C_LOG_ERR = "#fca5a5"
    C_DOT_OK  = "#22c55e"
    C_DOT_ERR = "#ef4444"

    def __init__(self):
        super().__init__()
        self._cec = CECController()
        self.title("CEC Virtual Remote")
        self.configure(bg=self.C_WIN_BG)
        self.resizable(False, False)
        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        # First: check adapter is plugged in, then connect
        self.after(300, self._detect_then_connect)

    # ── layout ─────────────────────────────────────────────────────────────────

    def _build_ui(self):
        wrap = tk.Frame(self, bg=self.C_WIN_BG, padx=14, pady=14)
        wrap.pack()
        body = tk.Frame(wrap, bg=self.C_BODY, padx=20, pady=18)
        body.pack()

        # title
        tk.Label(body, text="  CEC  REMOTE  ", bg=self.C_BODY, fg=self.C_ACCENT,
                  font=("Helvetica", 16, "bold")).pack(pady=(0, 6))

        # status row
        sf = tk.Frame(body, bg=self.C_BODY)
        sf.pack(fill="x", pady=(0, 10))
        self._dot = tk.Label(sf, text="●", bg=self.C_BODY, fg=self.C_DOT_ERR,
                               font=("Helvetica", 12))
        self._dot.pack(side="left")
        self._status = tk.Label(sf, text="Starting…", bg=self.C_BODY,
                                  fg=self.C_DIM, font=("Helvetica", 9))
        self._status.pack(side="left", padx=5)
        self._conn_btn = self._btn(sf, "Reconnect", self.C_SCAN, self.C_SCAN_H,
                                    self._reconnect, w=10, h=1,
                                    font_=("Helvetica", 8))
        self._conn_btn.pack(side="right")

        # POWER
        self._hr(body); self._lbl(body, "POWER")
        pf = tk.Frame(body, bg=self.C_BODY); pf.pack(pady=5)
        self._btn(pf, "⏻   POWER ON", self.C_PWR_ON, self.C_PWR_ON_H,
                   lambda: self._fire(self._cec.power_on)).pack(pady=3)
        self._btn(pf, "⏼   STANDBY",  self.C_STBY,   self.C_STBY_H,
                   lambda: self._fire(self._cec.standby)).pack(pady=3)

        # VOLUME
        self._hr(body); self._lbl(body, "VOLUME")
        vf = tk.Frame(body, bg=self.C_BODY); vf.pack(pady=5)
        self._btn(vf, "▲  VOL +", self.C_VOL,  self.C_VOL_H,
                   lambda: self._fire(self._cec.volume_up),  w=13).grid(
                       row=0, column=0, padx=4, pady=3)
        self._btn(vf, "🔇  MUTE",  self.C_MUTE, self.C_MUTE_H,
                   lambda: self._fire(self._cec.mute_toggle), w=13).grid(
                       row=0, column=1, padx=4, pady=3)
        self._btn(vf, "▼  VOL -", self.C_VOL,  self.C_VOL_H,
                   lambda: self._fire(self._cec.volume_down), w=13).grid(
                       row=1, column=0, padx=4, pady=3)

        # HDMI INPUT
        self._hr(body); self._lbl(body, "HDMI INPUT")
        hf = tk.Frame(body, bg=self.C_BODY); hf.pack(pady=5)

        _INPUTS = [
            ("HDMI 1  (1.0.0.0)", "1000"),
            ("HDMI 2  (2.0.0.0)", "2000"),
            ("HDMI 3  (3.0.0.0)", "3000"),
            ("HDMI 4  (4.0.0.0)", "4000"),
        ]
        self._hdmi_var = tk.StringVar(value=_INPUTS[0][0])
        self._hdmi_map = {label: addr for label, addr in _INPUTS}

        om = tk.OptionMenu(hf, self._hdmi_var, *[lbl for lbl, _ in _INPUTS])
        om.config(bg=self.C_HDMI, fg=self.C_TEXT, activebackground=self.C_HDMI_H,
                  activeforeground=self.C_TEXT, highlightthickness=0,
                  font=("Helvetica", 10), relief="flat", bd=0, width=22)
        om["menu"].config(bg=self.C_HDMI, fg=self.C_TEXT,
                          activebackground=self.C_HDMI_H, activeforeground=self.C_TEXT)
        om.pack(pady=(0, 6))

        self._btn(hf, "▶  Switch to this input", self.C_HDMI, self.C_HDMI_H,
                  self._do_hdmi_switch, w=28).pack()

        # Scan
        self._hr(body)
        self._btn(body, "⟳  Scan Devices", self.C_SCAN, self.C_SCAN_H,
                   lambda: self._fire(self._cec.scan), w=30).pack(pady=(4, 8))

        # Log
        self._lbl(body, "LOG")
        lf = tk.Frame(body, bg=self.C_LOG_BG, padx=5, pady=5)
        lf.pack(fill="x")
        self._log = tk.Text(lf, bg=self.C_LOG_BG, fg=self.C_LOG_OK,
                             font=("Courier New", 8), height=5, width=38,
                             state="disabled", wrap="word", bd=0)
        self._log.tag_config("ok",  foreground=self.C_LOG_OK)
        self._log.tag_config("err", foreground=self.C_LOG_ERR)
        self._log.pack()

    # ── helpers ────────────────────────────────────────────────────────────────

    def _hr(self, p):
        tk.Frame(p, bg=self.C_DIV, height=1).pack(fill="x", pady=7)

    def _lbl(self, p, t):
        tk.Label(p, text=t, bg=self.C_BODY, fg=self.C_DIM,
                  font=("Helvetica", 8, "bold")).pack()

    def _btn(self, parent, text, bg, hbg, cmd,
              w=28, h=2, font_=("Helvetica", 10, "bold")):
        b = tk.Button(parent, text=text, bg=bg, fg=self.C_TEXT,
                       activebackground=hbg, activeforeground=self.C_TEXT,
                       relief="flat", font=font_, width=w, height=h,
                       cursor="hand2", command=cmd, bd=0,
                       highlightthickness=0)
        b.bind("<Enter>", lambda _, btn=b, c=hbg: btn.config(bg=c))
        b.bind("<Leave>", lambda _, btn=b, c=bg:  btn.config(bg=c))
        return b

    # ── connect / reconnect ────────────────────────────────────────────────────

    def _detect_then_connect(self):
        self._set_status("Checking adapter…", ok=False)

        def worker():
            found, msg = CECController.detect_adapter()
            if not found:
                self.after(0, lambda: (self._set_status(msg, ok=False),
                                        self._log_line(msg, ok=False)))
                return
            self._log_line(msg, ok=True)
            self._connect_worker()

        threading.Thread(target=worker, daemon=True).start()

    def _reconnect(self):
        self._set_status("Reconnecting…", ok=False)

        def worker():
            self._cec.disconnect()
            time.sleep(0.5)
            self._connect_worker()

        threading.Thread(target=worker, daemon=True).start()

    def _connect_worker(self):
        self.after(0, lambda: self._set_status("Connecting…", ok=False))
        ok, msg = self._cec.connect()
        self.after(0, lambda: self._on_connect(ok, msg))

    def _on_connect(self, ok, msg):
        self._set_status("Ready" if ok else "Disconnected", ok=ok)
        self._log_line(msg, ok)

    def _set_status(self, text, ok):
        self._dot.config(fg=self.C_DOT_OK if ok else self.C_DOT_ERR)
        self._status.config(text=text,
                             fg=self.C_TEXT if ok else self.C_DIM)

    # ── command dispatch ───────────────────────────────────────────────────────

    def _fire(self, fn):
        def worker():
            ok, msg = fn()
            self.after(0, lambda: self._log_line(msg, ok))

        threading.Thread(target=worker, daemon=True).start()

    def _do_hdmi_switch(self):
        phys = self._hdmi_map[self._hdmi_var.get()]
        self._fire(lambda: self._cec.switch_to_address(phys))

    def _log_line(self, msg, ok=True):
        tag = "ok" if ok else "err"
        self._log.config(state="normal")
        self._log.insert("end", ("✓ " if ok else "✗ ") + msg + "\n", tag)
        self._log.see("end")
        end_row = int(self._log.index("end-1c").split(".")[0])
        if end_row > 100:
            self._log.delete("1.0", f"{end_row - 100}.0")
        self._log.config(state="disabled")

    def _on_close(self):
        self._cec.disconnect()
        self.destroy()


# ── entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = VirtualRemote()
    app.mainloop()
