"""Ventana para revisar y quitar favoritos y excluidos."""
import os
import tkinter as tk
import customtkinter as ctk
import marcas

# Mismos colores que la ventana principal (modo claro, modo oscuro)
COLOR_TARJETA = ("#f7f7f8", "#2b2b2b")
COLOR_LISTA = ("#ffffff", "#232323")
COLOR_TEXTO_LISTA = ("#1f1f1f", "#e0e0e0")
COLOR_TEXTO_SECUNDARIO = ("#5f6368", "#a8a8a8")
COLOR_ACENTO = ("#2e7d32", "#4CAF50")
COLOR_ACENTO_HOVER = ("#256628", "#45a049")
COLOR_BOTON_SECUNDARIO = ("#dcdce0", "#3a3a3a")
COLOR_BOTON_SECUNDARIO_HOVER = ("#c8c8ce", "#474747")


class VentanaMarcas:
    """
    Dos listas (Favoritos / Excluidos) con un botón para quitar la selección.
    `al_cambiar` se llama (en el hilo de Tk) después de cada cambio.
    """

    def __init__(self, padre: tk.Misc, al_cambiar=None, icono: str | None = None):
        self.al_cambiar = al_cambiar
        self.win = ctk.CTkToplevel(padre)
        self.win.title("Favoritos y excluidos")
        self.win.geometry("640x480")
        self.win.minsize(480, 360)
        if icono:
            # CTkToplevel pone su propio icono unos ms después de crearse;
            # se aplica el nuestro un poco más tarde para que no lo pise.
            def poner_icono():
                try:
                    self.win.iconbitmap(icono)
                except Exception:
                    pass
            self.win.after(250, poner_icono)

        fuente = ctk.CTkFont(family="Segoe UI", size=13)
        self.fuente_lista = ("Segoe UI", 10)

        marco = ctk.CTkFrame(self.win, fg_color="transparent")
        marco.pack(fill="both", expand=True, padx=16, pady=14)

        ctk.CTkLabel(
            marco, font=fuente, text_color=COLOR_TEXTO_SECUNDARIO, anchor="w",
            text="Los favoritos salen dos veces por ronda. Los excluidos no salen nunca.",
        ).pack(fill="x", pady=(0, 8))

        ctk.CTkButton(
            marco, text="Cerrar", command=self.win.destroy, width=120, height=32,
            corner_radius=8, font=fuente, fg_color=COLOR_BOTON_SECUNDARIO,
            hover_color=COLOR_BOTON_SECUNDARIO_HOVER, text_color=("gray10", "gray92"),
        ).pack(side="bottom", pady=(10, 0))

        pestanas = ctk.CTkTabview(
            marco, corner_radius=12, fg_color=COLOR_TARJETA,
            segmented_button_selected_color=COLOR_ACENTO,
            segmented_button_selected_hover_color=COLOR_ACENTO_HOVER,
        )
        pestanas.pack(fill="both", expand=True)

        self._listas = []
        self.lista_fav = self._crear_pestana(pestanas, "Favoritos", "Quitar de favoritos",
                                             lambda r: marcas.marcar_favorito(r, False), fuente)
        self.lista_exc = self._crear_pestana(pestanas, "Excluidos", "Volver a mostrar",
                                             lambda r: marcas.marcar_excluido(r, False), fuente)

        # Las listas son de Tk puro: se recolorean al cambiar el modo de Windows
        self._aplicar_colores_listas()
        ctk.AppearanceModeTracker.add(self._aplicar_colores_listas, self.win)

        self.recargar()
        self.win.lift()
        self.win.focus_force()
        # Que la ventana quede delante de la de configuración
        self.win.after(100, self.win.lift)

    def _crear_pestana(self, pestanas, titulo, texto_boton, quitar, fuente):
        pestana = pestanas.add(titulo)

        ctk.CTkButton(
            pestana, text=texto_boton, width=170, height=32, corner_radius=8, font=fuente,
            fg_color=COLOR_ACENTO, hover_color=COLOR_ACENTO_HOVER, text_color="white",
            command=lambda: quitar_seleccion(),
        ).pack(side="bottom", anchor="e", pady=(8, 0))

        caja = ctk.CTkFrame(pestana, fg_color="transparent")
        caja.pack(fill="both", expand=True)
        lista = tk.Listbox(
            caja, selectmode=tk.EXTENDED, highlightthickness=0, borderwidth=0,
            activestyle="none", font=self.fuente_lista,
        )
        barra = ctk.CTkScrollbar(caja, orientation="vertical", command=lista.yview)
        lista.configure(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        lista.pack(side="left", fill="both", expand=True)
        lista.rutas = []  # rutas completas, en el mismo orden que la lista
        self._listas.append(lista)

        def quitar_seleccion():
            for i in lista.curselection():
                quitar(lista.rutas[i])
            self.recargar()
            if self.al_cambiar:
                self.al_cambiar()

        return lista

    def _aplicar_colores_listas(self, modo=None):
        oscuro = (modo or ctk.get_appearance_mode()) == "Dark"
        i = 1 if oscuro else 0
        for lista in self._listas:
            lista.configure(
                bg=COLOR_LISTA[i], fg=COLOR_TEXTO_LISTA[i],
                selectbackground=COLOR_ACENTO[i], selectforeground="white",
            )

    def recargar(self):
        if not self.win.winfo_exists():
            return
        for lista, rutas in ((self.lista_fav, marcas.favoritos()),
                             (self.lista_exc, marcas.excluidos())):
            lista.delete(0, tk.END)
            lista.rutas = rutas
            for ruta in rutas:
                nombre = os.path.basename(ruta)
                carpeta = os.path.basename(os.path.dirname(ruta))
                aviso = "" if os.path.exists(ruta) else "  (no existe)"
                lista.insert(tk.END, f"{nombre}   —   {carpeta}{aviso}")
