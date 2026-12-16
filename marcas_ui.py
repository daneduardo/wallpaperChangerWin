"""Ventana para revisar y quitar favoritos y excluidos."""
import os
import tkinter as tk
from tkinter import ttk
import marcas


class VentanaMarcas:
    """
    Dos listas (Favoritos / Excluidos) con un botón para quitar la selección.
    `al_cambiar` se llama (en el hilo de Tk) después de cada cambio.
    """

    def __init__(self, padre: tk.Misc, al_cambiar=None, icono: str | None = None):
        self.al_cambiar = al_cambiar
        self.win = tk.Toplevel(padre)
        self.win.title("Favoritos y excluidos")
        self.win.geometry("640x480")
        self.win.minsize(480, 360)
        self.win.configure(bg="#1e1e1e")
        if icono:
            try:
                self.win.iconbitmap(icono)
            except Exception:
                pass

        marco = ttk.Frame(self.win, padding=15)
        marco.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            marco,
            text="Los favoritos salen dos veces por ronda. Los excluidos no salen nunca.",
        ).pack(anchor=tk.W, pady=(0, 10))

        cuaderno = ttk.Notebook(marco)
        cuaderno.pack(fill=tk.BOTH, expand=True)

        self.lista_fav = self._crear_pestana(cuaderno, "Favoritos", "Quitar de favoritos",
                                             lambda r: marcas.marcar_favorito(r, False))
        self.lista_exc = self._crear_pestana(cuaderno, "Excluidos", "Volver a mostrar",
                                             lambda r: marcas.marcar_excluido(r, False))

        ttk.Button(marco, text="Cerrar", command=self.win.destroy).pack(side=tk.BOTTOM, pady=(10, 0))

        self.recargar()
        self.win.lift()
        self.win.focus_force()

    def _crear_pestana(self, cuaderno, titulo, texto_boton, quitar):
        pestana = ttk.Frame(cuaderno, padding=10)
        cuaderno.add(pestana, text=titulo)

        caja = ttk.Frame(pestana)
        caja.pack(fill=tk.BOTH, expand=True)
        lista = tk.Listbox(
            caja, selectmode=tk.EXTENDED, bg="#2d2d2d", fg="#e0e0e0",
            selectbackground="#4CAF50", highlightthickness=0, borderwidth=0,
            font=("Segoe UI", 10),
        )
        barra = ttk.Scrollbar(caja, orient=tk.VERTICAL, command=lista.yview)
        lista.configure(yscrollcommand=barra.set)
        barra.pack(side=tk.RIGHT, fill=tk.Y)
        lista.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        lista.rutas = []  # rutas completas, en el mismo orden que la lista

        def quitar_seleccion():
            for i in lista.curselection():
                quitar(lista.rutas[i])
            self.recargar()
            if self.al_cambiar:
                self.al_cambiar()

        ttk.Button(pestana, text=texto_boton, command=quitar_seleccion).pack(anchor=tk.E, pady=(8, 0))
        return lista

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
