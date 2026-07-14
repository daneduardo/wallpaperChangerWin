import sys
from cx_Freeze import setup, Executable

build_exe_options = {
    "packages": [
        "os", "time", "random", "threading", "ctypes", 
        "pystray", "PIL", "json", "logging", "tkinter"
    ],
    "includes": ["ctypes.wintypes"],
    "excludes": ["flask", "jinja2", "werkzeug"],  # Explicitly exclude web dependencies
    "include_files": []
}

base = None
if sys.platform == "win32":
    base = "gui"  # Restored to "gui" for modern cx_Freeze versions

setup(
    name="WallpaperChanger",
    version="2.0",
    description="Automatic Wallpaper Changer with System Tray",
    options={"build_exe": build_exe_options},
    executables=[Executable("app.py", base=base, icon=None)]
)