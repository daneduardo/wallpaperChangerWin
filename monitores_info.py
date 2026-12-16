"""
Nombre "amigable" y resolución de cada monitor, para mostrarlos en la UI.

Usa la API DisplayConfig de Windows (QueryDisplayConfig +
DisplayConfigGetDeviceInfo), que devuelve para cada monitor activo:
  - su nombre según el EDID (p.ej. "DELL U2720Q"),
  - su device path, el mismo que usa IDesktopWallpaper como monitor_id,
  - la resolución real en píxeles del modo actual.

Todo es "best effort": si algo falla se devuelve un diccionario vacío y la UI
usa nombres genéricos ("Monitor 1").
"""
import ctypes
import logging
import sys

logger = logging.getLogger(__name__)

_QDC_ONLY_ACTIVE_PATHS = 0x00000002
_DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME = 2
_DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE = 1
_DISPLAYCONFIG_PATH_MODE_IDX_INVALID = 0xFFFFFFFF
_OUTPUT_TECHNOLOGY_INTERNAL = 0x80000000
_ERROR_SUCCESS = 0
_ERROR_INSUFFICIENT_BUFFER = 122


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_uint32), ("HighPart", ctypes.c_int32)]


class _PATH_SOURCE_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("statusFlags", ctypes.c_uint32),
    ]


class _RATIONAL(ctypes.Structure):
    _fields_ = [("Numerator", ctypes.c_uint32), ("Denominator", ctypes.c_uint32)]


class _PATH_TARGET_INFO(ctypes.Structure):
    _fields_ = [
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
        ("modeInfoIdx", ctypes.c_uint32),
        ("outputTechnology", ctypes.c_uint32),
        ("rotation", ctypes.c_uint32),
        ("scaling", ctypes.c_uint32),
        ("refreshRate", _RATIONAL),
        ("scanLineOrdering", ctypes.c_uint32),
        ("targetAvailable", ctypes.c_int32),
        ("statusFlags", ctypes.c_uint32),
    ]


class _PATH_INFO(ctypes.Structure):
    _fields_ = [
        ("sourceInfo", _PATH_SOURCE_INFO),
        ("targetInfo", _PATH_TARGET_INFO),
        ("flags", ctypes.c_uint32),
    ]


class _SOURCE_MODE(ctypes.Structure):
    _fields_ = [
        ("width", ctypes.c_uint32),
        ("height", ctypes.c_uint32),
        ("pixelFormat", ctypes.c_uint32),
        ("x", ctypes.c_int32),
        ("y", ctypes.c_int32),
    ]


class _MODE_UNION(ctypes.Union):
    # El miembro más grande (DISPLAYCONFIG_TARGET_MODE) ocupa 48 bytes.
    _fields_ = [("sourceMode", _SOURCE_MODE), ("_raw", ctypes.c_ubyte * 48)]


class _MODE_INFO(ctypes.Structure):
    _fields_ = [
        ("infoType", ctypes.c_uint32),
        ("id", ctypes.c_uint32),
        ("adapterId", _LUID),
        ("info", _MODE_UNION),
    ]


class _DEVICE_INFO_HEADER(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("adapterId", _LUID),
        ("id", ctypes.c_uint32),
    ]


class _TARGET_DEVICE_NAME(ctypes.Structure):
    _fields_ = [
        ("header", _DEVICE_INFO_HEADER),
        ("flags", ctypes.c_uint32),
        ("outputTechnology", ctypes.c_uint32),
        ("edidManufactureId", ctypes.c_uint16),
        ("edidProductCodeId", ctypes.c_uint16),
        ("connectorInstance", ctypes.c_uint32),
        ("monitorFriendlyDeviceName", ctypes.c_wchar * 64),
        ("monitorDevicePath", ctypes.c_wchar * 128),
    ]


def _consultar_rutas():
    """Llama a QueryDisplayConfig y devuelve (paths, modes) de los monitores activos."""
    user32 = ctypes.windll.user32
    for _ in range(3):  # la configuración puede cambiar entre las dos llamadas
        n_paths = ctypes.c_uint32(0)
        n_modes = ctypes.c_uint32(0)
        res = user32.GetDisplayConfigBufferSizes(
            _QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), ctypes.byref(n_modes)
        )
        if res != _ERROR_SUCCESS:
            raise OSError(f"GetDisplayConfigBufferSizes devolvió {res}")
        paths = (_PATH_INFO * n_paths.value)()
        modes = (_MODE_INFO * n_modes.value)()
        res = user32.QueryDisplayConfig(
            _QDC_ONLY_ACTIVE_PATHS,
            ctypes.byref(n_paths), paths,
            ctypes.byref(n_modes), modes,
            None,
        )
        if res == _ERROR_SUCCESS:
            return paths[: n_paths.value], modes[: n_modes.value]
        if res != _ERROR_INSUFFICIENT_BUFFER:
            raise OSError(f"QueryDisplayConfig devolvió {res}")
    raise OSError("QueryDisplayConfig: la configuración de pantallas cambió varias veces")


def obtener_info_monitores() -> dict:
    """
    Devuelve {device_path_en_minúsculas: {"nombre": str, "ancho": int, "alto": int}}.
    "nombre" puede venir vacío (p.ej. en algunas pantallas de portátil) y
    ancho/alto pueden ser 0 si no se pudo leer el modo.
    """
    if not sys.platform.startswith("win"):
        return {}
    info = {}
    try:
        paths, modes = _consultar_rutas()
        user32 = ctypes.windll.user32
        for path in paths:
            target = _TARGET_DEVICE_NAME()
            target.header.type = _DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME
            target.header.size = ctypes.sizeof(_TARGET_DEVICE_NAME)
            target.header.adapterId = path.targetInfo.adapterId
            target.header.id = path.targetInfo.id
            if user32.DisplayConfigGetDeviceInfo(ctypes.byref(target)) != _ERROR_SUCCESS:
                continue
            device_path = target.monitorDevicePath
            if not device_path:
                continue

            nombre = target.monitorFriendlyDeviceName.strip()
            if not nombre and target.outputTechnology == _OUTPUT_TECHNOLOGY_INTERNAL:
                nombre = "Pantalla integrada"

            ancho = alto = 0
            idx = path.sourceInfo.modeInfoIdx
            if idx != _DISPLAYCONFIG_PATH_MODE_IDX_INVALID and idx < len(modes):
                modo = modes[idx]
                if modo.infoType == _DISPLAYCONFIG_MODE_INFO_TYPE_SOURCE:
                    ancho = modo.info.sourceMode.width
                    # Ya viene en la orientación del escritorio (girada si
                    # la pantalla está en vertical).
                    alto = modo.info.sourceMode.height

            info[device_path.lower()] = {"nombre": nombre, "ancho": ancho, "alto": alto}
    except Exception as e:
        logger.warning("No se pudo leer la información de los monitores: %s", e)
    return info
