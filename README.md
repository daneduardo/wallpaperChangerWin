# Wallpaper Changer (Native Windows Edition)

A lightweight, native Windows application that automatically manages and changes wallpapers across multiple monitors. Built with Python, it leverages the Windows COM API (`IDesktopWallpaper`) to assign images individually based on monitor orientation, running silently in the background via the system tray.

## Features

* **Multi-Monitor & Orientation Support:** Automatically detects if a monitor is in portrait or landscape mode and pulls images from the corresponding folders.
* **System Tray Integration:** Runs silently in the background with a minimal footprint. Access the menu via the taskbar icon to skip wallpapers or open settings.
* **Modern Configuration UI:** Built with [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter): rounded controls and a light/dark theme that follows the Windows setting.
* **Live Previews:** The settings window shows a thumbnail of the wallpaper on each monitor, with the monitor's name and resolution.
* **Countdown:** The settings window shows how long until the next automatic change.
* **Day & Night Folders:** Optionally use different portrait/landscape folders at night, with configurable start times for day and night. The wallpaper switches right at the boundary.
* **Favorites & Excluded:** From the tray (**Wallpaper actual**) or under each preview in the settings window, mark the current wallpaper of any monitor as a favorite (shown twice per shuffle round) or exclude it (never shown again). Review and undo both lists with **Favoritos y excluidos**. Stored in `%APPDATA%\WallpaperChanger\wallpaper_marcas.json`.
* **Global Hotkeys:** Change to the next wallpaper (`Ctrl+Alt+Shift+N`) or set a black background (`Ctrl+Alt+Shift+B`) from anywhere, even with the window hidden. Both are configurable in the **Atajos** tab of the settings window (no admin rights needed).
* **Start with Windows:** Optional checkbox in the settings window to launch the app automatically when you sign in.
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

In **Configuración**, tick **Usar carpetas distintas de noche**, pick the times (**Día desde** / **Noche desde**, `HH:MM`) and the night folders, then click **Guardar Configuración**. Between the night time and the day time the app uses the night folders (the range can cross midnight); the rest of the day it uses the normal folders. If a night folder is left empty, the day folder for that orientation is used; if both night folders have no images, it falls back to the day folders. Each folder keeps its own no-repeat shuffle. Unticked, the app behaves exactly as before.

## Running from source

```bash
git clone https://github.com/daneduardo/wallpaperChangerWin.git
cd wallpaperChangerWin
pip install -r requirements.txt
pythonw app.py
```

Use `pythonw` (instead of `python`) to run without a console window. The app starts minimized to the system tray; right-click the tray icon and choose **Configuración** to set the interval and the portrait/landscape folders.

## Building the .exe

```bash
pip install cx_Freeze
python setup.py build
```

The executable is created in `build\exe.win-amd64-3.X\app.exe` (the folder name depends on your Python version). Copy the whole `exe.win-...` folder wherever you want to keep the app: `app.exe` needs the files next to it.

Alternatively, `python setup.py bdist_msi` builds an `.msi` installer in `dist\`.

## Start with Windows

Open **Configuración** from the tray icon, tick **Iniciar con Windows** and click **Guardar Configuración**. This adds a `WallpaperChanger` entry under `HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run` (no admin rights needed). Untick it and save to remove the entry. You can also check it in Task Manager > Startup apps.

Enable it from the build you'll actually use: if you enable it while running from source, it registers `pythonw.exe app.py`; if you enable it from the `.exe`, it registers the `.exe`. If you move the app folder, just open the app once from the new location and the startup entry is updated automatically.
