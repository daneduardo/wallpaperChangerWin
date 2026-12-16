# Wallpaper Changer (Native Windows Edition)

A lightweight, native Windows application that automatically manages and changes wallpapers across multiple monitors. Built with Python, it leverages the Windows COM API (`IDesktopWallpaper`) to assign images individually based on monitor orientation, running silently in the background via the system tray.

## Features

* **Multi-Monitor & Orientation Support:** Automatically detects if a monitor is in portrait or landscape mode and pulls images from the corresponding folders.
* **System Tray Integration:** Runs silently in the background with a minimal footprint. Access the menu via the taskbar icon to skip wallpapers or open settings.
* **Native Configuration UI:** A modern, dark-mode GUI built with Tkinter for easy configuration of intervals and directories.
* **Live Previews:** The settings window dynamically generates thumbnails of the wallpapers currently active on each monitor.
* **Zero Web Server Overhead:** Fully native application execution without the need for local web servers like Flask.

## Prerequisites

To run or build this project from source, you will need **Python 3** (tested on 3.14) and the following dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Settings are stored per user in `%APPDATA%\WallpaperChanger\wallpaper_config.json`. If an older `wallpaper_config.json` is found in the working directory and no file exists in `%APPDATA%` yet, it is copied there automatically on first run.
