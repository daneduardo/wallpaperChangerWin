import os
import sys
import time
import random
import threading
import ctypes
import ctypes.wintypes
import json
import logging
import tempfile
import comtypes
import comtypes.client
from comtypes import GUID, IUnknown, COMMETHOD, HRESULT
from ctypes import POINTER, c_wchar_p
from collections import Counter
from PIL import Image
import marcas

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

# Bolsas de imágenes pendientes por carpeta: cada imagen sale una sola vez
# en orden aleatorio; cuando se agotan todas, se vuelve a barajar.
_bolsas: dict[str, list[str]] = {}
_vistas: dict[str, list[str]] = {}
_ultima_mostrada: dict[str, str] = {}
HISTORIAL_FILE = "wallpaper_historial.json"

# Funciones a llamar (sin argumentos) cada vez que cambian los wallpapers;
# la bandeja la usa para refrescar su menú. Se llaman desde el hilo que cambió.
al_cambiar_wallpapers: list = []

def _notificar_cambio() -> None:
    for funcion in list(al_cambiar_wallpapers):
        try:
            funcion()
        except Exception:
            logger.exception("Error notificando cambio de wallpaper")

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
    marcas.cargar(CONFIG_DIR)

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

# ─── Orden aleatorio sin repetición ──────────────────────────────────────────

def _ruta_historial() -> str:
    """El historial se guarda junto al archivo de configuración."""
    return os.path.join(os.path.dirname(os.path.abspath(CONFIG_FILE)), HISTORIAL_FILE)

def _cargar_historial() -> None:
    global _bolsas, _vistas, _ultima_mostrada
    try:
        with open(_ruta_historial(), 'r', encoding='utf-8') as f:
            datos = json.load(f)
        _bolsas          = {k: list(v) for k, v in datos.get('bolsas', {}).items()}
        _vistas          = {k: list(v) for k, v in datos.get('vistas', {}).items()}
        _ultima_mostrada = dict(datos.get('ultima', {}))
    except FileNotFoundError:
        pass
    except Exception as e:
        logger.warning(f"No se pudo leer el historial de wallpapers: {e}")

def _guardar_historial() -> None:
    try:
        with open(_ruta_historial(), 'w', encoding='utf-8') as f:
            json.dump({'bolsas': _bolsas, 'vistas': _vistas, 'ultima': _ultima_mostrada}, f, indent=2)
    except Exception as e:
        logger.warning(f"No se pudo guardar el historial de wallpapers: {e}")

def _hay_vecinos_iguales(bolsa: list[str]) -> bool:
    return any(bolsa[i] == bolsa[i - 1] for i in range(1, len(bolsa)))


def _barajar_ronda(pool: list[str], ultima: str | None) -> list[str]:
    """
    Arma una ronda nueva: cada imagen aparece marcas.repeticiones() veces
    (los favoritos dos). Intenta que las copias de un favorito no queden
    seguidas y que la primera en salir no sea la última mostrada.
    """
    bolsa = [img for img in pool for _ in range(marcas.repeticiones(img))]
    for _ in range(50):
        random.shuffle(bolsa)
        if not _hay_vecinos_iguales(bolsa) and (len(set(bolsa)) < 2 or bolsa[-1] != ultima):
            break
    return bolsa


def _insertar_separado(bolsa: list[str], img: str) -> None:
    """Inserta img en una posición aleatoria, evitando dejarla junto a otra copia suya."""
    pos = random.randint(0, len(bolsa))
    for _ in range(20):
        antes = bolsa[pos - 1] if pos > 0 else None
        despues = bolsa[pos] if pos < len(bolsa) else None
        if img not in (antes, despues):
            break
        pos = random.randint(0, len(bolsa))
    bolsa.insert(pos, img)


def siguiente_imagen(clave: str, pool: list[str], evitar: set[str] = frozenset()) -> str | None:
    """
    Devuelve la siguiente imagen de la bolsa `clave` (una por carpeta).
    No repite ninguna imagen hasta que se hayan mostrado todas las del pool.
    - Imágenes excluidas no salen; los favoritos salen dos veces por ronda.
    - Imágenes borradas de la carpeta se quitan de la bolsa.
    - Imágenes nuevas se agregan a la bolsa en una posición aleatoria.
    - Al rebarajar, evita que la primera sea la última mostrada.
    - `evitar` permite no repetir la imagen que ya tiene otro monitor.
    Devuelve None si no queda ninguna imagen disponible.
    """
    pool     = marcas.filtrar(pool)
    if not pool:
        return None
    bolsa    = _bolsas.get(clave, [])
    vistas   = _vistas.get(clave, [])
    actuales = set(pool)

    # Quitar imágenes que ya no existen (o que se excluyeron)
    bolsa  = [img for img in bolsa if img in actuales]
    vistas = [img for img in vistas if img in actuales]

    # Ajustar cuántas veces queda cada imagen en esta ronda: agrega las
    # nuevas, una copia extra si se marcó favorito y quita la copia extra
    # si se desmarcó.
    en_bolsa  = Counter(bolsa)
    en_vistas = Counter(vistas)
    for img in pool:
        faltan = marcas.repeticiones(img) - en_vistas[img] - en_bolsa[img]
        for _ in range(faltan):
            _insertar_separado(bolsa, img)
        for _ in range(min(-faltan, en_bolsa[img])):
            bolsa.remove(img)

    if not bolsa:
        # Se mostraron todas: nueva ronda barajada
        bolsa  = _barajar_ronda(pool, _ultima_mostrada.get(clave))
        vistas = []

    # Sacar desde el final; si choca con otro monitor, tomar otra de la bolsa
    idx = len(bolsa) - 1
    for i in range(len(bolsa) - 1, -1, -1):
        if bolsa[i] not in evitar:
            idx = i
            break
    img = bolsa.pop(idx)
    vistas.append(img)

    _bolsas[clave] = bolsa
    _vistas[clave] = vistas
    _ultima_mostrada[clave] = img
    return img

# ─── Cambio de wallpaper ──────────────────────────────────────────────────────

def cambiar_wallpaper(posicion: int = DWPOS_FILL, solo_monitores: list[str] | None = None) -> None:
    """
    Asigna un wallpaper aleatorio distinto a cada monitor via COM.
    Elige automáticamente portrait o landscape según la orientación del monitor.
    Incluye debounce y lock para evitar race conditions.
    Con `solo_monitores` cambia solo esos monitores (sin debounce), p. ej.
    al excluir la imagen que tienen puesta.
    """
    global current_wallpapers, _last_change_time

    # Debounce
    now = time.monotonic()
    if solo_monitores is None and now - _last_change_time < DEBOUNCE_SECONDS:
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

        if solo_monitores is not None:
            monitores = [m for m in monitores if m in solo_monitores]
            if not monitores:
                return

        imagenes_landscape = marcas.filtrar(obtener_imagenes(CARPETA_IMAGENES_NORMALES))
        imagenes_portrait  = marcas.filtrar(obtener_imagenes(CARPETA_IMAGENES_PORTRAIT))

        if not imagenes_landscape and not imagenes_portrait:
            logger.warning("No hay imágenes disponibles (carpetas vacías o todas excluidas)")
            return

        dw = _crear_interfaz()
        dw.SetPosition(posicion)

        if not _bolsas:
            _cargar_historial()

        # Imágenes ya asignadas en esta ronda, para no repetir entre monitores
        usadas: set[str] = {
            img for m, img in current_wallpapers.items() if m not in monitores
        }

        for monitor_id in monitores:
            orientacion = obtener_orientacion_monitor(monitor_id)

            if orientacion == "portrait" and imagenes_portrait:
                pool  = imagenes_portrait
                clave = CARPETA_IMAGENES_PORTRAIT
            elif imagenes_landscape:
                pool  = imagenes_landscape
                clave = CARPETA_IMAGENES_NORMALES
            else:
                # Fallback a portrait si no hay landscape disponible
                pool  = imagenes_portrait
                clave = CARPETA_IMAGENES_PORTRAIT

            img = siguiente_imagen(os.path.abspath(clave), pool, usadas)
            if img is None:
                continue
            usadas.add(img)

            # Un fallo en un monitor no debe impedir cambiar los demás.
            try:
                dw.SetWallpaper(monitor_id, img)
            except Exception:
                logger.exception(f"No se pudo asignar {img} al monitor …{monitor_id[-30:]}")
                continue
            current_wallpapers[monitor_id] = img
            logger.info(f"Monitor [{monitor_id[-30:]}] ({orientacion}) → {os.path.basename(img)}")

        _guardar_historial()
        _notificar_cambio()

    except comtypes.COMError as e:
        logger.error(f"Error COM al cambiar wallpaper: {e}")
    except Exception:
        logger.exception("Error inesperado al cambiar wallpaper")
    finally:
        _wallpaper_lock.release()

def crear_imagen_negro(ruta: str) -> None:
    """Crea una imagen sólida negra temporal."""
    img = Image.new('RGB', (1920, 1080), (0, 0, 0))
    img.save(ruta)


def poner_negro() -> None:
    """Pone un fondo negro sólido en todos los monitores (hasta el próximo cambio)."""
    global _last_change_time

    now = time.monotonic()
    if now - _last_change_time < DEBOUNCE_SECONDS:
        logger.debug("Negro ignorado: demasiado rápido (debounce)")
        return

    if not _wallpaper_lock.acquire(blocking=False):
        logger.debug("Negro ignorado: operación ya en progreso")
        return

    try:
        _last_change_time = time.monotonic()

        temp_img = os.path.join(tempfile.gettempdir(), "wallpaperchanger_negro.png")
        crear_imagen_negro(temp_img)

        dw = _crear_interfaz()
        monitores = obtener_monitores()

        if monitores:
            dw.SetPosition(DWPOS_CENTER)
            for monitor_id in monitores:
                try:
                    dw.SetWallpaper(monitor_id, temp_img)
                    current_wallpapers[monitor_id] = temp_img
                    logger.info(f"Monitor [{monitor_id[-30:]}] → Negro")
                except Exception:
                    logger.exception(f"No se pudo poner negro en el monitor …{monitor_id[-30:]}")
            _notificar_cambio()
        else:
            # Sin monitores detectados por COM: usar el color de fondo
            dw.SetBackgroundColor(0)
            logger.info("No se detectaron monitores; fondo negro por color de fondo")

    except Exception:
        logger.exception("Error al poner el fondo negro")
    finally:
        _wallpaper_lock.release()

# ─── Favoritos y excluidos ──────────────────────────────────────────────────────

def es_imagen_negro(ruta: str) -> bool:
    return os.path.basename(ruta) == "wallpaperchanger_negro.png"


def excluir_y_reemplazar(ruta: str) -> None:
    """
    Excluye la imagen y cambia enseguida los monitores que la tienen puesta.
    Hace COM, así que conviene llamarla en un hilo aparte (no en el de Tk).
    """
    marcas.marcar_excluido(ruta, True)
    clave = os.path.normcase(os.path.abspath(ruta))
    afectados = [
        m for m, img in list(current_wallpapers.items())
        if os.path.normcase(os.path.abspath(img)) == clave
    ]
    if afectados:
        cambiar_wallpaper(solo_monitores=afectados)
    else:
        _notificar_cambio()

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
