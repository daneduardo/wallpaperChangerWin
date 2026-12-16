import os
import sys
import time
import random
import threading
import ctypes
import ctypes.wintypes
import json
import logging
import comtypes
import comtypes.client
from comtypes import GUID, IUnknown, COMMETHOD, HRESULT
from ctypes import POINTER, c_wchar_p

# ─── Logging ──────────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)

LOG_FORMAT = "%(asctime)s [%(levelname)s] %(threadName)s %(name)s: %(message)s"


def obtener_carpeta_logs() -> str:
    """
    Carpeta estable para el log, independiente del directorio de trabajo:
    %LOCALAPPDATA%\\WallpaperChanger en Windows, ~/.wallpaperchanger en otros.
    """
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return os.path.join(base, "WallpaperChanger")
    return os.path.join(os.path.expanduser("~"), ".wallpaperchanger")


def configurar_logging(nivel: int = logging.INFO) -> str:
    """
    Configura logging a archivo rotativo (y a consola si existe).
    Registra también excepciones no capturadas del hilo principal y de
    cualquier otro hilo. Devuelve la ruta del archivo de log.
    """
    from logging.handlers import RotatingFileHandler

    carpeta = obtener_carpeta_logs()
    os.makedirs(carpeta, exist_ok=True)
    ruta_log = os.path.join(carpeta, "wallpaperchanger.log")

    raiz = logging.getLogger()
    raiz.setLevel(nivel)
    formato = logging.Formatter(LOG_FORMAT)

    if not any(isinstance(h, RotatingFileHandler) for h in raiz.handlers):
        archivo = RotatingFileHandler(
            ruta_log, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
        )
        archivo.setFormatter(formato)
        raiz.addHandler(archivo)

        # Con base="gui" (cx_Freeze) no hay consola y sys.stderr es None.
        if sys.stderr is not None:
            consola = logging.StreamHandler()
            consola.setFormatter(formato)
            raiz.addHandler(consola)

    def _log_excepcion(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Excepción no capturada", exc_info=(exc_type, exc_value, exc_tb))

    def _log_excepcion_hilo(args):
        if args.exc_type is SystemExit:
            return
        logger.critical(
            f"Excepción no capturada en el hilo {args.thread.name if args.thread else '?'}",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = _log_excepcion
    threading.excepthook = _log_excepcion_hilo

    logger.info(f"Logging iniciado en {ruta_log}")
    return ruta_log

# ─── Constantes de configuración ─────────────────────────────────────────────

# Carpetas por defecto con ruta absoluta (al iniciar con Windows el CWD es System32).
_CARPETA_BASE = os.path.join(os.path.expanduser("~"), "Pictures", "Wallpapers")
CARPETA_IMAGENES_PORTRAIT = os.path.join(_CARPETA_BASE, "portrait")
CARPETA_IMAGENES_NORMALES = os.path.join(_CARPETA_BASE, "landscape")

# La configuración se guarda por usuario en %APPDATA%\WallpaperChanger,
# así no depende del directorio de trabajo ni del lugar de instalación.
CONFIG_DIR = os.path.join(
    os.environ.get("APPDATA") or os.path.expanduser("~"),
    "WallpaperChanger",
)
CONFIG_FILE = os.path.join(CONFIG_DIR, "wallpaper_config.json")
LEGACY_CONFIG_FILE = "wallpaper_config.json"  # ubicación antigua (relativa al CWD)

OPCIONES_TIEMPO = [
    {"label": "1 minuto",   "value": 60},
    {"label": "5 minutos",  "value": 300},
    {"label": "10 minutos", "value": 600},
    {"label": "30 minutos", "value": 1800},
    {"label": "1 hora",     "value": 3600},
]

# Modos de ajuste de wallpaper
DWPOS_CENTER  = 0
DWPOS_TILE    = 1
DWPOS_STRETCH = 2
DWPOS_FIT     = 3
DWPOS_FILL    = 4
DWPOS_SPAN    = 5

# ─── Interfaz COM IDesktopWallpaper ───────────────────────────────────────────

CLSID_DesktopWallpaper = GUID("{C2CF3110-460E-4fc1-B9D0-8A1C0C9CC4BD}")
IID_IDesktopWallpaper  = GUID("{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}")

class IDesktopWallpaper(IUnknown):
    _case_insensitive_ = True
    _iid_ = IID_IDesktopWallpaper
    _methods_ = [
        COMMETHOD([], HRESULT, "SetWallpaper",
            (["in"], c_wchar_p,        "monitorID"),
            (["in"], c_wchar_p,        "wallpaper")),
        COMMETHOD([], HRESULT, "GetWallpaper",
            (["in"],  c_wchar_p,           "monitorID"),
            (["out"], POINTER(c_wchar_p),  "wallpaper")),
        COMMETHOD([], HRESULT, "GetMonitorDevicePathAt",
            (["in"],  ctypes.c_uint,      "monitorIndex"),
            (["out"], POINTER(c_wchar_p), "monitorID")),
        COMMETHOD([], HRESULT, "GetMonitorDevicePathCount",
            (["out"], POINTER(ctypes.c_uint), "count")),
        COMMETHOD([], HRESULT, "GetMonitorRECT",
            (["in"],  c_wchar_p,                     "monitorID"),
            (["out"], POINTER(ctypes.wintypes.RECT),  "rect")),
        COMMETHOD([], HRESULT, "SetBackgroundColor",
            (["in"], ctypes.wintypes.COLORREF, "color")),
        COMMETHOD([], HRESULT, "GetBackgroundColor",
            (["out"], POINTER(ctypes.wintypes.COLORREF), "color")),
        COMMETHOD([], HRESULT, "SetPosition",
            (["in"], ctypes.c_int, "position")),
        COMMETHOD([], HRESULT, "GetPosition",
            (["out"], POINTER(ctypes.c_int), "position")),
        COMMETHOD([], HRESULT, "SetSlideshow",
            (["in"], POINTER(IUnknown), "items")),
        COMMETHOD([], HRESULT, "GetSlideshow",
            (["out"], POINTER(POINTER(IUnknown)), "items")),
        COMMETHOD([], HRESULT, "SetSlideshowOptions",
            (["in"], ctypes.c_int,  "options"),
            (["in"], ctypes.c_uint, "slideshowTick")),
        COMMETHOD([], HRESULT, "GetSlideshowOptions",
            (["out"], POINTER(ctypes.c_int),  "options"),
            (["out"], POINTER(ctypes.c_uint), "slideshowTick")),
        COMMETHOD([], HRESULT, "AdvanceSlideshow",
            (["in"], c_wchar_p,    "monitorID"),
            (["in"], ctypes.c_int, "direction")),
        COMMETHOD([], HRESULT, "GetStatus",
            (["out"], POINTER(ctypes.c_int), "state")),
        COMMETHOD([], HRESULT, "Enable",
            (["in"], ctypes.wintypes.BOOL, "enable")),
    ]

# ─── Estado global ────────────────────────────────────────────────────────────

intervalo_actual  = 300
trigger_event     = threading.Event()
current_wallpapers: dict[str, str] = {}

_wallpaper_lock   = threading.Lock()
_last_change_time = 0.0
DEBOUNCE_SECONDS  = 1.0

# ─── COM helpers ─────────────────────────────────────────────────────────────

def _crear_interfaz() -> IDesktopWallpaper:
    """
    Crea una instancia COM de IDesktopWallpaper.
    Debe llamarse desde el mismo hilo que llama a CoInitialize.
    """
    comtypes.CoInitialize()
    return comtypes.client.CreateObject(
        CLSID_DesktopWallpaper,
        interface=IDesktopWallpaper
    )

# ─── Configuración ────────────────────────────────────────────────────────────

def migrar_configuracion_antigua():
    """Copia la configuración de la ubicación antigua (CWD) a %APPDATA% una sola vez."""
    if os.path.exists(CONFIG_FILE) or not os.path.isfile(LEGACY_CONFIG_FILE):
        return
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(LEGACY_CONFIG_FILE, 'rb') as src:
            crudo = src.read()
        # Las versiones anteriores escribían con la codificación por defecto de Windows.
        try:
            contenido = crudo.decode('utf-8')
        except UnicodeDecodeError:
            contenido = crudo.decode('cp1252', errors='replace')
        with open(CONFIG_FILE, 'w', encoding='utf-8') as dst:
            dst.write(contenido)
        logger.info(f"Configuración migrada a {CONFIG_FILE}")
    except Exception as e:
        logger.error(f"Error migrando configuración antigua: {e}")

def guardar_configuracion(data: dict):
    """Guarda la configuración en %APPDATA%\\WallpaperChanger, creando la carpeta si hace falta."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def cargar_configuracion():
    global intervalo_actual, CARPETA_IMAGENES_PORTRAIT, CARPETA_IMAGENES_NORMALES
    migrar_configuracion_antigua()
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                config = json.load(f)
                intervalo_actual           = config.get('intervalo', 300)
                CARPETA_IMAGENES_PORTRAIT  = config.get('carpeta_portrait', CARPETA_IMAGENES_PORTRAIT)
                CARPETA_IMAGENES_NORMALES  = config.get('carpeta_normales', CARPETA_IMAGENES_NORMALES)
        except Exception as e:
            logger.error(f"Error cargando configuración: {e}")

# ─── Utilidades de imágenes y monitores ──────────────────────────────────────

def obtener_imagenes(carpeta: str) -> list[str]:
    extensiones = ('.jpg', '.jpeg', '.png', '.bmp')
    if not os.path.exists(carpeta):
        os.makedirs(carpeta, exist_ok=True)
        return []
    return [
        os.path.abspath(os.path.join(carpeta, f))
        for f in os.listdir(carpeta)
        if f.lower().endswith(extensiones)
    ]

def obtener_monitores() -> list[str]:
    """
    Retorna los device paths de cada monitor via COM.
    Reemplaza a obtener_cantidad_monitores() — ahora devuelve IDs reales,
    no solo un conteo.
    """
    try:
        dw = _crear_interfaz()
        count: int = dw.GetMonitorDevicePathCount()
        logger.debug(f"Monitores reportados por COM: {count}")
        monitores = []
        for i in range(count):
            monitor_id = None
            try:
                monitor_id = dw.GetMonitorDevicePathAt(i)
                # Un monitor desconectado/inactivo falla aquí; se descarta.
                dw.GetMonitorRECT(monitor_id)
                monitores.append(monitor_id)
            except Exception as e:
                logger.warning(f"No se pudo usar el monitor {i} ({monitor_id}): {e}")
        return monitores
    except Exception:
        logger.exception("Error obteniendo monitores")
        return []

def obtener_orientacion_monitor(monitor_id: str) -> str:
    """
    Determina si un monitor está en orientación portrait o landscape
    comparando el ancho y alto de su RECT.
    """
    try:
        dw    = _crear_interfaz()
        rect = dw.GetMonitorRECT(monitor_id)
        ancho = rect.right  - rect.left
        alto  = rect.bottom - rect.top
        return "portrait" if alto > ancho else "landscape"
    except Exception as e:
        logger.warning(f"No se pudo obtener orientación de …{monitor_id[-20:]}: {e}")
        return "landscape"  # fallback seguro

# ─── Cambio de wallpaper ──────────────────────────────────────────────────────

def cambiar_wallpaper(posicion: int = DWPOS_FILL) -> None:
    """
    Asigna un wallpaper aleatorio distinto a cada monitor via COM.
    Elige automáticamente portrait o landscape según la orientación del monitor.
    Incluye debounce y lock para evitar race conditions.
    """
    global current_wallpapers, _last_change_time

    # Debounce
    now = time.monotonic()
    if now - _last_change_time < DEBOUNCE_SECONDS:
        logger.debug("Cambio ignorado: demasiado rápido (debounce)")
        return

    # Lock no bloqueante
    if not _wallpaper_lock.acquire(blocking=False):
        logger.debug("Cambio ignorado: operación ya en progreso")
        return

    try:
        _last_change_time = time.monotonic()

        monitores = obtener_monitores()
        if not monitores:
            logger.warning("No se detectaron monitores")
            return

        imagenes_landscape = obtener_imagenes(CARPETA_IMAGENES_NORMALES)
        imagenes_portrait  = obtener_imagenes(CARPETA_IMAGENES_PORTRAIT)

        if not imagenes_landscape and not imagenes_portrait:
            logger.warning("No se encontraron imágenes en ninguna carpeta")
            return

        dw = _crear_interfaz()
        dw.SetPosition(posicion)

        # Rastrear imágenes ya usadas para evitar repetir entre monitores
        usadas_landscape: set[str] = set()
        usadas_portrait:  set[str] = set()

        for monitor_id in monitores:
            orientacion = obtener_orientacion_monitor(monitor_id)

            if orientacion == "portrait" and imagenes_portrait:
                pool   = imagenes_portrait
                usadas = usadas_portrait
            else:
                # Fallback a landscape si no hay portrait disponible
                pool   = imagenes_landscape if imagenes_landscape else imagenes_portrait
                usadas = usadas_landscape

            # Elegir imagen no repetida; si se agotaron, resetear el pool
            disponibles = [img for img in pool if img not in usadas]
            if not disponibles:
                usadas.clear()
                disponibles = pool

            img = random.choice(disponibles)
            usadas.add(img)

            # Un fallo en un monitor no debe impedir cambiar los demás.
            try:
                dw.SetWallpaper(monitor_id, img)
            except Exception:
                logger.exception(f"No se pudo asignar {img} al monitor …{monitor_id[-30:]}")
                continue
            current_wallpapers[monitor_id] = img
            logger.info(f"Monitor [{monitor_id[-30:]}] ({orientacion}) → {os.path.basename(img)}")

    except comtypes.COMError as e:
        logger.error(f"Error COM al cambiar wallpaper: {e}")
    except Exception:
        logger.exception("Error inesperado al cambiar wallpaper")
    finally:
        _wallpaper_lock.release()

# ─── Bucle principal ──────────────────────────────────────────────────────────

def bucle_wallpaper() -> None:
    """
    Hilo principal que cambia wallpapers en intervalos o ante trigger manual.
    COM se inicializa en este hilo via _crear_interfaz().
    Ninguna excepción debe terminar este hilo: se registra y se sigue.
    """
    logger.info("Hilo de cambio de wallpaper iniciado")
    while True:
        try:
            cambiar_wallpaper()
        except Exception:
            logger.exception("Error en el bucle de wallpaper; se reintentará en el próximo ciclo")
        try:
            wait_result = trigger_event.wait(timeout=intervalo_actual)
            if wait_result:
                trigger_event.clear()
                logger.info("Cambio de wallpaper disparado manualmente")
        except Exception:
            # p.ej. intervalo_actual inválido en el JSON; evitar un bucle caliente.
            logger.exception("Error esperando el próximo cambio; usando 300 s")
            if trigger_event.wait(timeout=300):
                trigger_event.clear()
