"""
Utilidades de integración con Windows:
  - Ruta base de la aplicación (independiente del directorio de trabajo).
  - Inicio automático con Windows (clave Run de HKCU en el registro).
  - Guardia de instancia única (mutex con nombre).
"""
import os
import sys
import ctypes

APP_NOMBRE = "WallpaperChanger"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_MUTEX_NOMBRE = "Local\\WallpaperChangerWin_InstanciaUnica"
_ERROR_ALREADY_EXISTS = 183

# Referencia global al handle del mutex: debe vivir mientras viva el proceso.
_mutex_handle = None


# ─── Rutas ────────────────────────────────────────────────────────────────────

def es_ejecutable() -> bool:
    """True si corre como .exe empaquetado (cx_Freeze / PyInstaller)."""
    return getattr(sys, "frozen", False)


def directorio_app() -> str:
    """
    Carpeta donde vive la app (el .exe o app.py).
    Al iniciar con Windows el directorio de trabajo es System32, así que
    las rutas relativas no sirven: todo se resuelve contra esta carpeta.
    """
    if es_ejecutable():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def ruta_app(nombre: str) -> str:
    return os.path.join(directorio_app(), nombre)


# ─── Inicio con Windows ──────────────────────────────────────────────────────

def _comando_inicio() -> str:
    """Comando que Windows ejecutará al iniciar sesión."""
    if es_ejecutable():
        return f'"{os.path.abspath(sys.executable)}"'
    # Desde código fuente: usar pythonw.exe para no abrir consola.
    interprete = os.path.abspath(sys.executable)
    pythonw = os.path.join(os.path.dirname(interprete), "pythonw.exe")
    if os.path.exists(pythonw):
        interprete = pythonw
    return f'"{interprete}" "{ruta_app("app.py")}"'


def inicio_automatico_activo() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, APP_NOMBRE)
            return True
    except (ImportError, OSError):
        return False


def configurar_inicio_automatico(activar: bool) -> None:
    """Activa o desactiva el inicio con Windows. Lanza OSError si falla."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if activar:
            winreg.SetValueEx(key, APP_NOMBRE, 0, winreg.REG_SZ, _comando_inicio())
        else:
            try:
                winreg.DeleteValue(key, APP_NOMBRE)
            except FileNotFoundError:
                pass


def actualizar_ruta_inicio() -> None:
    """
    Si el inicio automático está activo pero apunta a otra ubicación
    (p. ej. se movió la carpeta del .exe), reescribe la ruta.
    """
    if not inicio_automatico_activo():
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            actual, _ = winreg.QueryValueEx(key, APP_NOMBRE)
        if actual != _comando_inicio():
            configurar_inicio_automatico(True)
    except OSError:
        pass


# ─── Instancia única ─────────────────────────────────────────────────────────

def adquirir_instancia_unica() -> bool:
    """
    Crea un mutex con nombre. Devuelve False si otra instancia ya lo tiene.
    En sistemas que no son Windows siempre devuelve True.
    """
    global _mutex_handle
    if sys.platform != "win32":
        return True
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    _mutex_handle = kernel32.CreateMutexW(None, False, _MUTEX_NOMBRE)
    return ctypes.get_last_error() != _ERROR_ALREADY_EXISTS
