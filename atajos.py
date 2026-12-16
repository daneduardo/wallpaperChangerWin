"""
Atajos de teclado globales (funcionan aunque la ventana esté oculta).

Usa RegisterHotKey de user32 vía ctypes: no requiere permisos de
administrador ni dependencias extra, y funciona igual empaquetado con cx_Freeze.

Los atajos se guardan como texto, p. ej. "Ctrl+Alt+Shift+N".
RegisterHotKey asocia el atajo al hilo que lo registra, así que el registro,
el bucle de mensajes y la baja ocurren todos en un hilo propio.
"""
import sys
import ctypes
import logging
import threading

logger = logging.getLogger(__name__)

# ─── Modificadores y teclas ──────────────────────────────────────────────────

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000  # no repetir mientras se mantiene presionado

# Orden en que se muestran los modificadores
MODIFICADORES = [
    ("Ctrl", MOD_CONTROL),
    ("Alt", MOD_ALT),
    ("Shift", MOD_SHIFT),
    ("Win", MOD_WIN),
]
_ALIAS_MODIFICADORES = {
    "ctrl": MOD_CONTROL, "control": MOD_CONTROL,
    "alt": MOD_ALT,
    "shift": MOD_SHIFT, "mayus": MOD_SHIFT, "mayús": MOD_SHIFT,
    "win": MOD_WIN, "windows": MOD_WIN,
}

# Teclas especiales: nombre mostrado → virtual-key code
TECLAS_ESPECIALES = {
    "Space": 0x20,
    "PageUp": 0x21,
    "PageDown": 0x22,
    "End": 0x23,
    "Home": 0x24,
    "Left": 0x25,
    "Up": 0x26,
    "Right": 0x27,
    "Down": 0x28,
    "Insert": 0x2D,
    "Delete": 0x2E,
    "Pause": 0x13,
}
for _n in range(1, 25):
    TECLAS_ESPECIALES[f"F{_n}"] = 0x70 + _n - 1

# Nombre de tecla de Tkinter (event.keysym) → nombre usado aquí
_KEYSYM_TK = {
    "space": "Space",
    "Prior": "PageUp",
    "Next": "PageDown",
    "End": "End",
    "Home": "Home",
    "Left": "Left",
    "Up": "Up",
    "Right": "Right",
    "Down": "Down",
    "Insert": "Insert",
    "Delete": "Delete",
    "Pause": "Pause",
}

# Atajos por defecto: Ctrl+Alt+Shift casi nunca choca con Windows ni con otras apps.
POR_DEFECTO = {
    "siguiente": "Ctrl+Alt+Shift+N",
    "negro": "Ctrl+Alt+Shift+B",
}


def _vk_de_tecla(nombre: str):
    """Virtual-key code de una tecla ('N', '5', 'F7', 'Right'...) o None."""
    if len(nombre) == 1 and nombre.isascii() and nombre.isalnum():
        return ord(nombre.upper())
    for clave, vk in TECLAS_ESPECIALES.items():
        if clave.lower() == nombre.lower():
            return vk
    return None


def _nombre_tecla(nombre: str) -> str:
    """Normaliza el nombre de una tecla para mostrarlo."""
    if len(nombre) == 1:
        return nombre.upper()
    for clave in TECLAS_ESPECIALES:
        if clave.lower() == nombre.lower():
            return clave
    return nombre


def parsear(texto: str):
    """
    Convierte "Ctrl+Alt+Shift+N" en (modificadores, vk).
    Devuelve None si el texto está vacío o no es un atajo válido.
    Se exige al menos un modificador para no secuestrar teclas sueltas.
    """
    if not texto or not texto.strip():
        return None
    partes = [p.strip() for p in texto.split("+") if p.strip()]
    if len(partes) < 2:
        return None
    mods = 0
    for parte in partes[:-1]:
        mod = _ALIAS_MODIFICADORES.get(parte.lower())
        if mod is None:
            return None
        mods |= mod
    vk = _vk_de_tecla(partes[-1])
    if vk is None or mods == 0:
        return None
    return mods, vk


def formatear(mods: int, tecla: str) -> str:
    """Texto canónico de un atajo: modificadores en orden fijo + tecla."""
    nombres = [nombre for nombre, bit in MODIFICADORES if mods & bit]
    return "+".join(nombres + [_nombre_tecla(tecla)])


def normalizar(texto: str) -> str:
    """Devuelve el atajo en forma canónica, o "" si no es válido."""
    resultado = parsear(texto)
    if resultado is None:
        return ""
    mods, _vk = resultado
    tecla = texto.split("+")[-1].strip()
    return formatear(mods, tecla)


# ─── Captura desde Tkinter ───────────────────────────────────────────────────

def modificadores_presionados(estado_tk: int = 0) -> int:
    """
    Modificadores presionados ahora mismo. En Windows se consulta el teclado
    directamente (Tk no informa la tecla Win); en otros sistemas se usa el
    estado del evento de Tk.
    """
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        user32.GetAsyncKeyState.restype = ctypes.c_short
        presionada = lambda vk: bool(user32.GetAsyncKeyState(vk) & 0x8000)
        mods = 0
        if presionada(0x11):  # VK_CONTROL
            mods |= MOD_CONTROL
        if presionada(0x12):  # VK_MENU (Alt)
            mods |= MOD_ALT
        if presionada(0x10):  # VK_SHIFT
            mods |= MOD_SHIFT
        if presionada(0x5B) or presionada(0x5C):  # VK_LWIN / VK_RWIN
            mods |= MOD_WIN
        return mods
    mods = 0
    if estado_tk & 0x0004:
        mods |= MOD_CONTROL
    if estado_tk & 0x0001:
        mods |= MOD_SHIFT
    if estado_tk & 0x0008:
        mods |= MOD_ALT
    return mods


def tecla_desde_evento(keysym: str, keycode: int = 0):
    """
    Nombre de tecla a partir de un evento de Tk, o None si no sirve.
    En Windows event.keycode es el virtual-key code, que no depende de
    Shift ni de la distribución del teclado (Shift+1 sigue siendo "1").
    """
    if sys.platform == "win32" and keycode:
        if 0x30 <= keycode <= 0x39 or 0x41 <= keycode <= 0x5A:
            return chr(keycode)
        for nombre, vk in TECLAS_ESPECIALES.items():
            if vk == keycode:
                return nombre
        return None
    return tecla_desde_keysym(keysym)


def tecla_desde_keysym(keysym: str):
    """Nombre de tecla a partir de event.keysym de Tk, o None si no sirve."""
    if len(keysym) == 1 and keysym.isascii() and keysym.isalnum():
        return keysym.upper()
    if keysym in _KEYSYM_TK:
        return _KEYSYM_TK[keysym]
    if keysym.startswith("F") and keysym[1:].isdigit() and 1 <= int(keysym[1:]) <= 24:
        return keysym
    return None


# ─── Registro global (Windows) ───────────────────────────────────────────────

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
PM_NOREMOVE = 0x0000


class GestorAtajos:
    """
    Registra atajos globales en un hilo con su propio bucle de mensajes.
    Llamar a aplicar() de nuevo reemplaza todos los atajos anteriores.
    """

    def __init__(self):
        self._hilo = None
        self._thread_id = None
        self._lock = threading.Lock()

    def aplicar(self, atajos: dict) -> dict:
        """
        atajos: {nombre: (texto_atajo, callback)}. Los que tengan texto vacío
        se ignoran. Devuelve {nombre: mensaje_de_error} para los que no se
        pudieron registrar (p. ej. porque otra aplicación ya los usa).
        """
        with self._lock:
            self._detener()
            if sys.platform != "win32":
                return {}

            validos = {}
            errores = {}
            usados = {}
            for nombre, (texto, callback) in atajos.items():
                if not texto:
                    continue
                combinacion = parsear(texto)
                if combinacion is None:
                    errores[nombre] = f"'{texto}' no es un atajo válido"
                    continue
                if combinacion in usados:
                    errores[nombre] = f"{texto} ya está asignado a otra acción"
                    continue
                usados[combinacion] = nombre
                validos[nombre] = (texto, combinacion, callback)

            if not validos:
                return errores

            listo = threading.Event()
            resultado = {}
            self._hilo = threading.Thread(
                target=self._bucle, args=(validos, resultado, listo),
                daemon=True, name="AtajosTeclado",
            )
            self._hilo.start()
            listo.wait(timeout=5)
            errores.update(resultado)
            return errores

    def detener(self):
        with self._lock:
            self._detener()

    def _detener(self):
        if self._hilo is None:
            return
        if self._thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._hilo.join(timeout=2)
        self._hilo = None
        self._thread_id = None

    def _bucle(self, validos, errores, listo):
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32")
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.UnregisterHotKey.restype = wintypes.BOOL
        user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        user32.GetMessageW.restype = wintypes.BOOL
        user32.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
        user32.PeekMessageW.restype = wintypes.BOOL

        msg = wintypes.MSG()
        callbacks = {}
        try:
            # Fuerza la creación de la cola de mensajes del hilo antes de
            # publicar su id, para que PostThreadMessageW(WM_QUIT) no se pierda.
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
            self._thread_id = kernel32.GetCurrentThreadId()

            for i, (nombre, (texto, (mods, vk), callback)) in enumerate(validos.items(), start=1):
                if user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, vk):
                    callbacks[i] = (nombre, callback)
                    logger.info(f"Atajo registrado: {texto} → {nombre}")
                else:
                    err = ctypes.get_last_error()
                    if err == 1409:  # ERROR_HOTKEY_ALREADY_REGISTERED
                        errores[nombre] = f"{texto} ya lo usa otra aplicación o Windows"
                    else:
                        errores[nombre] = f"No se pudo registrar {texto} (error {err})"
                    logger.warning(f"Atajo {texto} ({nombre}): {errores[nombre]}")
        except Exception:
            logger.exception("Error registrando atajos de teclado")
        finally:
            listo.set()

        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam in callbacks:
                    nombre, callback = callbacks[msg.wParam]
                    logger.info(f"Atajo presionado: {nombre}")
                    try:
                        callback()
                    except Exception:
                        logger.exception(f"Error ejecutando el atajo {nombre}")
        finally:
            for i in callbacks:
                user32.UnregisterHotKey(None, i)
            logger.info("Atajos de teclado dados de baja")
