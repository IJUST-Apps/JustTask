# ⚡ 📖 About JustTask

A **free & open-source**, high-impact focused task manager — fast, clean, and zero bloatware. Built by **IJUST-Apps**.

- 🚫 **No Bloatware**
- 🚫 **No Background Services or Telemetry**
- 🚫 **No Ads or Subscriptions**

---

## ✨ Features

- 🔥 **High Impact Focus Mode:** Instantly spotlights the **Top 3** heaviest resource consumers (plus Ranks **4–10**) with live CPU, RAM, and Disk usage so you can spot the problem and kill it in one click.
- 🌳 **KillApp Branches Control:** Choose whether to terminate just a **single process PID** or wipe out the **entire app tree** (child processes, helpers, and matching instances) at once.
- ⚡ **Lite Mode & Full Control:** Switch to **Lite Mode** for a minimal, ultra-fast High Impact view, or use the **All Processes** tab to search, sort (CPU, RAM, Disk, Name), and hide Microsoft system services.
- 🧹 **One-Click RAM & Junk Cleanup:** Built-in **Clean RAM** working-set optimization and **Clear Junk** temp-file cleaner to free memory and disk space fast.
- ⏸️ **Freeze & Custom Refresh Rates:** Pick **Low (4s)**, **Normal (1s)**, **High (0.5s)**, or **Paused** auto-refresh—or simply **hold `Ctrl`** to freeze the list while inspecting tasks.
- 📜 **Live Logs & Hazards History:** Real-time action logs with copy support, plus a **Hazards Report** that tracks your top resource hogs across the last 24 hours, 7 days, and 30 days.
- 🖥️ **System Tools Launcher:** Quick shortcuts to trusted Windows built-in tools (`dxdiag`, `msinfo32`, and **This PC Properties**).
- 🎨 **Clean, Customizable UI:** **Dark Mode** and **Light Mode** themes, **Always on Top** pin, **Opacity** slider, **Start with Windows**, and persistent **Save** settings.

---

## 🚀 Getting Started

### Option 1: Download Ready-to-Run `.exe` (Recommended)

1. Go to the [**Releases**](https://github.com/IJUST-Apps) page.
2. Download the latest `JustTask.exe` (or `.zip` archive).
3. Run the executable **as Administrator** (recommended for full process termination, RAM optimization, and executable path details).

### Option 2: Run from Python Source

1. Clone the repository:
   ```bash
   git clone https://github.com/IJUST-Apps/JustTask.git
   cd JustTask
   ```
2. Install dependencies and run from an elevated terminal:
   ```bash
   pip install customtkinter psutil pillow
   python JustTaskver1.py
   ```
   *(Update `JustTaskver1.py` above to match your main script filename.)*

---

## 🤝 Support, Updates & Contributions

- 🔄 **Updates & Source Code:** Follow the project, report bugs, or request features on GitHub:  
  👉 [**github.com/IJUST-Apps**](https://github.com/IJUST-Apps)
- ☕ **Support Development:** If **JustTask** helped tame a runaway app and you want to support future free, ad-free tools by **IJUST-Apps**, tips are always appreciated!  
  👉 [**ko-fi.com/ijustapps**](https://ko-fi.com/ijustapps)

---

## 🧪 Testing & Compatibility

**JustTask** is designed for **Windows** (with administrator elevation for full task control and RAM cleanup). Always review a process before terminating it—especially system services—as closing active apps can result in unsaved work being lost.

---

## ⚖️ License & Disclaimer

This project is licensed under the **GNU General Public License v3.0 (GPL-3.0)** — see the [LICENSE](LICENSE) file for full details.

> **Disclaimer:** This software is provided **"as is"**, without warranty of any kind, express or implied, in accordance with Sections 15 and 16 of the GNU GPL v3. You use this software at your own risk; the author (**IJUST-Apps**) is not liable for any data loss, accidental process termination, system changes, or damages resulting from its use.
