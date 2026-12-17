"""Ventana "Acerca de": autor, redes, contacto y licencia."""
import tkinter as tk
import webbrowser
import customtkinter as ctk
from PIL import Image, ImageDraw

VERSION = "3.0"
AUTOR = "Dan Eduardo"
ANIO = "2026"

# (texto visible, enlace)
ENLACES = [
    ("TikTok", "@daneduardo1", "https://www.tiktok.com/@daneduardo1"),
    ("YouTube", "@daneduardo", "https://www.youtube.com/@daneduardo"),
    ("GitHub", "daneduardo/wallpaperChangerWin", "https://github.com/daneduardo/wallpaperChangerWin"),
]

# Mismos colores que la ventana principal (modo claro, modo oscuro)
COLOR_TARJETA = ("#f7f7f8", "#2b2b2b")
COLOR_TEXTO_SECUNDARIO = ("#5f6368", "#a8a8a8")
COLOR_ACENTO = ("#2e7d32", "#4CAF50")
COLOR_BOTON_SECUNDARIO = ("#dcdce0", "#3a3a3a")
COLOR_BOTON_SECUNDARIO_HOVER = ("#c8c8ce", "#474747")

TAMANO_LOGO = 140


def _logo_redondo(ruta: str, tamano: int) -> Image.Image | None:
    """Carga el logo y lo recorta en círculo; None si no se encuentra."""
    try:
        img = Image.open(ruta).convert("RGBA").resize((tamano * 2, tamano * 2), Image.LANCZOS)
    except Exception:
        return None
    mascara = Image.new("L", img.size, 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, img.size[0] - 1, img.size[1] - 1), fill=255)
    img.putalpha(mascara)
    return img


class VentanaAcercaDe:
    def __init__(self, padre: tk.Misc, logo: str | None = None, icono: str | None = None):
        self.win = ctk.CTkToplevel(padre)
        self.win.title("Acerca de Wallpaper Changer")
        self.win.geometry("420x560")
        self.win.resizable(False, False)
        # transient() esconde la ventana si la principal está oculta
        if padre.winfo_viewable():
            self.win.transient(padre)
        if icono:
            # CTkToplevel pone su propio icono unos ms después de crearse.
            def poner_icono():
                try:
                    self.win.iconbitmap(icono)
                except Exception:
                    pass
            self.win.after(250, poner_icono)

        fuente = ctk.CTkFont(family="Segoe UI", size=13)
        fuente_pequena = ctk.CTkFont(family="Segoe UI", size=12)
        fuente_enlace = ctk.CTkFont(family="Segoe UI", size=13, underline=True)

        marco = ctk.CTkFrame(self.win, fg_color="transparent")
        marco.pack(fill="both", expand=True, padx=24, pady=20)

        img = _logo_redondo(logo, TAMANO_LOGO) if logo else None
        if img is not None:
            self._logo = ctk.CTkImage(light_image=img, dark_image=img, size=(TAMANO_LOGO, TAMANO_LOGO))
            ctk.CTkLabel(marco, image=self._logo, text="").pack(pady=(0, 12))

        ctk.CTkLabel(
            marco, text="Wallpaper Changer",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold"),
        ).pack()
        ctk.CTkLabel(
            marco, text=f"Versión {VERSION}", font=fuente, text_color=COLOR_TEXTO_SECUNDARIO,
        ).pack(pady=(0, 10))

        ctk.CTkLabel(
            marco, text=f"Creado por {AUTOR}",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
        ).pack(pady=(0, 10))

        tarjeta = ctk.CTkFrame(marco, corner_radius=12, fg_color=COLOR_TARJETA)
        tarjeta.pack(fill="x", pady=(0, 12))
        for fila, (nombre, texto, url) in enumerate(ENLACES):
            arriba = 12 if fila == 0 else 4
            abajo = 12 if fila == len(ENLACES) - 1 else 4
            ctk.CTkLabel(tarjeta, text=f"{nombre}:", font=fuente, anchor="w").grid(
                row=fila, column=0, sticky="w", padx=(16, 8), pady=(arriba, abajo))
            enlace = ctk.CTkLabel(
                tarjeta, text=texto, font=fuente_enlace, text_color=COLOR_ACENTO,
                anchor="w", cursor="hand2",
            )
            enlace.grid(row=fila, column=1, sticky="w", padx=(0, 16), pady=(arriba, abajo))
            enlace.bind("<Button-1>", lambda e, u=url: webbrowser.open(u))

        ctk.CTkLabel(
            marco, text=f"© {ANIO} {AUTOR} · Open source",
            font=fuente_pequena, text_color=COLOR_TEXTO_SECUNDARIO,
        ).pack()

        ctk.CTkButton(
            marco, text="Cerrar", command=self.win.destroy, width=120, height=32,
            corner_radius=8, font=fuente, fg_color=COLOR_BOTON_SECUNDARIO,
            hover_color=COLOR_BOTON_SECUNDARIO_HOVER, text_color=("gray10", "gray92"),
        ).pack(side="bottom")

        self.win.after(100, self.win.lift)
