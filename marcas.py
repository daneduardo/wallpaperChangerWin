"""
Favoritos y excluidos.

- Favorito: sale dos veces por ronda de la baraja (el resto, una vez).
- Excluido: no sale nunca, hasta que se quite de la lista.

Se guarda en %APPDATA%\\WallpaperChanger\\wallpaper_marcas.json, junto a la
configuración. Las rutas se comparan sin distinguir mayúsculas (Windows).
"""
import os
import json
import logging
import threading

logger = logging.getLogger(__name__)

MARCAS_FILE = "wallpaper_marcas.json"
REPETICIONES_FAVORITO = 2  # veces que sale un favorito en cada ronda

_lock = threading.RLock()
_favoritos: dict[str, str] = {}   # clave normalizada -> ruta original
_excluidos: dict[str, str] = {}
_carpeta: str | None = None       # carpeta del archivo; None = sin cargar


def _clave(ruta: str) -> str:
    return os.path.normcase(os.path.abspath(ruta))


def _ruta_archivo() -> str:
    return os.path.join(_carpeta or "", MARCAS_FILE)


def cargar(carpeta: str) -> None:
    """Lee las marcas de `carpeta` (la carpeta de configuración)."""
    global _carpeta, _favoritos, _excluidos
    with _lock:
        _carpeta = carpeta
        _favoritos, _excluidos = {}, {}
        try:
            with open(_ruta_archivo(), "r", encoding="utf-8") as f:
                datos = json.load(f)
            _favoritos = {_clave(r): r for r in datos.get("favoritos", [])}
            _excluidos = {_clave(r): r for r in datos.get("excluidos", [])}
            # Si por error una imagen quedó en ambas listas, gana excluir.
            for k in _excluidos:
                _favoritos.pop(k, None)
        except FileNotFoundError:
            pass
        except Exception as e:
            logger.warning(f"No se pudieron leer favoritos/excluidos: {e}")


def _guardar() -> None:
    if _carpeta is None:
        return
    try:
        os.makedirs(_carpeta, exist_ok=True)
        tmp = _ruta_archivo() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "favoritos": sorted(_favoritos.values(), key=str.lower),
                    "excluidos": sorted(_excluidos.values(), key=str.lower),
                },
                f, indent=2, ensure_ascii=False,
            )
        os.replace(tmp, _ruta_archivo())
    except Exception as e:
        logger.warning(f"No se pudieron guardar favoritos/excluidos: {e}")


# ─── Consultas ────────────────────────────────────────────────────────────────

def es_favorito(ruta: str) -> bool:
    with _lock:
        return _clave(ruta) in _favoritos


def es_excluido(ruta: str) -> bool:
    with _lock:
        return _clave(ruta) in _excluidos


def favoritos() -> list[str]:
    with _lock:
        return sorted(_favoritos.values(), key=lambda r: os.path.basename(r).lower())


def excluidos() -> list[str]:
    with _lock:
        return sorted(_excluidos.values(), key=lambda r: os.path.basename(r).lower())


def repeticiones(ruta: str) -> int:
    """Cuántas veces debe salir la imagen en una ronda (0 = excluida)."""
    with _lock:
        k = _clave(ruta)
        if k in _excluidos:
            return 0
        return REPETICIONES_FAVORITO if k in _favoritos else 1


def filtrar(pool: list[str]) -> list[str]:
    """Quita del pool las imágenes excluidas."""
    with _lock:
        return [r for r in pool if _clave(r) not in _excluidos]


# ─── Cambios ──────────────────────────────────────────────────────────────────

def marcar_favorito(ruta: str, activo: bool = True) -> None:
    with _lock:
        k = _clave(ruta)
        if activo:
            _excluidos.pop(k, None)
            _favoritos[k] = os.path.abspath(ruta)
        else:
            _favoritos.pop(k, None)
        _guardar()
    logger.info(f"{'Favorito' if activo else 'Ya no es favorito'}: {os.path.basename(ruta)}")


def marcar_excluido(ruta: str, activo: bool = True) -> None:
    with _lock:
        k = _clave(ruta)
        if activo:
            _favoritos.pop(k, None)
            _excluidos[k] = os.path.abspath(ruta)
        else:
            _excluidos.pop(k, None)
        _guardar()
    logger.info(f"{'Excluido' if activo else 'Ya no está excluido'}: {os.path.basename(ruta)}")
