import os
import sys
import threading
import subprocess
import webbrowser
import ctypes
import json
import datetime
import time

try:
    import winreg
except ImportError:
    winreg = None

import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import psutil

try:
    from PIL import Image

    HAS_PIL = True
except ImportError:
    HAS_PIL = False


# --- Privilege Elevation ---
def ensure_admin():
    if os.name != "nt":
        return
    try:
        is_admin = ctypes.windll.shell32.IsUserAnAdmin() != 0
    except Exception:
        is_admin = False
    if not is_admin:
        try:
            script = os.path.abspath(sys.argv[0])
            params = " ".join([f'"{arg}"' for arg in sys.argv[1:]])
            if getattr(sys, "frozen", False):
                ret = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", sys.executable, params, None, 1
                )
            else:
                exe = sys.executable
                if exe.lower().endswith("python.exe"):
                    pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
                    if os.path.exists(pythonw):
                        exe = pythonw
                full_params = f'"{script}" {params}'.strip()
                ret = ctypes.windll.shell32.ShellExecuteW(
                    None, "runas", exe, full_params, None, 1
                )
            if int(ret) > 32:
                sys.exit(0)
        except Exception:
            pass


ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("dark-blue")


class JustTaskApp(ctk.CTk):
    # Slowest auto-refresh rate is first/default for stability on launch
    REFRESH_RATES = {
        "Low (4s)": 4000,
        "Normal (1s)": 1000,
        "High (0.5s)": 500,
        "Paused": None,
    }
    DEFAULT_REFRESH_RATE = "Low (4s)"
    STARTUP_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
    STARTUP_VALUE_NAME = "JustTask"

    # Essential Windows core system executables & services
    ESSENTIAL_SYSTEM_NAMES = {
        "system",
        "registry",
        "smss.exe",
        "csrss.exe",
        "wininit.exe",
        "services.exe",
        "lsass.exe",
        "lsaiso.exe",
        "winlogon.exe",
        "svchost.exe",
        "fontdrvhost.exe",
        "dwm.exe",
        "memory compression",
        "spoolsv.exe",
        "sihost.exe",
        "taskhostw.exe",
        "ctfmon.exe",
        "runtimebroker.exe",
        "searchindexer.exe",
        "securityhealthservice.exe",
        "msmpeng.exe",
        "nissrv.exe",
        "audiodg.exe",
        "conhost.exe",
        "dllhost.exe",
        "wudfhost.exe",
        "dashost.exe",
        "systemsettings.exe",
        "applicationframehost.exe",
        "shellexperiencehost.exe",
        "startmenuexperiencehost.exe",
        "searchhost.exe",
        "textinputhost.exe",
        "useroobebroker.exe",
        "sgrmbroker.exe",
        "msiexec.exe",
        "trustedinstaller.exe",
        "tiworker.exe",
    }

    def __init__(self):
        super().__init__()

        self.title("JustTask -Task Manager for High Impact apps - version 1.0.0 by IJUST-Apps")
        self.geometry("1240x820")
        self.minsize(980, 560)

        self.settings_file = "justtask_settings.json"
        self.history_file = "justtask_usage_history.json"
        self.recorded_launch_history = False
        self._suppress_kill_tree_popup = False
        self._suppress_startup_popup = False

        # --- Pre-cached Fonts ---
        self.font_title = ctk.CTkFont(size=16, weight="bold")
        self.font_header = ctk.CTkFont(size=13, weight="bold")
        self.font_bold = ctk.CTkFont(size=11, weight="bold")
        self.font_normal = ctk.CTkFont(size=11)
        self.font_small = ctk.CTkFont(size=9)
        self.font_console = ctk.CTkFont(family="Consolas", size=11)

        # --- Application Icon ---
        try:
            icon_path = "icon.ico"
            if hasattr(sys, "_MEIPASS"):
                icon_path = os.path.join(sys._MEIPASS, "icon.ico")
            elif not os.path.exists(icon_path):
                if os.path.exists(os.path.join("assets", "icon.ico")):
                    icon_path = os.path.join("assets", "icon.ico")
            if os.path.exists(icon_path):
                self.iconbitmap(icon_path)
        except Exception:
            pass

        # --- Black/Gray Gradient Surfaces with Yellow Accents ---
        self.themes = {
            "Dark Mode": {
                "mode": "Dark",
                "bg": "#0b0c0e",
                "fg": "#121417",
                "accent": "#eab308",
                "accent_hover": "#ca8a04",
                "accent_text": "#0f172a",
                "text": "#f3f4f6",
                "subtext": "#9ca3af",
                "card": "#181b20",
                "row": "#1f2329",
                "border": "#2d323b",
                "danger": "#dc2626",
                "danger_hover": "#b91c1c",
                "success": "#16a34a",
                "success_hover": "#15803d",
                "warning": "#d97706",
                "warning_hover": "#b45309",
                "contribute": "#e11d48",
                "contribute_hover": "#be123c",
            },
            "Light Mode": {
                "mode": "Light",
                "bg": "#e5e7eb",
                "fg": "#f3f4f6",
                "accent": "#ca8a04",
                "accent_hover": "#a16207",
                "accent_text": "#0f172a",
                "text": "#111827",
                "subtext": "#4b5563",
                "card": "#ffffff",
                "row": "#f9fafb",
                "border": "#d1d5db",
                "danger": "#dc2626",
                "danger_hover": "#b91c1c",
                "success": "#16a34a",
                "success_hover": "#15803d",
                "warning": "#d97706",
                "warning_hover": "#b45309",
                "contribute": "#e11d48",
                "contribute_hover": "#be123c",
            },
        }

        self.saved_settings = self.load_settings()
        saved_theme = self.saved_settings.get("theme", "Dark Mode")
        self.current_theme_name = saved_theme if saved_theme in self.themes else "Dark Mode"

        # Whitelist (stored lowercase process names)
        raw_wl = self.saved_settings.get("whitelist", [])
        self.whitelisted_names = {
            str(item).strip().lower() for item in raw_wl if str(item).strip()
        }

        # --- Runtime State ---
        self.raw_processes = []
        self.action_logs = []
        self.is_refreshing = False
        self.search_after_id = None
        self.refresh_after_id = None
        self.ctrl_paused = False
        self.menu_paused = False
        self.active_popup_menu = None

        self.cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
        self.last_io_sample = {}
        self.exe_cache = {}
        self.icon_cache = {}
        self.proc_rows = {}
        self._last_rendered_order = []
        self._soft_shift_after_id = None
        self._pending_order_pids = []
        self._last_sort_ranks = {}
        self.selected_pids = set()
        self.top3_slots = []
        self.lower_rank_slots = []

        # --- Build UI ---
        self.create_header_frame()
        self.create_main_tabs()

        # Apply saved settings & theme
        self.apply_saved_preferences()
        self.apply_theme(self.current_theme_name)
        self.update_idletasks()

        # --- Key Bindings (Hold Ctrl to Freeze) ---
        self.bind_all("<Control_L>", self._on_ctrl_press, add="+")
        self.bind_all("<Control_R>", self._on_ctrl_press, add="+")
        self.bind_all("<KeyRelease-Control_L>", self._on_ctrl_release, add="+")
        self.bind_all("<KeyRelease-Control_R>", self._on_ctrl_release, add="+")
        self.bind("<FocusOut>", self._on_focus_out, add="+")

        self.author = "IJUST-Apps"
        self.publisher = "IJUST-Apps"

        # Prime baseline CPU/IO counters and start refresh engine
        self._prime_process_counters()
        self.after(350, self.refresh_processes)
        self._schedule_next_refresh()

    # --- Essential Windows System Service Classifier ---
    def _is_essential_windows_process(self, name, exe_path=""):
        name_l = (name or "").strip().lower()
        if not name_l:
            return False
        if name_l in self.ESSENTIAL_SYSTEM_NAMES:
            return True
        if exe_path:
            exe_l = os.path.normpath(exe_path).lower()
            win_dir = os.path.normpath(
                os.environ.get("SystemRoot", r"C:\Windows")
            ).lower()
            sys32_dir = os.path.join(win_dir, "system32")
            syswow_dir = os.path.join(win_dir, "syswow64")
            servicing_dir = os.path.join(win_dir, "servicing")
            if exe_l.startswith((sys32_dir + os.sep, syswow_dir + os.sep, servicing_dir + os.sep)):
                return True
        return False

    # --- Windows Startup Helper ---
    def _build_startup_command(self):
        if getattr(sys, "frozen", False):
            return f'"{os.path.abspath(sys.executable)}"'
        script = os.path.abspath(sys.argv[0])
        exe = sys.executable
        if os.name == "nt" and exe.lower().endswith("python.exe"):
            pythonw = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.exists(pythonw):
                exe = pythonw
        return f'"{os.path.abspath(exe)}" "{script}"'

    def _is_windows_startup_enabled(self):
        if os.name != "nt" or winreg is None:
            return False
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                self.STARTUP_REG_PATH,
                0,
                winreg.KEY_READ,
            ) as key:
                val, _ = winreg.QueryValueEx(key, self.STARTUP_VALUE_NAME)
                return bool(val)
        except FileNotFoundError:
            return False
        except Exception:
            return False

    def _set_windows_startup_enabled(self, enabled):
        if os.name != "nt" or winreg is None:
            return False, "Startup registration is supported on Windows only."
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                self.STARTUP_REG_PATH,
                0,
                winreg.KEY_SET_VALUE,
            ) as key:
                if enabled:
                    winreg.SetValueEx(
                        key,
                        self.STARTUP_VALUE_NAME,
                        0,
                        winreg.REG_SZ,
                        self._build_startup_command(),
                    )
                else:
                    try:
                        winreg.DeleteValue(key, self.STARTUP_VALUE_NAME)
                    except FileNotFoundError:
                        pass
            return True, ""
        except Exception as e:
            return False, str(e)

    # --- Settings & Whitelist Persistence ---
    def load_settings(self):
        default_cfg = {
            "theme": "Dark Mode",
            "ontop": False,
            "start_with_windows": False,
            "lite_mode": False,
            "kill_all_app": True,
            "opacity": 1.0,
            "refresh_rate": self.DEFAULT_REFRESH_RATE,
            "stop_auto_refresh": False,
            "hide_sys_impact": False,
            "whitelist": [],
        }
        try:
            if os.path.exists(self.settings_file):
                with open(self.settings_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, dict):
                        default_cfg.update(data)
        except Exception:
            pass
        return default_cfg

    def _build_settings_dict(self):
        return {
            "theme": self.current_theme_name,
            "ontop": bool(self.ontop_var.get()),
            "start_with_windows": bool(self.start_windows_var.get()),
            "lite_mode": bool(self.lite_var.get()),
            "kill_all_app": bool(self.kill_all_var.get()),
            "opacity": round(float(self.opacity_slider.get()), 2),
            "refresh_rate": self.refresh_rate_var.get(),
            "stop_auto_refresh": bool(self.stop_auto_refresh_var.get()),
            "hide_sys_impact": bool(self.hide_sys_impact_var.get()),
            "whitelist": sorted(self.whitelisted_names),
        }

    def _persist_settings_silent(self):
        try:
            with open(self.settings_file, "w", encoding="utf-8") as f:
                json.dump(self._build_settings_dict(), f, indent=2)
        except Exception:
            pass

    def save_settings(self):
        cfg = self._build_settings_dict()
        try:
            with open(self.settings_file, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            self.log_action(f"Saved settings (Theme: {self.current_theme_name}).")
            messagebox.showinfo(
                "Settings Saved",
                f"Default settings and theme '{self.current_theme_name}' saved successfully.",
            )
        except Exception as e:
            self.log_action(f"Failed to save settings: {e}", success=False)
            messagebox.showerror("Save Error", f"Could not save settings:\n{e}")

    def toggle_process_whitelist(self, proc_name):
        key = proc_name.strip().lower()
        if not key:
            return
        if key in self.whitelisted_names:
            self.whitelisted_names.discard(key)
            self.log_action(f"Removed '{proc_name}' from High Impact whitelist.")
        else:
            self.whitelisted_names.add(key)
            self.log_action(
                f"Added '{proc_name}' to High Impact whitelist (skipped in High Impact)."
            )
        self._persist_settings_silent()
        self.populate_high_impact_tab()
        if not self.lite_var.get() and hasattr(self, "processes_scroll"):
            self.populate_processes_list()

    def apply_saved_preferences(self):
        self.ontop_var.set(bool(self.saved_settings.get("ontop", False)))
        if self.ontop_var.get():
            self.attributes("-topmost", True)

        self._suppress_startup_popup = True
        try:
            reg_enabled = self._is_windows_startup_enabled()
            desired_startup = bool(
                self.saved_settings.get("start_with_windows", reg_enabled)
            )
            self.start_windows_var.set(desired_startup)
            if desired_startup != reg_enabled:
                self._set_windows_startup_enabled(desired_startup)
        finally:
            self._suppress_startup_popup = False

        self._suppress_kill_tree_popup = True
        try:
            self.kill_all_var.set(bool(self.saved_settings.get("kill_all_app", True)))
        finally:
            self._suppress_kill_tree_popup = False

        opacity = float(self.saved_settings.get("opacity", 1.0))
        opacity = max(0.5, min(1.0, opacity))
        self.opacity_slider.set(opacity)
        self.attributes("-alpha", opacity)

        rate = self.saved_settings.get("refresh_rate", self.DEFAULT_REFRESH_RATE)
        if rate not in self.REFRESH_RATES:
            rate = self.DEFAULT_REFRESH_RATE
        self.set_refresh_rate_ui(rate)

        stop_auto = bool(self.saved_settings.get("stop_auto_refresh", False))
        self.stop_auto_refresh_var.set(stop_auto)

        hide_sys = bool(self.saved_settings.get("hide_sys_impact", False))
        self.hide_sys_impact_var.set(hide_sys)

        if bool(self.saved_settings.get("lite_mode", False)):
            self.lite_var.set(True)
            self.toggle_lite_mode()

    def set_refresh_rate_ui(self, rate):
        self.refresh_rate_var.set(rate)
        if hasattr(self, "refresh_rate_menu"):
            self.refresh_rate_menu.set(rate)
        if hasattr(self, "proc_refresh_rate_menu"):
            self.proc_refresh_rate_menu.set(rate)

    # --- Mini App Icon Extraction (Windows) ---
    def _resolve_process_exe(self, pid, name):
        if pid in self.exe_cache:
            cached = self.exe_cache[pid]
            if cached and os.path.exists(cached):
                return cached

        try:
            p = psutil.Process(pid)
            exe = p.exe()
            if exe and os.path.exists(exe):
                self.exe_cache[pid] = exe
                return exe
        except Exception:
            pass

        self.exe_cache[pid] = ""
        return ""

    def get_app_mini_icon(self, exe_path):
        if os.name != "nt" or not HAS_PIL or not exe_path or not os.path.exists(exe_path):
            return None

        key = exe_path.lower()
        if key in self.icon_cache:
            return self.icon_cache[key]

        try:
            user32 = ctypes.windll.user32
            gdi32 = ctypes.windll.gdi32
            shell32 = ctypes.windll.shell32

            large = (ctypes.c_void_p * 1)()
            small = (ctypes.c_void_p * 1)()
            count = shell32.ExtractIconExW(exe_path, 0, large, small, 1)
            hicon = (
                small[0]
                if (count > 0 and small[0])
                else (large[0] if (count > 0 and large[0]) else None)
            )

            if not hicon:
                self.icon_cache[key] = None
                return None

            try:
                size = 16
                hdc_screen = user32.GetDC(0)
                hdc_mem = gdi32.CreateCompatibleDC(hdc_screen)

                class BITMAPINFOHEADER(ctypes.Structure):
                    _fields_ = [
                        ("biSize", ctypes.c_uint32),
                        ("biWidth", ctypes.c_int32),
                        ("biHeight", ctypes.c_int32),
                        ("biPlanes", ctypes.c_uint16),
                        ("biBitCount", ctypes.c_uint16),
                        ("biCompression", ctypes.c_uint32),
                        ("biSizeImage", ctypes.c_uint32),
                        ("biXPelsPerMeter", ctypes.c_int32),
                        ("biYPelsPerMeter", ctypes.c_int32),
                        ("biClrUsed", ctypes.c_uint32),
                        ("biClrImportant", ctypes.c_uint32),
                    ]

                bmi = BITMAPINFOHEADER()
                bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                bmi.biWidth = size
                bmi.biHeight = -size
                bmi.biPlanes = 1
                bmi.biBitCount = 32
                bmi.biCompression = 0

                bits = ctypes.c_void_p()
                hbmp = gdi32.CreateDIBSection(
                    hdc_mem, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
                )
                old_bmp = gdi32.SelectObject(hdc_mem, hbmp)

                ctypes.memset(bits, 0, size * size * 4)
                user32.DrawIconEx(hdc_mem, 0, 0, hicon, size, size, 0, None, 0x0003)

                buf = (ctypes.c_ubyte * (size * size * 4)).from_address(bits.value)
                raw_bytes = bytes(buf)

                gdi32.SelectObject(hdc_mem, old_bmp)
                gdi32.DeleteObject(hbmp)
                gdi32.DeleteDC(hdc_mem)
                user32.ReleaseDC(0, hdc_screen)

                pil_img = Image.frombuffer(
                    "RGBA", (size, size), raw_bytes, "raw", "BGRA", 0, 1
                ).copy()
                ctk_img = ctk.CTkImage(
                    light_image=pil_img, dark_image=pil_img, size=(16, 16)
                )
                self.icon_cache[key] = ctk_img
                return ctk_img
            finally:
                if large[0]:
                    user32.DestroyIcon(large[0])
                if small[0] and small[0] != large[0]:
                    user32.DestroyIcon(small[0])
        except Exception:
            self.icon_cache[key] = None
            return None

    # --- Top Header Bar ---
    def create_header_frame(self):
        self.header_frame = ctk.CTkFrame(self, corner_radius=0, height=70)
        self.header_frame.pack(side="top", fill="x", padx=0, pady=0)

        self.title_label = ctk.CTkLabel(
            self.header_frame,
            text="JustTask",
            font=self.font_title,
        )
        self.title_label.pack(side="left", padx=10, pady=12)

        self.ontop_var = ctk.BooleanVar(value=False)
        self.chk_ontop = ctk.CTkCheckBox(
            self.header_frame,
            text="📌 On Top",
            variable=self.ontop_var,
            command=self.toggle_always_on_top,
            font=self.font_normal,
            width=78,
        )
        self.chk_ontop.pack(side="left", padx=3, pady=12)

        self.start_windows_var = ctk.BooleanVar(value=False)
        self.chk_start_windows = ctk.CTkCheckBox(
            self.header_frame,
            text="login start",
            variable=self.start_windows_var,
            command=self.toggle_start_with_windows,
            font=self.font_normal,
            width=78,
        )
        self.chk_start_windows.pack(side="left", padx=3, pady=12)

        self.lite_var = ctk.BooleanVar(value=False)
        self.chk_lite = ctk.CTkCheckBox(
            self.header_frame,
            text="⚡ Lite Mode",
            variable=self.lite_var,
            command=self.toggle_lite_mode,
            font=self.font_normal,
            width=88,
        )
        self.chk_lite.pack(side="left", padx=3, pady=12)

        # Kill App tree services checkbox (checked by default)
        self.kill_all_var = ctk.BooleanVar(value=True)
        self.chk_kill_all = ctk.CTkCheckBox(
            self.header_frame,
            text="Kill branches",
            variable=self.kill_all_var,
            command=self.on_kill_all_toggled,
            font=self.font_normal,
            width=140,
        )
        self.chk_kill_all.pack(side="left", padx=4, pady=12)

        # Right side controls
        self.btn_about = ctk.CTkButton(
            self.header_frame,
            text="ℹ️ About",
            fg_color="#475569",
            hover_color="#334155",
            text_color="#ffffff",
            width=70,
            command=self.show_about_dialog,
        )
        self.btn_about.pack(side="right", padx=8, pady=12)

        self.btn_updates = ctk.CTkButton(
            self.header_frame,
            text="🛠️ Updates/Support",
            fg_color="#334155",
            hover_color="#475569",
            text_color="#ffffff",
            width=120,
            command=lambda: webbrowser.open("https://github.com/IJUST-Apps/JustTask"),
        )
        self.btn_updates.pack(side="right", padx=4, pady=12)

        self.btn_contribute = ctk.CTkButton(
            self.header_frame,
            text="❤️ Contribute",
            fg_color="#e11d48",
            hover_color="#be123c",
            text_color="#ffffff",
            width=92,
            command=self.show_donation_dialog,
        )
        self.btn_contribute.pack(side="right", padx=4, pady=12)

        self.opacity_slider = ctk.CTkSlider(
            self.header_frame,
            from_=0.5,
            to=1.0,
            number_of_steps=10,
            width=64,
            command=self.change_opacity,
        )
        self.opacity_slider.set(1.0)
        self.opacity_slider.pack(side="right", padx=4, pady=12)

        self.opacity_label = ctk.CTkLabel(
            self.header_frame, text="Opacity:", font=self.font_small
        )
        self.opacity_label.pack(side="right", padx=(2, 0), pady=12)

        self.btn_save_settings = ctk.CTkButton(
            self.header_frame,
            text="💾 Save Settings",
            width=102,
            font=self.font_normal,
            command=self.save_settings,
        )
        self.btn_save_settings.pack(side="right", padx=4, pady=12)

        self.theme_menu = ctk.CTkOptionMenu(
            self.header_frame,
            values=list(self.themes.keys()),
            command=self.apply_theme,
            width=118,
        )
        self.theme_menu.set(self.current_theme_name)
        self.theme_menu.pack(side="right", padx=4, pady=12)

    def toggle_start_with_windows(self):
        desired = bool(self.start_windows_var.get())
        ok, err = self._set_windows_startup_enabled(desired)
        if ok:
            state_str = "enabled" if desired else "disabled"
            self.log_action(f"Start with Windows {state_str}.")
        else:
            self.start_windows_var.set(not desired)
            self.log_action(f"Failed to update Start with Windows: {err}", success=False)
            if not self._suppress_startup_popup:
                messagebox.showerror(
                    "Startup Setting Error",
                    f"Could not update Start with Windows:\n{err}",
                )

    def on_kill_all_toggled(self):
        enabled = bool(self.kill_all_var.get())
        if enabled:
            self.log_action("Termination scope set to: Full App tree services.")
            if not self._suppress_kill_tree_popup:
                messagebox.showinfo(
                    "Kill App tree services Enabled",
                    "When 'Kill App tree services' is CHECKED, terminating a task will "
                    "close the selected process together with all its child processes, "
                    "background helper workers, and other running instances of the same app.",
                )
        else:
            self.log_action("Termination scope set to: Single selected process/service only.")
            if not self._suppress_kill_tree_popup:
                messagebox.showinfo(
                    "Kill App tree services Disabled",
                    "When 'Kill App tree services' is UNCHECKED, killing a task terminates "
                    "ONLY that single selected process or service PID.\n\n"
                    "Child processes, helper workers, and other instances of the same app "
                    "will NOT be terminated automatically.",
                )

    def toggle_always_on_top(self):
        state = self.ontop_var.get()
        self.attributes("-topmost", state)
        self.log_action(f"Always on top mode set to: {state}")

    def toggle_lite_mode(self):
        is_lite = self.lite_var.get()
        if is_lite:
            for tab_name in (
                "💻 All Processes",
                "🖥️ System Resources Info",
                "📜 Logs & History",
            ):
                try:
                    self.tab_view.delete(tab_name)
                except Exception:
                    pass
            self._cancel_soft_shift()
            self._pending_order_pids = []
            self._last_sort_ranks = {}
            self.proc_rows.clear()
            self._last_rendered_order = []
            self.log_action("Switched to Lite Mode (High Impact view only).")
        else:
            try:
                self.tab_view.add("💻 All Processes")
                self.tab_view.add("🖥️ System Resources Info")
                self.tab_view.add("📜 Logs & History")
            except Exception:
                pass
            self.setup_processes_tab()
            self.setup_specs_tab()
            self.setup_logs_tab()
            self.set_refresh_rate_ui(self.refresh_rate_var.get())
            self.apply_theme(self.current_theme_name)
            if self.raw_processes:
                self.populate_processes_list()
            self.log_action("Restored Full Default Mode (All tabs enabled).")

    # --- Main Tabs ---
    def create_main_tabs(self):
        self.tab_view = ctk.CTkTabview(
            self, corner_radius=10, command=self.on_tab_change
        )
        self.tab_view.pack(side="top", fill="both", expand=True, padx=12, pady=12)

        self.tab_high_impact = self.tab_view.add("🔥 Manage High Impact")
        self.tab_processes = self.tab_view.add("💻 All Processes")
        self.tab_specs = self.tab_view.add("🖥️ System Resources Info")
        self.tab_logs = self.tab_view.add("📜 Logs & History")

        self.setup_high_impact_tab()
        self.setup_processes_tab()
        self.setup_specs_tab()
        self.setup_logs_tab()

    def on_tab_change(self):
        if (
            not self.lite_var.get()
            and self.tab_view.get() == "💻 All Processes"
            and self.raw_processes
        ):
            self.after_idle(self.populate_processes_list)

    def on_hide_sys_impact_toggle(self):
        hidden = bool(self.hide_sys_impact_var.get())
        self.log_action(f"Hide the System Impact set to: {hidden}.")
        self.populate_high_impact_tab()
        if not self.lite_var.get() and hasattr(self, "processes_scroll"):
            self.populate_processes_list()

        if hidden:
            messagebox.showinfo(
                "Hide the System Impact Enabled",
                "Essential Windows system services and core OS processes are now hidden "
                "from the High Impact view for system security and to prevent accidentally "
                "killing critical Windows services (which can freeze or crash Windows).\n\n"
                "Only user apps and non-essential third-party processes are shown.",
            )
        else:
            messagebox.showinfo(
                "Hide the System Impact Disabled",
                "Essential Windows system services and core OS processes are now visible again.\n\n"
                "Use caution before terminating core Windows processes (such as svchost.exe, "
                "dwm.exe, csrss.exe, or lsass.exe) to avoid system instability.",
            )

    # --- High Impact Tab ---
    def setup_high_impact_tab(self):
        frame = self.tab_high_impact

        header_frame_top = ctk.CTkFrame(frame, fg_color="transparent")
        header_frame_top.pack(side="top", fill="x", padx=4, pady=(2, 6))

        self.high_impact_header_lbl = ctk.CTkLabel(
            header_frame_top,
            text="🔥 High Resource Consumers",
            font=self.font_header,
        )
        self.high_impact_header_lbl.pack(side="left", anchor="w", padx=4)

        self.btn_high_manual_refresh = ctk.CTkButton(
            header_frame_top,
            text="🔄 Refresh",
            fg_color="#16a34a",
            hover_color="#15803d",
            text_color="#ffffff",
            width=84,
            height=26,
            font=self.font_bold,
            command=self.refresh_processes,
        )
        self.btn_high_manual_refresh.pack(side="left", padx=(8, 4))

        if not hasattr(self, "stop_auto_refresh_var"):
            self.stop_auto_refresh_var = ctk.BooleanVar(value=False)

        self.chk_stop_auto_refresh = ctk.CTkCheckBox(
            header_frame_top,
            text="Stop Auto Refresh",
            variable=self.stop_auto_refresh_var,
            command=self.on_stop_auto_refresh_toggle,
            font=self.font_normal,
            width=124,
        )
        self.chk_stop_auto_refresh.pack(side="left", padx=4)

        if not hasattr(self, "hide_sys_impact_var"):
            self.hide_sys_impact_var = ctk.BooleanVar(value=False)

        self.chk_hide_sys_impact = ctk.CTkCheckBox(
            header_frame_top,
            text="Hide the System Impact",
            variable=self.hide_sys_impact_var,
            command=self.on_hide_sys_impact_toggle,
            font=self.font_normal,
            width=150,
        )
        self.chk_hide_sys_impact.pack(side="left", padx=4)

        if not hasattr(self, "refresh_rate_var"):
            self.refresh_rate_var = ctk.StringVar(value=self.DEFAULT_REFRESH_RATE)

        self.refresh_rate_menu = ctk.CTkOptionMenu(
            header_frame_top,
            values=list(self.REFRESH_RATES.keys()),
            variable=self.refresh_rate_var,
            command=self.on_refresh_rate_change,
            width=120,
            height=26,
        )
        self.refresh_rate_menu.set(self.refresh_rate_var.get())
        self.refresh_rate_menu.pack(side="right", padx=4)

        self.refresh_speed_lbl = ctk.CTkLabel(
            header_frame_top, text="Refresh Speed:", font=self.font_small
        )
        self.refresh_speed_lbl.pack(side="right", padx=(4, 2))

        self.ctrl_tip_lbl = ctk.CTkLabel(
            header_frame_top,
            text="💡 Tip: Hold Ctrl to freeze!",
            font=self.font_small,
        )
        self.ctrl_tip_lbl.pack(side="right", padx=(4, 6))

        self.top3_container = ctk.CTkFrame(frame, fg_color="transparent")
        self.top3_container.pack(side="top", fill="x", padx=4, pady=4)
        self._build_top3_slots()

        sub_toolbar = ctk.CTkFrame(frame, fg_color="transparent")
        sub_toolbar.pack(side="top", fill="x", padx=8, pady=(10, 4))

        self.sub_impact_lbl = ctk.CTkLabel(
            sub_toolbar,
            text="⚡High Impact Queue (Ranks 4 - 10)",
            font=self.font_bold,
        )
        self.sub_impact_lbl.pack(side="left", anchor="w")

        self.btn_clear_junk = ctk.CTkButton(
            sub_toolbar,
            text="🗑️ Clear Junk",
            fg_color="#d97706",
            hover_color="#b45309",
            text_color="#ffffff",
            width=100,
            height=26,
            font=self.font_bold,
            command=self.clear_junk_files,
        )
        self.btn_clear_junk.pack(side="right", padx=4)

        self.btn_clean_ram = ctk.CTkButton(
            sub_toolbar,
            text="🧹 Clean RAM",
            fg_color="#16a34a",
            hover_color="#15803d",
            text_color="#ffffff",
            width=100,
            height=26,
            font=self.font_bold,
            command=self.clean_ram_memory,
        )
        self.btn_clean_ram.pack(side="right", padx=4)

        self.rank_lower_scroll = ctk.CTkScrollableFrame(frame, height=200)
        self.rank_lower_scroll.pack(side="top", fill="both", expand=True, padx=4, pady=4)
        self._build_lower_rank_slots()

    def _build_top3_slots(self):
        self.top3_slots = []
        for idx in range(3):
            card = ctk.CTkFrame(
                self.top3_container,
                fg_color="#181b20",
                border_color="#dc2626",
                border_width=2,
                corner_radius=8,
            )
            card.pack(side="left", fill="both", expand=True, padx=4, pady=4)

            rank_lbl = ctk.CTkLabel(
                card,
                text=f"🔥 RANK #{idx+1} HIGH IMPACT",
                font=self.font_small,
                text_color="#ef4444",
            )
            rank_lbl.pack(anchor="w", padx=8, pady=(6, 2))

            name_row = ctk.CTkFrame(card, fg_color="transparent")
            name_row.pack(fill="x", padx=8, pady=0)

            icon_lbl = ctk.CTkLabel(name_row, text="", width=18)
            icon_lbl.pack(side="left", padx=(0, 4))

            name_lbl = ctk.CTkLabel(
                name_row,
                text="Scanning...",
                font=self.font_header,
                anchor="w",
                text_color="#f3f4f6",
            )
            name_lbl.pack(side="left", fill="x", expand=True)

            pid_lbl = ctk.CTkLabel(
                card, text="PID: - | User: -", font=self.font_small, text_color="#9ca3af"
            )
            pid_lbl.pack(anchor="w", padx=8, pady=(0, 4))

            stats_lbl = ctk.CTkLabel(
                card,
                text="CPU: 0.0%   |   RAM: 0.0 MB",
                font=self.font_bold,
                text_color="#f59e0b",
            )
            stats_lbl.pack(anchor="w", padx=8, pady=2)

            btn_kill = ctk.CTkButton(
                card,
                text="⚡ Kill Task Now",
                fg_color="#dc2626",
                hover_color="#991b1b",
                text_color="#ffffff",
                height=26,
                font=self.font_bold,
            )
            btn_kill.pack(fill="x", padx=8, pady=(6, 8))

            slot = {
                "card": card,
                "icon_lbl": icon_lbl,
                "name_lbl": name_lbl,
                "pid_lbl": pid_lbl,
                "stats_lbl": stats_lbl,
                "btn_kill": btn_kill,
                "proc": None,
                "last_icon_exe": None,
            }
            for w in (card, rank_lbl, name_row, icon_lbl, name_lbl, pid_lbl, stats_lbl):
                w.bind(
                    "<Button-3>", lambda e, s=slot: self._show_slot_context_menu(e, s)
                )
            self.top3_slots.append(slot)

    def _build_lower_rank_slots(self):
        self.lower_rank_slots = []
        for idx in range(7):
            row_frame = ctk.CTkFrame(
                self.rank_lower_scroll, fg_color="#1f2329", corner_radius=6
            )
            row_frame.pack(fill="x", padx=4, pady=2)

            rank_tag = ctk.CTkLabel(
                row_frame,
                text=f"#{idx+4}",
                font=self.font_bold,
                text_color="#eab308",
                width=26,
            )
            rank_tag.pack(side="left", padx=4)

            icon_lbl = ctk.CTkLabel(row_frame, text="", width=18)
            icon_lbl.pack(side="left", padx=(2, 2))

            lbl_info = ctk.CTkLabel(
                row_frame,
                text="-",
                font=self.font_bold,
                anchor="w",
                text_color="#f3f4f6",
            )
            lbl_info.pack(side="left", padx=6, pady=5, fill="x", expand=True)

            btn_quick_kill = ctk.CTkButton(
                row_frame,
                text="🛑 Kill",
                fg_color="#dc2626",
                hover_color="#b91c1c",
                text_color="#ffffff",
                width=60,
                height=22,
                font=self.font_normal,
            )
            btn_quick_kill.pack(side="right", padx=8, pady=5)

            slot = {
                "row": row_frame,
                "rank_tag": rank_tag,
                "icon_lbl": icon_lbl,
                "lbl_info": lbl_info,
                "btn_kill": btn_quick_kill,
                "proc": None,
                "last_icon_exe": None,
            }
            for w in (row_frame, rank_tag, icon_lbl, lbl_info):
                w.bind(
                    "<Button-3>", lambda e, s=slot: self._show_slot_context_menu(e, s)
                )
            self.lower_rank_slots.append(slot)

    def _show_slot_context_menu(self, event, slot):
        proc = slot.get("proc")
        if proc:
            self.show_modern_context_menu(event, proc)

    # --- RAM and Junk Cleanup ---
    def clean_ram_memory(self):
        def _clean_worker():
            try:
                import gc

                gc.collect()
                if os.name != "nt":
                    self.after(
                        0,
                        lambda: messagebox.showinfo(
                            "RAM Cleanup",
                            "Working-set optimization is available on Windows only. Python memory cleanup was completed.",
                        ),
                    )
                    return
                k32 = ctypes.windll.kernel32
                ps = ctypes.windll.psapi
                freed = 0
                for p in psutil.process_iter(["pid"]):
                    try:
                        handle = k32.OpenProcess(0x001F0FFF, False, p.info["pid"])
                        if handle:
                            ps.EmptyWorkingSet(handle)
                            k32.CloseHandle(handle)
                            freed += 1
                    except Exception:
                        pass
                self.log_action(
                    f"Successfully optimized RAM working sets across {freed} background processes."
                )
                self.after(
                    0,
                    lambda: messagebox.showinfo(
                        "RAM Cleaned",
                        f"Successfully cleaned and optimized RAM across {freed} processes!",
                    ),
                )
                self.refresh_processes()
            except Exception as e:
                self.log_action(f"RAM cleaning error: {e}", success=False)

        threading.Thread(target=_clean_worker, daemon=True).start()

    def clear_junk_files(self):
        def _junk_worker():
            try:
                temp_dirs = [
                    os.environ.get("TEMP"),
                    os.path.join(
                        os.environ.get("SystemRoot", "C:\\Windows"), "Temp"
                    ),
                ]
                deleted_count = 0
                freed_bytes = 0
                for d in temp_dirs:
                    if d and os.path.exists(d):
                        for root, dirs, files in os.walk(d):
                            for file in files:
                                fpath = os.path.join(root, file)
                                try:
                                    fsize = os.path.getsize(fpath)
                                    os.remove(fpath)
                                    deleted_count += 1
                                    freed_bytes += fsize
                                except Exception:
                                    pass
                freed_mb = round(freed_bytes / (1024 * 1024), 2)
                self.log_action(
                    f"Cleared {deleted_count} temporary junk files, freeing {freed_mb} MB."
                )
                self.after(
                    0,
                    lambda: messagebox.showinfo(
                        "Junk Cleaned",
                        f"Successfully cleared {deleted_count} temporary files, freeing {freed_mb} MB!",
                    ),
                )
            except Exception as e:
                self.log_action(f"Junk cleaning error: {e}", success=False)

        threading.Thread(target=_junk_worker, daemon=True).start()

    # --- All Processes Tab ---
    def setup_processes_tab(self):
        frame = self.tab_processes

        toolbar = ctk.CTkFrame(frame, fg_color="transparent")
        toolbar.pack(side="top", fill="x", padx=4, pady=4)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", self.schedule_process_filter)
        self.txt_search = ctk.CTkEntry(
            toolbar,
            placeholder_text="🔍 Search Processes or PID...",
            textvariable=self.search_var,
            width=165,
        )
        self.txt_search.pack(side="left", padx=3)

        self.hide_ms_proc_var = ctk.BooleanVar(value=False)
        self.chk_hide_ms_proc = ctk.CTkCheckBox(
            toolbar,
            text="Hide MS Services",
            variable=self.hide_ms_proc_var,
            command=self.populate_processes_list,
            font=self.font_normal,
            width=112,
        )
        self.chk_hide_ms_proc.pack(side="left", padx=4)

        if not hasattr(self, "stop_auto_refresh_var"):
            self.stop_auto_refresh_var = ctk.BooleanVar(value=False)

        # Shared variable with High Impact's Stop Auto Refresh checkbox
        self.chk_proc_stop_auto_refresh = ctk.CTkCheckBox(
            toolbar,
            text="Stop Auto Refresh",
            variable=self.stop_auto_refresh_var,
            command=self.on_stop_auto_refresh_toggle,
            font=self.font_normal,
            width=122,
        )
        self.chk_proc_stop_auto_refresh.pack(side="left", padx=4)

        # Refresh button beside Stop Auto Refresh
        self.btn_proc_manual_refresh = ctk.CTkButton(
            toolbar,
            text="🔄 Refresh",
            fg_color="#16a34a",
            hover_color="#15803d",
            text_color="#ffffff",
            width=80,
            height=26,
            font=self.font_bold,
            command=self.refresh_processes,
        )
        self.btn_proc_manual_refresh.pack(side="left", padx=4)

        if not hasattr(self, "hide_sys_impact_var"):
            self.hide_sys_impact_var = ctk.BooleanVar(value=False)

        # Shared variable with High Impact's Hide the System Impact checkbox
        self.chk_proc_hide_sys_impact = ctk.CTkCheckBox(
            toolbar,
            text="Hide the System Impact",
            variable=self.hide_sys_impact_var,
            command=self.on_hide_sys_impact_toggle,
            font=self.font_normal,
            width=145,
        )
        self.chk_proc_hide_sys_impact.pack(side="left", padx=4)

        self.sort_mode_var = ctk.StringVar(value="CPU Usage")
        self.sort_menu = ctk.CTkOptionMenu(
            toolbar,
            values=["CPU Usage", "Memory Usage", "Disk Usage", "Process Name"],
            variable=self.sort_mode_var,
            command=lambda _: self.populate_processes_list(),
            width=125,
        )
        self.sort_menu.set("CPU Usage")
        self.sort_menu.pack(side="left", padx=4)

        # Right-side action & refresh rate controls beside Terminate Process
        self.btn_kill_selected = ctk.CTkButton(
            toolbar,
            text="🛑 Terminate Process",
            fg_color="#dc2626",
            hover_color="#b91c1c",
            text_color="#ffffff",
            width=132,
            command=self.kill_selected_processes,
        )
        self.btn_kill_selected.pack(side="right", padx=3)

        self.proc_refresh_rate_menu = ctk.CTkOptionMenu(
            toolbar,
            values=list(self.REFRESH_RATES.keys()),
            command=self.on_refresh_rate_change,
            width=115,
            height=28,
        )
        self.proc_refresh_rate_menu.set(self.refresh_rate_var.get())
        self.proc_refresh_rate_menu.pack(side="right", padx=3)

        self.proc_refresh_speed_lbl = ctk.CTkLabel(
            toolbar, text="Refresh Speed:", font=self.font_small
        )
        self.proc_refresh_speed_lbl.pack(side="right", padx=(4, 2))

        self.proc_ctrl_tip_lbl = ctk.CTkLabel(
            toolbar,
            text="💡 Tip: Hold Ctrl to freeze!",
            font=self.font_small,
        )
        self.proc_ctrl_tip_lbl.pack(side="right", padx=(4, 4))

        self.processes_scroll = ctk.CTkScrollableFrame(
            frame, label_text="Active System Processes"
        )
        self.processes_scroll.pack(
            side="bottom", fill="both", expand=True, padx=4, pady=8
        )
        self._cancel_soft_shift()
        self._pending_order_pids = []
        self._last_sort_ranks = {}
        self.proc_rows = {}
        self._last_rendered_order = []

    # --- System Resources Info Tab ---
    def launch_win_tool(self, tool_label, cmd_args, use_shell=False):
        try:
            if os.name != "nt":
                messagebox.showinfo(
                    "Windows Tool", f"{tool_label} is available on Windows."
                )
                return
            if use_shell:
                subprocess.Popen(cmd_args, shell=True)
            else:
                subprocess.Popen(cmd_args)
            self.log_action(f"Launched Windows built-in tool: {tool_label}")
        except Exception as e:
            self.log_action(f"Failed to launch {tool_label}: {e}", success=False)
            messagebox.showerror("Launch Error", f"Could not open {tool_label}:\n{e}")

    def setup_specs_tab(self):
        frame = self.tab_specs
        theme = self.themes[self.current_theme_name]

        for child in frame.winfo_children():
            child.destroy()

        frame.configure(fg_color=theme["fg"])

        card = ctk.CTkFrame(
            frame,
            fg_color=theme["card"],
            border_color=theme["border"],
            border_width=1,
            corner_radius=12,
        )
        card.pack(fill="both", expand=True, padx=16, pady=16)

        header_lbl = ctk.CTkLabel(
            card,
            text="🖥️ System Information & Diagnostics",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=theme["accent"],
        )
        header_lbl.pack(pady=(28, 6))

        note_lbl = ctk.CTkLabel(
            card,
            text="Just use built-in Windows Info-Tools it has all the info you need nothing to add here",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=theme["text"],
        )
        note_lbl.pack(pady=(0, 24))

        buttons_frame = ctk.CTkFrame(card, fg_color="transparent")
        buttons_frame.pack(fill="x", padx=28, pady=10)
        buttons_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="wintools")

        # 1. DirectX Diagnostic -> Yellow
        dx_box = ctk.CTkFrame(
            buttons_frame,
            fg_color=theme["row"],
            border_color=theme["border"],
            border_width=1,
            corner_radius=10,
        )
        dx_box.grid(row=0, column=0, padx=8, pady=8, sticky="nsew")
        ctk.CTkLabel(
            dx_box,
            text="🎮 DirectX Diagnostic",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#eab308",
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            dx_box,
            text="Display, Sound & Drivers (dxdiag)",
            font=self.font_small,
            text_color=theme["subtext"],
        ).pack(pady=(0, 14))
        ctk.CTkButton(
            dx_box,
            text="Open dxdiag",
            height=42,
            text_color="#0f172a",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#eab308",
            hover_color="#ca8a04",
            command=lambda: self.launch_win_tool(
                "DirectX Diagnostic (dxdiag)", ["dxdiag.exe"]
            ),
        ).pack(fill="x", padx=16, pady=(0, 18))

        # 2. System Information -> Blue
        ms_box = ctk.CTkFrame(
            buttons_frame,
            fg_color=theme["row"],
            border_color=theme["border"],
            border_width=1,
            corner_radius=10,
        )
        ms_box.grid(row=0, column=1, padx=8, pady=8, sticky="nsew")
        ctk.CTkLabel(
            ms_box,
            text="📋 System Information",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#2563eb",
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            ms_box,
            text="Hardware & OS Summary (msinfo32)",
            font=self.font_small,
            text_color=theme["subtext"],
        ).pack(pady=(0, 14))
        ctk.CTkButton(
            ms_box,
            text="Open System Info",
            height=42,
            text_color="#ffffff",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2563eb",
            hover_color="#1d4ed8",
            command=lambda: self.launch_win_tool(
                "System Information (msinfo32)", ["msinfo32.exe"]
            ),
        ).pack(fill="x", padx=16, pady=(0, 18))

        # 3. This PC Properties -> Green
        pc_box = ctk.CTkFrame(
            buttons_frame,
            fg_color=theme["row"],
            border_color=theme["border"],
            border_width=1,
            corner_radius=10,
        )
        pc_box.grid(row=0, column=2, padx=8, pady=8, sticky="nsew")
        ctk.CTkLabel(
            pc_box,
            text="💻 This PC Properties",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#10b981",
        ).pack(pady=(18, 4))
        ctk.CTkLabel(
            pc_box,
            text="About PC, Specs & System Settings",
            font=self.font_small,
            text_color=theme["subtext"],
        ).pack(pady=(0, 14))
        ctk.CTkButton(
            pc_box,
            text="Open This PC Properties",
            height=42,
            text_color="#ffffff",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#10b981",
            hover_color="#059669",
            command=lambda: self.launch_win_tool(
                "This PC Properties", "start ms-settings:about", use_shell=True
            ),
        ).pack(fill="x", padx=16, pady=(0, 18))

    # --- Logs & History Tab ---
    def setup_logs_tab(self):
        frame = self.tab_logs

        for child in frame.winfo_children():
            child.destroy()

        toolbar = ctk.CTkFrame(frame, fg_color="transparent")
        toolbar.pack(side="top", fill="x", padx=4, pady=4)

        btn_clear_logs = ctk.CTkButton(
            toolbar,
            text="🧹 Clear Logs",
            fg_color="#475569",
            hover_color="#334155",
            text_color="#ffffff",
            width=90,
            command=self.clear_logs,
        )
        btn_clear_logs.pack(side="left", padx=4)

        btn_hazards_report = ctk.CTkButton(
            toolbar,
            text="📊 Hazards Report",
            fg_color="#ca8a04",
            hover_color="#a16207",
            text_color="#0f172a",
            width=120,
            command=self.show_historical_report,
        )
        btn_hazards_report.pack(side="left", padx=8)

        self.logs_textbox = ctk.CTkTextbox(frame, wrap="word", font=self.font_console)
        self.logs_textbox.pack(
            side="bottom", fill="both", expand=True, padx=4, pady=8
        )
        initial_text = "=== JustTask Log Center Initialized ===\n"
        if self.action_logs:
            initial_text += "".join(self.action_logs)
        self.logs_textbox.insert("0.0", initial_text)
        self.logs_textbox.configure(state="disabled")

    def record_launch_hazard_history(self):
        if self.recorded_launch_history or not self.raw_processes:
            return
        self.recorded_launch_history = True
        try:
            top3_snapshot = [
                {"name": p["name"], "cpu": p["cpu"], "mem_mb": p["mem_mb"]}
                for p in self.raw_processes[:3]
            ]

            history_data = []
            if os.path.exists(self.history_file):
                with open(self.history_file, "r", encoding="utf-8") as f:
                    try:
                        history_data = json.load(f)
                    except Exception:
                        history_data = []

            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            history_data.append({"timestamp": now_str, "top_hazards": top3_snapshot})

            if len(history_data) > 150:
                history_data = history_data[-150:]

            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(history_data, f, indent=2)
        except Exception as e:
            self.log_action(f"Failed to record hazard history: {e}", success=False)

    def show_historical_report(self):
        theme = self.themes[self.current_theme_name]
        report_win = ctk.CTkToplevel(self)
        report_win.title("📊 Historical Top Hazards Report (Days & Months)")
        report_win.geometry("700x550")
        report_win.minsize(500, 400)
        report_win.attributes("-topmost", True)

        top_frame = ctk.CTkFrame(report_win, fg_color="transparent")
        top_frame.pack(fill="x", padx=15, pady=(15, 5))

        lbl_title = ctk.CTkLabel(
            top_frame,
            text="Collected Resource Hazards Over Time",
            font=ctk.CTkFont(size=15, weight="bold"),
            text_color=theme["accent"],
        )
        lbl_title.pack(side="left", anchor="w")

        def clear_history_file():
            if messagebox.askyesno(
                "Confirm Clear History",
                "Are you sure you want to delete all historical hazard logs?",
                parent=report_win,
            ):
                try:
                    if os.path.exists(self.history_file):
                        os.remove(self.history_file)
                    textbox.configure(state="normal")
                    textbox.delete("0.0", "end")
                    textbox.insert(
                        "0.0", "=== Historical hazard logs cleared successfully. ===\n"
                    )
                    textbox.configure(state="disabled")
                    self.log_action("Cleared all historical hazard logs.")
                except Exception as e:
                    messagebox.showerror(
                        "Error", f"Failed to clear history: {e}", parent=report_win
                    )

        btn_clear_hist = ctk.CTkButton(
            top_frame,
            text="🗑️ Clear History",
            fg_color="#dc2626",
            hover_color="#991b1b",
            text_color="#ffffff",
            width=110,
            height=26,
            command=clear_history_file,
        )
        btn_clear_hist.pack(side="right")

        lbl_sub = ctk.CTkLabel(
            report_win,
            text="Grouped by time periods (Last 24 Hours, Last Month, etc.) from session snapshots:",
            font=self.font_normal,
            text_color=theme["subtext"],
        )
        lbl_sub.pack(anchor="w", padx=15, pady=(0, 10))

        textbox = ctk.CTkTextbox(report_win, wrap="word", font=self.font_console)
        textbox.pack(fill="both", expand=True, padx=15, pady=10)

        report_content = ""
        try:
            if os.path.exists(self.history_file):
                with open(self.history_file, "r", encoding="utf-8") as f:
                    history_data = json.load(f)
                    if not history_data:
                        report_content = "No historical hazard entries recorded yet.\n"
                    else:
                        now = datetime.datetime.now()
                        last_24h, last_7d, last_30d, older = [], [], [], []

                        for entry in history_data:
                            t_stamp_str = entry.get("timestamp", "")
                            try:
                                dt = datetime.datetime.strptime(
                                    t_stamp_str, "%Y-%m-%d %H:%M"
                                )
                            except Exception:
                                dt = now

                            diff = now - dt
                            if diff <= datetime.timedelta(hours=24):
                                last_24h.append(entry)
                            elif diff <= datetime.timedelta(days=7):
                                last_7d.append(entry)
                            elif diff <= datetime.timedelta(days=30):
                                last_30d.append(entry)
                            else:
                                older.append(entry)

                        def format_group(title, entries):
                            if not entries:
                                return ""
                            out = "═══════════════════════════════════════════\n"
                            out += f"📌 {title} ({len(entries)} sessions)\n"
                            out += "═══════════════════════════════════════════\n"
                            for entry in reversed(entries):
                                t_stamp = entry.get("timestamp", "Unknown Time")
                                out += f"  🕒 Session: {t_stamp}\n"
                                for i, haz in enumerate(entry.get("top_hazards", [])):
                                    out += (
                                        f"     #{i+1}: {haz.get('name')} "
                                        f"(CPU: {haz.get('cpu')}% | RAM: {haz.get('mem_mb')} MB)\n"
                                    )
                                out += "\n"
                            return out

                        report_content += format_group("Last 24 Hours / Today", last_24h)
                        report_content += format_group(
                            "Last 7 Days (This Week)", last_7d
                        )
                        report_content += format_group(
                            "Last 30 Days (This Month)", last_30d
                        )
                        report_content += format_group(
                            "Older History (> 30 Days)", older
                        )
            else:
                report_content = (
                    "No history file found yet. Restart the app or wait for a fresh session snapshot.\n"
                )
        except Exception as e:
            report_content = f"Error reading hazard history: {e}\n"

        textbox.insert("0.0", report_content)
        textbox.configure(state="disabled")

    # --- Logging & Dialogs ---
    def log_action(self, message, success=True):
        prefix = "[SUCCESS]" if success else "[FAILED/NOTE]"
        log_entry = f"{prefix} {message}\n"
        self.action_logs.append(log_entry)
        try:
            self.logs_textbox.configure(state="normal")
            self.logs_textbox.insert("end", log_entry)
            self.logs_textbox.see("end")
            self.logs_textbox.configure(state="disabled")
        except Exception:
            pass

    def clear_logs(self):
        self.action_logs.clear()
        self.logs_textbox.configure(state="normal")
        self.logs_textbox.delete("0.0", "end")
        self.logs_textbox.insert("0.0", "=== Logs Cleared ===\n")
        self.logs_textbox.configure(state="disabled")

    def apply_theme(self, theme_name):
        if theme_name not in self.themes:
            theme_name = "Dark Mode"
        self.current_theme_name = theme_name
        theme = self.themes[theme_name]

        ctk.set_appearance_mode(theme["mode"])
        self.configure(fg_color=theme["bg"])
        self.header_frame.configure(fg_color=theme["fg"])
        self.title_label.configure(text_color=theme["accent"])

        for chk in (
            self.chk_ontop,
            self.chk_start_windows,
            self.chk_lite,
            self.chk_kill_all,
        ):
            chk.configure(
                text_color=theme["text"],
                fg_color=theme["accent"],
                hover_color=theme["accent_hover"],
                checkmark_color=theme["accent_text"],
            )

        self.opacity_label.configure(text_color=theme["subtext"])
        self.opacity_slider.configure(
            button_color=theme["accent"],
            button_hover_color=theme["accent_hover"],
            progress_color=theme["accent"],
        )

        self.theme_menu.configure(
            fg_color=theme["card"],
            button_color=theme["accent"],
            button_hover_color=theme["accent_hover"],
            text_color=theme["text"],
        )

        self.btn_save_settings.configure(
            fg_color=theme["card"],
            hover_color=theme["border"],
            text_color=theme["text"],
            border_color=theme["accent"],
            border_width=1,
        )

        self.tab_view.configure(
            fg_color=theme["fg"],
            segmented_button_fg_color=theme["bg"],
            segmented_button_selected_color=theme["accent"],
            segmented_button_selected_hover_color=theme["accent_hover"],
            segmented_button_unselected_color=theme["card"],
            segmented_button_unselected_hover_color=theme["border"],
            text_color=theme["text"],
            text_color_disabled=theme["subtext"],
        )

        if hasattr(self, "high_impact_header_lbl"):
            self.high_impact_header_lbl.configure(text_color=theme["accent"])
        if hasattr(self, "sub_impact_lbl"):
            self.sub_impact_lbl.configure(text_color=theme["text"])
        for chk_attr in (
            "chk_stop_auto_refresh",
            "chk_hide_sys_impact",
            "chk_hide_ms_proc",
            "chk_proc_stop_auto_refresh",
            "chk_proc_hide_sys_impact",
        ):
            if hasattr(self, chk_attr):
                getattr(self, chk_attr).configure(
                    text_color=theme["text"],
                    fg_color=theme["accent"],
                    hover_color=theme["accent_hover"],
                    checkmark_color=theme["accent_text"],
                )

        if hasattr(self, "refresh_speed_lbl"):
            self.refresh_speed_lbl.configure(text_color=theme["subtext"])
        if hasattr(self, "ctrl_tip_lbl"):
            self.ctrl_tip_lbl.configure(text_color=theme["subtext"])
        if hasattr(self, "refresh_rate_menu"):
            self.refresh_rate_menu.configure(
                fg_color=theme["card"],
                button_color=theme["accent"],
                button_hover_color=theme["accent_hover"],
                text_color=theme["text"],
            )
        if hasattr(self, "proc_refresh_speed_lbl"):
            self.proc_refresh_speed_lbl.configure(text_color=theme["subtext"])
        if hasattr(self, "proc_ctrl_tip_lbl"):
            self.proc_ctrl_tip_lbl.configure(text_color=theme["subtext"])
        if hasattr(self, "proc_refresh_rate_menu"):
            self.proc_refresh_rate_menu.configure(
                fg_color=theme["card"],
                button_color=theme["accent"],
                button_hover_color=theme["accent_hover"],
                text_color=theme["text"],
            )

        # Keep fixed semantic colors across all themes
        self.btn_contribute.configure(
            fg_color=theme["contribute"],
            hover_color=theme["contribute_hover"],
            text_color="#ffffff",
        )
        if hasattr(self, "btn_clean_ram"):
            self.btn_clean_ram.configure(
                fg_color=theme["success"],
                hover_color=theme["success_hover"],
                text_color="#ffffff",
            )
        if hasattr(self, "btn_clear_junk"):
            self.btn_clear_junk.configure(
                fg_color=theme["warning"],
                hover_color=theme["warning_hover"],
                text_color="#ffffff",
            )
        if hasattr(self, "btn_kill_selected"):
            self.btn_kill_selected.configure(
                fg_color=theme["danger"],
                hover_color=theme["danger_hover"],
                text_color="#ffffff",
            )
        if hasattr(self, "btn_high_manual_refresh"):
            self.btn_high_manual_refresh.configure(
                fg_color=theme["success"],
                hover_color=theme["success_hover"],
                text_color="#ffffff",
            )
        if hasattr(self, "btn_proc_manual_refresh"):
            self.btn_proc_manual_refresh.configure(
                fg_color=theme["success"],
                hover_color=theme["success_hover"],
                text_color="#ffffff",
            )

        if hasattr(self, "sort_menu"):
            self.sort_menu.configure(
                fg_color=theme["card"],
                button_color=theme["accent"],
                button_hover_color=theme["accent_hover"],
                text_color=theme["text"],
            )

        for slot in self.top3_slots:
            slot["card"].configure(
                fg_color=theme["card"],
                border_color=theme["danger"],
            )
            slot["name_lbl"].configure(text_color=theme["text"])
            slot["pid_lbl"].configure(text_color=theme["subtext"])
            slot["btn_kill"].configure(
                fg_color=theme["danger"],
                hover_color=theme["danger_hover"],
                text_color="#ffffff",
            )

        for slot in self.lower_rank_slots:
            slot["row"].configure(fg_color=theme["row"])
            slot["rank_tag"].configure(text_color=theme["accent_hover"])
            slot["lbl_info"].configure(text_color=theme["text"])
            slot["btn_kill"].configure(
                fg_color=theme["danger"],
                hover_color=theme["danger_hover"],
                text_color="#ffffff",
            )

        for row_info in self.proc_rows.values():
            row_info["frame"].configure(fg_color=theme["row"])
            row_info["chk"].configure(
                text_color=theme["text"],
                fg_color=theme["accent"],
                hover_color=theme["accent_hover"],
                checkmark_color=theme["accent_text"],
            )

        if hasattr(self, "tab_specs") and not self.lite_var.get():
            self.setup_specs_tab()

    def change_opacity(self, value):
        self.attributes("-alpha", value)

    def show_about_dialog(self):
        messagebox.showinfo(
            "About JustTask",
            "JustTask is a free open source task, high impact & system resource manager app made by IJUST-Apps." \
            "version 1.0.0 " \
            " TO check updates/Support click on Updates/Support button" \
                        ,
        )

    def show_donation_dialog(self):
        webbrowser.open("https://ko-fi.com/ijustapps")

    # --- Refresh Engine & Freeze Controls ---
    def _on_ctrl_press(self, _event=None):
        if not self.ctrl_paused:
            self.ctrl_paused = True
            self._cancel_scheduled_refresh()
            self._cancel_soft_shift()

    def _on_ctrl_release(self, _event=None):
        if self.ctrl_paused:
            self.ctrl_paused = False
            self._schedule_next_refresh()
            if self._pending_order_pids:
                self._schedule_soft_shift_step()

    def _on_focus_out(self, _event=None):
        if self.ctrl_paused:
            self.ctrl_paused = False
            self._schedule_next_refresh()
            if self._pending_order_pids:
                self._schedule_soft_shift_step()

    def on_refresh_rate_change(self, choice):
        if choice not in self.REFRESH_RATES:
            choice = self.DEFAULT_REFRESH_RATE
        self.set_refresh_rate_ui(choice)
        if choice == "Paused":
            self.stop_auto_refresh_var.set(True)
        elif self.stop_auto_refresh_var.get():
            self.stop_auto_refresh_var.set(False)
        self._cancel_scheduled_refresh()
        self._schedule_next_refresh()

    def on_stop_auto_refresh_toggle(self):
        stopped = self.stop_auto_refresh_var.get()
        if stopped:
            self._cancel_scheduled_refresh()
            self.log_action("Auto-refresh paused.")
        else:
            if self.refresh_rate_var.get() == "Paused":
                self.set_refresh_rate_ui(self.DEFAULT_REFRESH_RATE)
            self._schedule_next_refresh()
            self.log_action("Auto-refresh resumed.")

    def _cancel_scheduled_refresh(self):
        if self.refresh_after_id is not None:
            try:
                self.after_cancel(self.refresh_after_id)
            except Exception:
                pass
            self.refresh_after_id = None

    def _schedule_next_refresh(self):
        self._cancel_scheduled_refresh()
        if self.stop_auto_refresh_var.get() or self.ctrl_paused or self.menu_paused:
            return
        interval = self.REFRESH_RATES.get(self.refresh_rate_var.get(), 4000)
        if interval is None:
            return
        self.refresh_after_id = self.after(interval, self._auto_refresh_tick)

    def _auto_refresh_tick(self):
        self.refresh_after_id = None
        if self.stop_auto_refresh_var.get() or self.ctrl_paused or self.menu_paused:
            return
        if not self.is_refreshing:
            self.refresh_processes()
        self._schedule_next_refresh()

    # --- Process Sampling (Normalized 0-100% CPU & Disk I/O) ---
    def _prime_process_counters(self):
        now = time.monotonic()
        for p in psutil.process_iter(["pid"]):
            try:
                p.cpu_percent(interval=None)
                io = p.io_counters()
                self.last_io_sample[p.info["pid"]] = (
                    now,
                    io.read_bytes + io.write_bytes,
                )
            except Exception:
                pass

    def refresh_processes(self):
        if self.is_refreshing:
            return
        self.is_refreshing = True
        threading.Thread(target=self._load_processes_worker, daemon=True).start()

    def _load_processes_worker(self):
        try:
            now = time.monotonic()
            procs = []
            active_pids = set()
            total_raw_cpu = 0.0

            for p in psutil.process_iter(["pid", "name", "memory_info"]):
                try:
                    info = p.info
                    pid = info["pid"]
                    name = info.get("name") or f"PID {pid}"

                    if pid == 0 or name.lower() == "system idle process":
                        continue

                    active_pids.add(pid)
                    memory = info.get("memory_info")
                    mem_mb = (memory.rss / (1024 * 1024)) if memory else 0.0

                    raw_cpu = p.cpu_percent(interval=None)
                    norm_cpu = min(100.0, max(0.0, raw_cpu / self.cpu_count))
                    total_raw_cpu += norm_cpu

                    disk_mb_s = 0.0
                    try:
                        io = p.io_counters()
                        total_bytes = io.read_bytes + io.write_bytes
                        prev = self.last_io_sample.get(pid)
                        if prev is not None:
                            dt = now - prev[0]
                            if dt > 0.05 and total_bytes >= prev[1]:
                                disk_mb_s = (total_bytes - prev[1]) / dt / (
                                    1024 * 1024
                                )
                        self.last_io_sample[pid] = (now, total_bytes)
                    except (
                        psutil.NoSuchProcess,
                        psutil.AccessDenied,
                        psutil.ZombieProcess,
                        AttributeError,
                    ):
                        pass

                    cached_exe = self.exe_cache.get(pid, "")
                    is_essential_sys = self._is_essential_windows_process(
                        name, cached_exe
                    )

                    procs.append(
                        {
                            "pid": pid,
                            "name": name,
                            "cpu": round(norm_cpu, 1),
                            "mem_mb": round(mem_mb, 1),
                            "disk_mb_s": round(disk_mb_s, 2),
                            "exe": cached_exe,
                            "user": "System" if is_essential_sys else "User",
                            "is_ms": is_essential_sys,
                            "is_essential_sys": is_essential_sys,
                        }
                    )
                except (
                    psutil.NoSuchProcess,
                    psutil.AccessDenied,
                    psutil.ZombieProcess,
                    OSError,
                ):
                    continue

            if total_raw_cpu > 100.0:
                scale = 100.0 / total_raw_cpu
                for proc in procs:
                    proc["cpu"] = round(min(100.0, proc["cpu"] * scale), 1)

            stale_io_pids = set(self.last_io_sample.keys()) - active_pids
            for spid in stale_io_pids:
                self.last_io_sample.pop(spid, None)

            stale_exe_pids = set(self.exe_cache.keys()) - active_pids
            for spid in stale_exe_pids:
                self.exe_cache.pop(spid, None)

            procs.sort(
                key=lambda x: (x["cpu"], x["mem_mb"], x["disk_mb_s"]), reverse=True
            )

            # Enrich top 25 candidates in background thread and re-verify essential Windows path
            for proc in procs[:25]:
                try:
                    p_obj = psutil.Process(proc["pid"])
                    proc["user"] = p_obj.username()
                    exe = p_obj.exe()
                    if exe and os.path.exists(exe):
                        proc["exe"] = exe
                        self.exe_cache[proc["pid"]] = exe
                        essential = self._is_essential_windows_process(
                            proc["name"], exe
                        )
                        proc["is_ms"] = essential
                        proc["is_essential_sys"] = essential
                except Exception:
                    pass

            self.raw_processes = procs

            if not self.recorded_launch_history:
                self.record_launch_hazard_history()

            self.after(0, self.populate_high_impact_tab)
            if not self.lite_var.get() and self.tab_view.get() == "💻 All Processes":
                self.after(0, self.populate_processes_list)
        except Exception as e:
            self.after(
                0,
                lambda err=e: self.log_action(
                    f"Process scan error: {err}", success=False
                ),
            )
        finally:
            self.is_refreshing = False

    # --- High Impact Cards & List (In-Place Update) ---
    def _apply_slot_icon(self, slot, exe_path):
        if slot.get("last_icon_exe") == exe_path:
            return
        slot["last_icon_exe"] = exe_path
        icon_img = self.get_app_mini_icon(exe_path)
        if icon_img is not None:
            slot["icon_lbl"].configure(image=icon_img, text="")
        else:
            slot["icon_lbl"].configure(image="", text="")

    def _get_high_impact_candidates(self):
        hide_sys = (
            bool(self.hide_sys_impact_var.get())
            if hasattr(self, "hide_sys_impact_var")
            else False
        )
        candidates = []
        for proc in self.raw_processes:
            if proc["name"].strip().lower() in self.whitelisted_names:
                continue
            if hide_sys and proc.get("is_essential_sys", proc["is_ms"]):
                continue
            candidates.append(proc)
        return candidates

    def populate_high_impact_tab(self):
        candidates = self._get_high_impact_candidates()
        top3 = candidates[:3]
        lower_ranks = candidates[3:10]

        for idx, slot in enumerate(self.top3_slots):
            if idx < len(top3):
                proc = top3[idx]
                slot["proc"] = proc
                self._apply_slot_icon(slot, proc.get("exe", ""))
                slot["name_lbl"].configure(text=proc["name"])
                slot["pid_lbl"].configure(
                    text=f"PID: {proc['pid']} | User: {proc['user']}"
                )
                slot["stats_lbl"].configure(
                    text=f"CPU: {proc['cpu']}%  |  RAM: {proc['mem_mb']} MB  |  Disk: {proc['disk_mb_s']} MB/s"
                )
                slot["btn_kill"].configure(
                    state="normal",
                    command=lambda p=proc: self.kill_specific_process(
                        p["pid"], p["name"]
                    ),
                )
            else:
                slot["proc"] = None
                self._apply_slot_icon(slot, "")
                slot["name_lbl"].configure(text="Idle")
                slot["pid_lbl"].configure(text="PID: - | User: -")
                slot["stats_lbl"].configure(text="CPU: 0.0%  |  RAM: 0.0 MB")
                slot["btn_kill"].configure(state="disabled")

        for idx, slot in enumerate(self.lower_rank_slots):
            if idx < len(lower_ranks):
                proc = lower_ranks[idx]
                slot["proc"] = proc
                self._apply_slot_icon(slot, proc.get("exe", ""))
                name_text = (
                    f"{proc['name']} (PID: {proc['pid']})   • CPU: {proc['cpu']}% | "
                    f"RAM: {proc['mem_mb']} MB | Disk: {proc['disk_mb_s']} MB/s"
                )
                slot["lbl_info"].configure(text=name_text)
                slot["btn_kill"].configure(
                    state="normal",
                    command=lambda p=proc: self.kill_specific_process(
                        p["pid"], p["name"]
                    ),
                )
            else:
                slot["proc"] = None
                self._apply_slot_icon(slot, "")
                slot["lbl_info"].configure(text="-")
                slot["btn_kill"].configure(state="disabled")

    # --- All Processes List (No-Blink Soft Reordering) ---
    def schedule_process_filter(self, *_):
        if self.search_after_id is not None:
            try:
                self.after_cancel(self.search_after_id)
            except Exception:
                pass
        self.search_after_id = self.after(180, self.populate_processes_list)

    def _on_proc_check_toggle(self, pid, var):
        if var.get():
            self.selected_pids.add(pid)
        else:
            self.selected_pids.discard(pid)

    def _stabilize_process_order(self, visible_list, sort_mode):
        if not self._last_rendered_order or sort_mode == "Process Name":
            self._last_sort_ranks = {p["pid"]: idx for idx, p in enumerate(visible_list)}
            return visible_list

        prev_ranks = self._last_sort_ranks
        dampened_items = []
        for idx, proc in enumerate(visible_list):
            pid = proc["pid"]
            prev_idx = prev_ranks.get(pid)
            if prev_idx is None:
                effective_rank = float(idx)
            else:
                diff = abs(idx - prev_idx)
                if diff <= 2:
                    effective_rank = float(prev_idx)
                else:
                    effective_rank = prev_idx + (idx - prev_idx) * 0.55
            dampened_items.append((effective_rank, idx, proc))

        dampened_items.sort(key=lambda item: (item[0], item[1]))
        stabilized = [item[2] for item in dampened_items]
        self._last_sort_ranks = {p["pid"]: idx for idx, p in enumerate(stabilized)}
        return stabilized

    def _cancel_soft_shift(self):
        if self._soft_shift_after_id is not None:
            try:
                self.after_cancel(self._soft_shift_after_id)
            except Exception:
                pass
            self._soft_shift_after_id = None

    def _schedule_soft_shift_step(self):
        if self._soft_shift_after_id is not None:
            return
        self._soft_shift_after_id = self.after(24, self._run_soft_shift_step)

    def _run_soft_shift_step(self):
        self._soft_shift_after_id = None
        if self.lite_var.get() or not hasattr(self, "processes_scroll"):
            self._pending_order_pids = []
            return
        if self.ctrl_paused or self.menu_paused:
            return

        target_pids = [
            pid for pid in self._pending_order_pids if pid in self.proc_rows
        ]
        if not target_pids:
            self._last_rendered_order = [
                pid for pid in self._last_rendered_order if pid in self.proc_rows
            ]
            return

        moved_this_step = 0
        max_moves_per_step = 4
        current_children = list(self.processes_scroll.pack_slaves())

        for idx, pid in enumerate(target_pids):
            frame = self.proc_rows[pid]["frame"]
            next_frame = None
            for next_pid in target_pids[idx + 1 :]:
                nf = self.proc_rows[next_pid]["frame"]
                if nf in current_children:
                    next_frame = nf
                    break

            try:
                if next_frame is not None:
                    cur_pos = (
                        current_children.index(frame)
                        if frame in current_children
                        else -1
                    )
                    next_pos = current_children.index(next_frame)
                    if cur_pos == -1 or cur_pos > next_pos:
                        frame.pack(fill="x", padx=4, pady=2, before=next_frame)
                        current_children = list(self.processes_scroll.pack_slaves())
                        moved_this_step += 1
                else:
                    if frame not in current_children or current_children[-1] != frame:
                        frame.pack(fill="x", padx=4, pady=2)
                        current_children = list(self.processes_scroll.pack_slaves())
                        moved_this_step += 1
            except Exception:
                pass

            if moved_this_step >= max_moves_per_step:
                break

        if moved_this_step > 0:
            self._schedule_soft_shift_step()
        else:
            self._last_rendered_order = list(target_pids)
            self._pending_order_pids = []

    def populate_processes_list(self):
        self.search_after_id = None
        if not hasattr(self, "processes_scroll") or self.lite_var.get():
            return

        theme = self.themes[self.current_theme_name]
        search_query = (
            self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        )
        hide_ms = (
            self.hide_ms_proc_var.get()
            if hasattr(self, "hide_ms_proc_var")
            else False
        )
        hide_sys = (
            self.hide_sys_impact_var.get()
            if hasattr(self, "hide_sys_impact_var")
            else False
        )
        sort_mode = (
            self.sort_mode_var.get()
            if hasattr(self, "sort_mode_var")
            else "CPU Usage"
        )

        filtered = []
        for proc in self.raw_processes:
            is_essential = proc.get("is_essential_sys", proc["is_ms"])
            if (hide_ms or hide_sys) and is_essential:
                continue
            if search_query and (
                search_query not in proc["name"].lower()
                and search_query not in str(proc["pid"])
            ):
                continue
            filtered.append(proc)

        if sort_mode == "Memory Usage":
            filtered.sort(key=lambda x: x["mem_mb"], reverse=True)
        elif sort_mode == "Disk Usage":
            filtered.sort(key=lambda x: x["disk_mb_s"], reverse=True)
        elif sort_mode == "Process Name":
            filtered.sort(key=lambda x: x["name"].lower())
        else:
            filtered.sort(key=lambda x: (x["cpu"], x["mem_mb"]), reverse=True)

        visible_list = filtered[:120]
        stabilized_list = self._stabilize_process_order(visible_list, sort_mode)
        stabilized_pids = [p["pid"] for p in stabilized_list]
        stabilized_pid_set = set(stabilized_pids)

        # 1. Remove closed or filtered-out PIDs without blanking the list
        for pid in list(self.proc_rows.keys()):
            if pid not in stabilized_pid_set:
                row_info = self.proc_rows.pop(pid)
                try:
                    row_info["frame"].destroy()
                except Exception:
                    pass

        # 2. Update existing rows in-place and create only new rows (no pack_forget blink)
        for proc in stabilized_list:
            pid = proc["pid"]
            exe_path = proc.get("exe") or self.exe_cache.get(pid, "")
            is_wl = proc["name"].strip().lower() in self.whitelisted_names
            is_essential = proc.get("is_essential_sys", proc["is_ms"])
            display_text = (
                f"{proc['name']}   (PID: {pid})   • CPU: {proc['cpu']}% | "
                f"RAM: {proc['mem_mb']} MB | Disk: {proc['disk_mb_s']} MB/s"
            )
            if is_wl:
                badge_text = "[WHITELISTED]"
                badge_color = "#10b981"
            elif is_essential:
                badge_text = "[WINDOWS SYSTEM]"
                badge_color = theme["subtext"]
            else:
                badge_text = "[APP / USER]"
                badge_color = theme["accent_hover"]

            if pid in self.proc_rows:
                row_info = self.proc_rows[pid]
                row_info["proc"] = proc
                is_checked = pid in self.selected_pids
                if row_info["var"].get() != is_checked:
                    row_info["var"].set(is_checked)
                if row_info.get("last_text") != display_text:
                    row_info["last_text"] = display_text
                    row_info["chk"].configure(
                        text=display_text, text_color=theme["text"]
                    )
                if row_info.get("last_badge") != badge_text:
                    row_info["last_badge"] = badge_text
                    row_info["badge"].configure(
                        text=badge_text, text_color=badge_color
                    )
                if row_info.get("last_icon_exe") != exe_path:
                    row_info["last_icon_exe"] = exe_path
                    icon_img = self.get_app_mini_icon(exe_path)
                    row_info["icon_lbl"].configure(
                        image=icon_img if icon_img is not None else "", text=""
                    )
            else:
                row_frame = ctk.CTkFrame(
                    self.processes_scroll, fg_color=theme["row"], corner_radius=6
                )
                row_frame.pack(fill="x", padx=4, pady=2)

                var = ctk.BooleanVar(value=(pid in self.selected_pids))

                icon_img = self.get_app_mini_icon(exe_path)
                icon_lbl = ctk.CTkLabel(
                    row_frame,
                    text="",
                    image=icon_img if icon_img is not None else "",
                    width=18,
                )
                icon_lbl.pack(side="left", padx=(8, 2), pady=5)

                chk = ctk.CTkCheckBox(
                    row_frame,
                    text=display_text,
                    variable=var,
                    font=self.font_bold,
                    text_color=theme["text"],
                    fg_color=theme["accent"],
                    hover_color=theme["accent_hover"],
                    checkmark_color=theme["accent_text"],
                    command=lambda p_id=pid, v=var: self._on_proc_check_toggle(
                        p_id, v
                    ),
                )
                chk.pack(side="left", padx=4, pady=5)

                lbl_badge = ctk.CTkLabel(
                    row_frame,
                    text=badge_text,
                    font=self.font_small,
                    text_color=badge_color,
                )
                lbl_badge.pack(side="right", padx=12, pady=5)

                row_info = {
                    "frame": row_frame,
                    "var": var,
                    "icon_lbl": icon_lbl,
                    "chk": chk,
                    "badge": lbl_badge,
                    "proc": proc,
                    "last_icon_exe": exe_path,
                    "last_text": display_text,
                    "last_badge": badge_text,
                }
                self.proc_rows[pid] = row_info

                for w in (row_frame, icon_lbl, chk, lbl_badge):
                    w.bind(
                        "<Button-3>",
                        lambda e, p_id=pid: self._on_row_right_click(e, p_id),
                    )

        # 3. Gently reposition rows in small steps instead of wiping/re-packing all at once
        if stabilized_pids != self._last_rendered_order:
            self._pending_order_pids = list(stabilized_pids)
            if self.ctrl_paused or self.menu_paused or bool(self.selected_pids):
                self._cancel_soft_shift()
            else:
                self._schedule_soft_shift_step()
        else:
            self._last_rendered_order = stabilized_pids

    def _on_row_right_click(self, event, pid):
        row_info = self.proc_rows.get(pid)
        if row_info:
            self.show_modern_context_menu(event, row_info["proc"])

    # --- Modern Right-Click Context Menu ---
    def _close_active_popup_menu(self):
        if self.active_popup_menu is not None:
            try:
                self.active_popup_menu.destroy()
            except Exception:
                pass
            self.active_popup_menu = None
        if self.menu_paused:
            self.menu_paused = False
            self._schedule_next_refresh()
            if self._pending_order_pids:
                self._schedule_soft_shift_step()

    def show_modern_context_menu(self, event, proc):
        self._close_active_popup_menu()
        self.menu_paused = True
        self._cancel_scheduled_refresh()
        self._cancel_soft_shift()

        theme = self.themes[self.current_theme_name]
        popup = ctk.CTkToplevel(self)
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        popup.configure(fg_color=theme["border"])
        self.active_popup_menu = popup

        container = ctk.CTkFrame(
            popup,
            fg_color=theme["card"],
            border_color=theme["accent"],
            border_width=1,
            corner_radius=8,
        )
        container.pack(fill="both", expand=True, padx=1, pady=1)

        header = ctk.CTkLabel(
            container,
            text=f"  {proc['name']} (PID {proc['pid']})",
            font=self.font_small,
            text_color=theme["subtext"],
            anchor="w",
        )
        header.pack(fill="x", padx=8, pady=(6, 4))

        sep = ctk.CTkFrame(container, fg_color=theme["border"], height=1)
        sep.pack(fill="x", padx=6, pady=(0, 4))

        def run_and_close(fn):
            self._close_active_popup_menu()
            fn()

        btn_open = ctk.CTkButton(
            container,
            text="📂  Open File Location",
            fg_color="transparent",
            hover_color=theme["row"],
            text_color=theme["text"],
            anchor="w",
            height=30,
            corner_radius=6,
            font=self.font_normal,
            command=lambda p=proc: run_and_close(lambda: self.open_process_folder(p)),
        )
        btn_open.pack(fill="x", padx=6, pady=2)

        is_whitelisted = proc["name"].strip().lower() in self.whitelisted_names
        wl_label = (
            "✅  Remove from Whitelist"
            if is_whitelisted
            else "🛡️  Add to Whitelist"
        )
        btn_whitelist = ctk.CTkButton(
            container,
            text=wl_label,
            fg_color="transparent",
            hover_color=theme["row"],
            text_color="#10b981" if is_whitelisted else theme["text"],
            anchor="w",
            height=30,
            corner_radius=6,
            font=self.font_normal,
            command=lambda name=proc["name"]: run_and_close(
                lambda: self.toggle_process_whitelist(name)
            ),
        )
        btn_whitelist.pack(fill="x", padx=6, pady=2)

        kill_label = (
            "🛑  Kill App Tree Services"
            if self.kill_all_var.get()
            else "🛑  Kill Selected Process"
        )
        btn_kill = ctk.CTkButton(
            container,
            text=kill_label,
            fg_color=theme["danger"],
            hover_color=theme["danger_hover"],
            text_color="#ffffff",
            anchor="w",
            height=30,
            corner_radius=6,
            font=self.font_bold,
            command=lambda p=proc: run_and_close(
                lambda: self.kill_specific_process(p["pid"], p["name"])
            ),
        )
        btn_kill.pack(fill="x", padx=6, pady=(2, 6))

        popup.update_idletasks()
        w = max(220, popup.winfo_reqwidth())
        h = popup.winfo_reqheight()
        screen_w = self.winfo_screenwidth()
        screen_h = self.winfo_screenheight()
        x = min(event.x_root, screen_w - w - 8)
        y = min(event.y_root, screen_h - h - 8)
        popup.geometry(f"{w}x{h}+{x}+{y}")

        popup.bind("<Escape>", lambda _e: self._close_active_popup_menu())
        popup.bind("<FocusOut>", lambda _e: self.after(120, self._check_popup_focus))
        popup.focus_force()

    def _check_popup_focus(self):
        if self.active_popup_menu is None:
            return
        try:
            focused = self.focus_get()
            if focused is None or str(self.active_popup_menu) not in str(focused):
                self._close_active_popup_menu()
        except Exception:
            self._close_active_popup_menu()

    # --- Process Actions & Termination ---
    def open_process_folder(self, proc):
        exe_path = proc.get("exe") or self._resolve_process_exe(
            proc["pid"], proc["name"]
        )
        if exe_path and os.path.exists(exe_path):
            folder = os.path.dirname(exe_path)
            try:
                if os.name == "nt":
                    subprocess.Popen(
                        ["explorer", "/select,", os.path.normpath(exe_path)]
                    )
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", folder])
                else:
                    subprocess.Popen(["xdg-open", folder])
            except OSError as e:
                messagebox.showerror("Open Folder", str(e))
                return
            self.log_action(f"Opened folder for {proc['name']}: {folder}")
        else:
            messagebox.showinfo(
                "Location Unavailable",
                f"Executable location for PID {proc['pid']} ({proc['name']}) is protected or unavailable.",
            )
            self.log_action(
                f"Failed to locate process folder for {proc['name']}", success=False
            )

    def terminate_process_and_related(self, target_pid, target_name):
        kill_all = bool(self.kill_all_var.get())
        killed_count = 0
        try:
            target_proc = psutil.Process(target_pid)
            target_name_lower = (
                target_proc.name().lower()
                if target_proc.is_running()
                else target_name.lower()
            )

            if kill_all:
                procs_to_kill = target_proc.children(recursive=True)
                procs_to_kill.append(target_proc)
                for p in psutil.process_iter(["pid", "name"]):
                    try:
                        if (
                            p.info["name"]
                            and p.info["name"].lower() == target_name_lower
                        ):
                            if p not in procs_to_kill:
                                procs_to_kill.append(p)
                    except (
                        psutil.NoSuchProcess,
                        psutil.AccessDenied,
                        psutil.ZombieProcess,
                    ):
                        continue
            else:
                procs_to_kill = [target_proc]

            for p in procs_to_kill:
                try:
                    if p.is_running():
                        p.terminate()
                        killed_count += 1
                except Exception:
                    pass

            gone, alive = psutil.wait_procs(procs_to_kill, timeout=1.5)
            for p in alive:
                try:
                    if p.is_running():
                        p.kill()
                except Exception:
                    pass

            for p in procs_to_kill:
                self.selected_pids.discard(p.pid)

            if kill_all:
                self.log_action(
                    f"Terminated '{target_name}' (PID: {target_pid}) and {max(0, killed_count - 1)} related/child processes."
                )
                messagebox.showinfo(
                    "Processes Terminated",
                    f"Successfully terminated '{target_name}' and all related/child processes ({killed_count} total).",
                )
            else:
                self.log_action(
                    f"Terminated selected process '{target_name}' (PID: {target_pid})."
                )
                messagebox.showinfo(
                    "Process Terminated",
                    f"Successfully terminated '{target_name}' (PID: {target_pid}).",
                )
        except psutil.NoSuchProcess:
            self.selected_pids.discard(target_pid)
            self.log_action(
                f"Process PID {target_pid} no longer exists.", success=False
            )
            messagebox.showwarning(
                "Notice", "The selected process is no longer running."
            )
        except Exception as e:
            self.log_action(
                f"Failed to terminate '{target_name}': {e}", success=False
            )
            messagebox.showerror(
                "Error", f"Could not terminate process:\n{str(e)}"
            )

        self.refresh_processes()

    def kill_specific_process(self, pid, name):
        if self.kill_all_var.get():
            msg = f"Are you sure you want to terminate '{name}' (PID: {pid}) and all related/child processes?"
        else:
            msg = f"Are you sure you want to terminate only '{name}' (PID: {pid})?"
        confirm = messagebox.askyesno("Confirm Termination", msg)
        if not confirm:
            return
        self.terminate_process_and_related(pid, name)

    def kill_selected_processes(self):
        selected = [
            row_info["proc"]
            for pid, row_info in self.proc_rows.items()
            if pid in self.selected_pids or row_info["var"].get()
        ]
        if not selected:
            messagebox.showwarning(
                "Selection Required", "Please check at least one process to terminate."
            )
            return

        scope_txt = (
            "and all their related trees"
            if self.kill_all_var.get()
            else "(selected processes only)"
        )
        confirm = messagebox.askyesno(
            "Confirm Mass Termination",
            f"Are you sure you want to terminate {len(selected)} selected process(es) {scope_txt}?",
        )
        if not confirm:
            return

        for proc in selected:
            self.terminate_process_and_related(proc["pid"], proc["name"])


if __name__ == "__main__":
    ensure_admin()
    app = JustTaskApp()
    app.mainloop()
