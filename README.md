# Wallpaper Changer (Native Windows Edition)

**Version 3.0**

A lightweight, native Windows application that automatically manages and changes wallpapers across multiple monitors. Built with Python, it leverages the Windows COM API (`IDesktopWallpaper`) to assign images individually based on monitor orientation, running silently in the background via the system tray.

## What's new in 3.0

* New modern interface (CustomTkinter) with tabs: **General**, **Día y noche** and **Atajos**, light/dark theme that follows Windows.
* Monitor name and resolution under each preview, plus a countdown to the next change.
* Different wallpaper folders for day and night.
* Favorites (shown twice per round) and excluded wallpapers, from the tray or the settings window.
* Global hotkeys for **Siguiente** and **Negro**.

## Features

* **Multi-Monitor & Orientation Support:** Automatically detects if a monitor is in portrait or landscape mode and pulls images from the corresponding folders, with a different image on each monitor.
* **No Repeats:** Each folder is shuffled and every wallpaper is shown once before any of them repeats.
* **Configurable Interval:** Change every 1, 5, 10 or 30 minutes, or every hour.
* **System Tray Integration:** Runs silently in the background with a minimal footprint. From the tray icon you can skip to the next wallpaper, mark the current one, set a black background, open the settings or exit.
* **Black Background (Negro):** One click (tray, settings window or hotkey) sets a plain black background on every monitor.
* **Modern Configuration UI:** Built with [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter): rounded controls, tabs (**General**, **Día y noche**, **Atajos**) and a light/dark theme that follows the Windows setting.
* **Live Previews:** The settings window shows a thumbnail of the wallpaper on each monitor, with the monitor's name and resolution. With many monitors the preview area gets a scrollbar.
* **Countdown:** The settings window shows how long until the next automatic change.
* **Day & Night Folders:** Optionally use different portrait/landscape folders at night, with configurable start times for day and night. The wallpaper switches right at the boundary.
* **Favorites & Excluded:** From the tray (**Wallpaper actual**) or under each preview in the settings window, mark the current wallpaper of any monitor as a favorite (shown twice per shuffle round) or exclude it (never shown again). Review and undo both lists with **Favoritos y excluidos**. Stored in `%APPDATA%\WallpaperChanger\wallpaper_marcas.json`.
* **Global Hotkeys:** Change to the next wallpaper (`Ctrl+Alt+Shift+N`) or set a black background (`Ctrl+Alt+Shift+B`) from anywhere, even with the window hidden. Both are configurable in the **Atajos** tab of the settings window (no admin rights needed).
* **Start with Windows:** Optional switch in the settings window to launch the app automatically when you sign in.
* **Per-User Settings:** Configuration is saved in `%APPDATA%\WallpaperChanger`, so it survives moving or updating the app.
* **Own Icon:** Custom icon for the tray, the window and the `.exe`.
* **Stable in the Background:** Errors while changing wallpapers are logged to `%LOCALAPPDATA%\WallpaperChanger\wallpaperchanger.log` instead of stopping the app.
* **About Window:** **Acerca de** button in the settings window (also in the tray menu) with the author, links and logo.
* **Single Instance:** Launching the app a second time shows a notice instead of starting a duplicate tray icon.
* **Zero Web Server Overhead:** Fully native application execution without the need for local web servers like Flask.

## Prerequisites

To run or build this project from source, you will need **Python 3** (tested on 3.14) and the following dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Settings are stored per user in `%APPDATA%\WallpaperChanger\wallpaper_config.json`. If an older `wallpaper_config.json` is found in the working directory and no file exists in `%APPDATA%` yet, it is copied there automatically on first run.

## Day and night wallpapers

In **Configuración**, open the **Día y noche** tab, tick **Usar carpetas distintas de noche**, pick the times (**Día desde** / **Noche desde**, `HH:MM`) and the night folders, then click **Guardar Configuración**. Between the night time and the day time the app uses the night folders (the range can cross midnight); the rest of the day it uses the normal folders. If a night folder is left empty, the day folder for that orientation is used; if both night folders have no images, it falls back to the day folders. Each folder keeps its own no-repeat shuffle. Unticked, the app behaves exactly as before.

## Running from source

```bash
git clone https://github.com/daneduardo/wallpaperChangerWin.git
cd wallpaperChangerWin
pip install -r requirements.txt
pythonw app.py
```

Use `pythonw` (instead of `python`) to run without a console window. The app starts minimized to the system tray; right-click the tray icon and choose **Configuración** to set the interval and the portrait/landscape folders.

## Hotkeys

| Action | Default |
|---|---|
| Next wallpaper | `Ctrl+Alt+Shift+N` |
| Black background | `Ctrl+Alt+Shift+B` |

To change them, open the **Atajos** tab, click a field and press the new combination (Ctrl, Alt, Shift or Win plus a key), then click **Guardar Configuración**. If another program already uses a combination, the app tells you and keeps working without it.

## Building the .exe

```bash
pip install cx_Freeze
python setup.py build
```

The executable is created in `build\exe.win-amd64-3.X\app.exe` (the folder name depends on your Python version). Copy the whole `exe.win-...` folder wherever you want to keep the app: `app.exe` needs the files next to it.

Alternatively, `python setup.py bdist_msi` builds an `.msi` installer in `dist\`.

## Start with Windows

Open **Configuración** from the tray icon, turn on **Iniciar con Windows** (in the **General** tab) and click **Guardar Configuración**. This adds a `WallpaperChanger` entry under `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` (no admin rights needed). Untick it and save to remove the entry. You can also check it in Task Manager > Startup apps.

Enable it from the build you'll actually use: if you enable it while running from source, it registers `pythonw.exe app.py`; if you enable it from the `.exe`, it registers the `.exe`. If you move the app folder, just open the app once from the new location and the startup entry is updated automatically.
