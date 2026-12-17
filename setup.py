import sys
from cx_Freeze import setup, Executable

build_exe_options = {
    "packages": [
        "os", "time", "random", "threading", "ctypes", 
        "pystray", "PIL", "json", "logging", "tkinter",
        "comtypes", "winreg",
        # Interfaz moderna: customtkinter trae temas (.json) y fuentes que
        # deben copiarse completos; darkdetect detecta el modo de Windows.
        "customtkinter", "darkdetect",
    ],
    "includes": ["ctypes.wintypes", "comtypes.client", "sistema", "mywallpaperchanger", "monitores_info", "marcas", "marcas_ui", "atajos", "acerca_de"],
    "excludes": ["flask", "jinja2", "werkzeug"],  # Explicitly exclude web dependencies
    # wallpaper_config.json no se incluye: la app lo crea junto al .exe
    # la primera vez que se guarda la configuración.
    # Iconos junto al .exe para la bandeja (png) y la ventana (ico)
    "include_files": [
        ("assets/icon.png", "assets/icon.png"),
        ("assets/icon.ico", "assets/icon.ico"),
        ("assets/logo.png", "assets/logo.png"),
    ]
}

base = None
if sys.platform == "win32":
    base = "gui"  # Restored to "gui" for modern cx_Freeze versions

setup(
    name="WallpaperChanger",
    version="3.0",
    description="Automatic Wallpaper Changer with System Tray",
    options={"build_exe": build_exe_options},
    executables=[Executable("app.py", base=base, icon="assets/icon.ico")]
)