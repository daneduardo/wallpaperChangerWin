import os
import sys
import json
import queue
import logging
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk
import pystray
from PIL import Image, ImageDraw
import mywallpaperchanger as wpc
import sistema
import monitores_info
import marcas
from marcas_ui import VentanaMarcas
from acerca_de import VentanaAcercaDe
import atajos

logger = logging.getLogger(__name__)

# Cada cuánto el hilo de Tkinter revisa acciones pedidas desde la bandeja (ms)
UI_QUEUE_POLL_MS = 100

def resource_path(relative_path):
    """Resuelve una ruta de recurso tanto en modo script como en el .exe compilado."""
    if getattr(sys, "frozen", False):
        base_path = os.path.dirname(sys.executable)
    else:
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


def create_icon_image(width, height, color1, color2):
    """Genera un icono simple de respaldo por si no se encuentra assets/icon.png."""
    image = Image.new('RGB', (width, height), color1)
    dc = ImageDraw.Draw(image)
    dc.rectangle((width // 2, 0, width, height // 2), fill=color2)
    dc.rectangle((0, height // 2, width // 2, height), fill=color2)
    return image


def load_tray_icon():
    """Carga el icono personalizado de la bandeja; si falta el archivo, usa uno simple."""
    icon_path = resource_path(os.path.join("assets", "icon.png"))
    try:
        return Image.open(icon_path)
    except Exception as e:
        logger.warning("No se pudo cargar el icono personalizado (%s): %s", icon_path, e)
        return create_icon_image(64, 64, '#1e1e1e', '#4CAF50')

# ─── Apariencia ───────────────────────────────────────────────────────────────
# Colores (modo claro, modo oscuro). customtkinter elige según el modo de Windows.
COLOR_TARJETA = ("#f7f7f8", "#2b2b2b")
COLOR_TARJETA_MONITOR = ("#e9e9ec", "#353535")
COLOR_TEXTO_SECUNDARIO = ("#5f6368", "#a8a8a8")
COLOR_ACENTO = ("#2e7d32", "#4CAF50")
COLOR_ACENTO_HOVER = ("#256628", "#45a049")
COLOR_BOTON_SECUNDARIO = ("#dcdce0", "#3a3a3a")
COLOR_BOTON_SECUNDARIO_HOVER = ("#c8c8ce", "#474747")

# Tamaño máximo de cada vista previa (en píxeles lógicos; customtkinter la
# escala según el DPI de la pantalla).
PREVIEW_MAX = (220, 140)

# Cada cuánto se actualiza la cuenta regresiva mientras la ventana está visible (ms)
CONTADOR_MS = 1000


def formatear_tiempo(segundos: float) -> str:
    """5:07 o 1:02:03, según si falta más o menos de una hora."""
    segundos = max(0, int(round(segundos)))
    horas, resto = divmod(segundos, 3600)
    minutos, seg = divmod(resto, 60)
    if horas:
        return f"{horas}:{minutos:02d}:{seg:02d}"
    return f"{minutos}:{seg:02d}"


class WallpaperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wallpaper Changer Settings")
        
        # Ventana más grande para que quepan las previews y el botón Guardar
        self.root.geometry("760x750")
        self.root.minsize(760, 750)
        self.root.resizable(False, False)
        
        # Intercept the 'X' button to hide instead of close
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        # Icono de la ventana (Windows; iconbitmap necesita un .ico).
        # Llamarlo evita que customtkinter ponga su propio icono.
        try:
            self.root.iconbitmap(resource_path(os.path.join("assets", "icon.ico")))
        except Exception as e:
            logger.warning("No se pudo aplicar el icono de la ventana: %s", e)
        
        # Prevent garbage collection of images
        self.preview_images = []
        # Wallpapers mostrados en las previews, para refrescarlas solo si cambian
        self._previews_mostradas = None
        self._contador_activo = False
        self.ventana_marcas = None
        self.ventana_acerca = None

        # Tkinter no es thread-safe: los callbacks de pystray corren en otro
        # hilo, así que encolan funciones aquí y el hilo de Tk las ejecuta.
        self._ui_queue: "queue.Queue" = queue.Queue()
        self.root.after(UI_QUEUE_POLL_MS, self._process_ui_queue)

        # La configuración se carga antes de armar la ventana, para que
        # los campos muestren lo guardado y no los valores por defecto.
        wpc.cargar_configuracion()
        self.setup_ui()
        
        # Start the UI hidden
        self.root.withdraw()
        
        # Thread 2: Start wallpaper worker daemon
        self.wallpaper_thread = threading.Thread(target=wpc.bucle_wallpaper, daemon=True)
        self.wallpaper_thread.start()

        # Thread 1: Setup and start Tray Icon
        self.setup_tray()

        # Thread 3: atajos de teclado globales
        self.gestor_atajos = atajos.GestorAtajos()
        errores = self.aplicar_atajos()
        if errores:
            # Sin interrumpir el arranque: se avisa en la bandeja cuando el
            # icono ya esté visible.
            self.root.after(3000, lambda: self.notificar(
                "Atajos de teclado", "\n".join(errores.values())))

    def run_on_ui_thread(self, func, *args):
        """Programa func(*args) para ejecutarse en el hilo de Tkinter."""
        self._ui_queue.put((func, args))

    def _process_ui_queue(self):
        try:
            while True:
                func, args = self._ui_queue.get_nowait()
                try:
                    func(*args)
                except Exception:
                    logger.exception(f"Error ejecutando {getattr(func, '__name__', func)} en la UI")
        except queue.Empty:
            pass
        finally:
            self.root.after(UI_QUEUE_POLL_MS, self._process_ui_queue)

    # ─── Construcción de la interfaz ────────────────────────────────────────

    def _tarjeta(self, parent, titulo):
        """Crea un panel redondeado con título; devuelve (tarjeta, contenido)."""
        tarjeta = ctk.CTkFrame(parent, corner_radius=12, fg_color=COLOR_TARJETA)
        ctk.CTkLabel(
            tarjeta, text=titulo, font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold"),
            text_color=COLOR_ACENTO, anchor="w"
        ).pack(fill="x", padx=18, pady=(14, 4))
        contenido = ctk.CTkFrame(tarjeta, fg_color="transparent")
        contenido.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        return tarjeta, contenido

    def _contenido_pestana(self, nombre):
        """Agrega una pestaña al panel de configuración y devuelve su contenido."""
        pestana = self.pestanas.add(nombre)
        contenido = ctk.CTkFrame(pestana, fg_color="transparent")
        contenido.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        return contenido

    def _boton_secundario(self, parent, texto, comando, ancho=110):
        return ctk.CTkButton(
            parent, text=texto, command=comando, width=ancho, height=32, corner_radius=8,
            fg_color=COLOR_BOTON_SECUNDARIO, hover_color=COLOR_BOTON_SECUNDARIO_HOVER,
            text_color=("gray10", "gray92"), font=self.fuente
        )

    def setup_ui(self):
        self.fuente = ctk.CTkFont(family="Segoe UI", size=13)
        self.fuente_pequena = ctk.CTkFont(family="Segoe UI", size=12)
        self.fuente_negrita = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")

        main_frame = ctk.CTkFrame(self.root, fg_color="transparent")
        main_frame.pack(fill="both", expand=True, padx=20, pady=(16, 18))

        # --- Encabezado: título y cuenta regresiva ---
        header = ctk.CTkFrame(main_frame, fg_color="transparent")
        header.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(
            header, text="Wallpaper Changer",
            font=ctk.CTkFont(family="Segoe UI", size=22, weight="bold")
        ).pack(side="left")
        self.contador_label = ctk.CTkLabel(
            header, text="", font=self.fuente, text_color=COLOR_TEXTO_SECUNDARIO,
            fg_color=COLOR_TARJETA, corner_radius=14, height=30
        )
        self.contador_label.pack(side="right", ipadx=12)
        self._boton_secundario(header, "Acerca de", self.abrir_acerca_de, ancho=100).pack(side="right", padx=(0, 10))

        # --- Settings Section: pestañas para que todo quepa sin agrandar la ventana ---
        self.pestanas = ctk.CTkTabview(
            main_frame, height=250, corner_radius=12, fg_color=COLOR_TARJETA,
            segmented_button_selected_color=COLOR_ACENTO,
            segmented_button_selected_hover_color=COLOR_ACENTO_HOVER,
        )
        self.pestanas.pack(fill="x", pady=(0, 14))
        self.pestanas._segmented_button.configure(font=self.fuente)
        settings_frame = self._contenido_pestana("General")

        ctk.CTkLabel(settings_frame, text="Intervalo de tiempo:", font=self.fuente).grid(row=0, column=0, sticky="w", pady=6)
        self.interval_combo = ctk.CTkOptionMenu(
            settings_frame,
            values=[opt["label"] for opt in wpc.OPCIONES_TIEMPO],
            width=160, height=32, corner_radius=8, font=self.fuente, dropdown_font=self.fuente,
            fg_color=COLOR_ACENTO, button_color=COLOR_ACENTO, button_hover_color=COLOR_ACENTO_HOVER,
            dynamic_resizing=False
        )
        self.interval_combo.grid(row=0, column=1, sticky="w", pady=6, padx=10)
        
        current_label = next((opt["label"] for opt in wpc.OPCIONES_TIEMPO if opt["value"] == wpc.intervalo_actual), "5 minutos")
        self.interval_combo.set(current_label)

        self._boton_secundario(settings_frame, "Negro", self.on_black_button).grid(row=0, column=2, pady=6)

        ctk.CTkLabel(settings_frame, text="Carpeta Portrait:", font=self.fuente).grid(row=1, column=0, sticky="w", pady=6)
        self.portrait_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_PORTRAIT)
        ctk.CTkEntry(settings_frame, textvariable=self.portrait_var, height=32, corner_radius=8, font=self.fuente).grid(row=1, column=1, sticky="ew", pady=6, padx=10)
        self._boton_secundario(settings_frame, "Examinar", lambda: self.browse_folder(self.portrait_var)).grid(row=1, column=2, pady=6)

        ctk.CTkLabel(settings_frame, text="Carpeta Landscape:", font=self.fuente).grid(row=2, column=0, sticky="w", pady=6)
        self.landscape_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_NORMALES)
        ctk.CTkEntry(settings_frame, textvariable=self.landscape_var, height=32, corner_radius=8, font=self.fuente).grid(row=2, column=1, sticky="ew", pady=6, padx=10)
        self._boton_secundario(settings_frame, "Examinar", lambda: self.browse_folder(self.landscape_var)).grid(row=2, column=2, pady=6)
        
        self.autostart_var = tk.BooleanVar(value=sistema.inicio_automatico_activo())
        ctk.CTkSwitch(
            settings_frame,
            text="Iniciar con Windows",
            variable=self.autostart_var,
            font=self.fuente,
            progress_color=COLOR_ACENTO
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(10, 0))

        self._boton_secundario(
            settings_frame, "Favoritos y excluidos", self.abrir_ventana_marcas, ancho=170
        ).grid(row=3, column=1, columnspan=2, sticky="e", pady=(10, 0))

        settings_frame.columnconfigure(1, weight=1)

        # --- Horario día / noche ---
        self.setup_horario_ui(self._contenido_pestana("Día y noche"))

        # --- Atajos de teclado ---
        self.setup_atajos_ui(self._contenido_pestana("Atajos"))

        # --- Save Button ---
        # Se empaqueta antes que las previews y abajo, para que siempre se vea.
        ctk.CTkButton(
            main_frame, text="Guardar Configuración", command=self.save_config,
            width=240, height=40, corner_radius=10,
            fg_color=COLOR_ACENTO, hover_color=COLOR_ACENTO_HOVER, text_color="white",
            font=ctk.CTkFont(family="Segoe UI", size=14, weight="bold")
        ).pack(side="bottom", pady=(4, 0))

        # --- Preview Section ---
        preview_card, self.preview_frame = self._tarjeta(main_frame, "Wallpapers actuales")
        preview_card.pack(fill="both", expand=True, pady=(0, 14))

        # Canvas + barra de desplazamiento horizontal para poder ver todas
        # las previews aunque haya más monitores de los que caben.
        self.preview_canvas = tk.Canvas(self.preview_frame, highlightthickness=0, bd=0)
        preview_scrollbar = ctk.CTkScrollbar(
            self.preview_frame, orientation="horizontal", command=self.preview_canvas.xview
        )
        self.preview_canvas.configure(xscrollcommand=preview_scrollbar.set)
        preview_scrollbar.pack(side="bottom", fill="x", pady=(6, 0))
        self.preview_canvas.pack(side="top", fill="both", expand=True)

        # El canvas es de Tk puro: hay que darle el color de la tarjeta a mano
        # y actualizarlo cuando Windows cambia entre modo claro y oscuro.
        self._actualizar_color_canvas()
        ctk.AppearanceModeTracker.add(self._actualizar_color_canvas, self.preview_canvas)

        # Frame con las previews, dentro del canvas
        self.preview_container = ctk.CTkFrame(self.preview_canvas, fg_color=COLOR_TARJETA, corner_radius=0)
        self._preview_window = self.preview_canvas.create_window(
            (0, 0), window=self.preview_container, anchor="nw"
        )

        def _update_scrollregion(event=None):
            self.preview_canvas.configure(scrollregion=self.preview_canvas.bbox("all"))

        def _sync_canvas_height(event):
            # El frame toma la altura del canvas para que las previews queden centradas
            self.preview_canvas.itemconfig(self._preview_window, height=event.height)

        self.preview_container.bind("<Configure>", _update_scrollregion)
        self.preview_canvas.bind("<Configure>", _sync_canvas_height)

        # Rueda del mouse sobre las previews = desplazamiento horizontal
        def _on_mousewheel(event):
            self.preview_canvas.xview_scroll(int(-1 * (event.delta / 120)), "units")

        self.preview_canvas.bind(
            "<Enter>", lambda e: self.preview_canvas.bind_all("<MouseWheel>", _on_mousewheel)
        )
        self.preview_canvas.bind(
            "<Leave>", lambda e: self.preview_canvas.unbind_all("<MouseWheel>")
        )

    def _actualizar_color_canvas(self, modo=None):
        claro, oscuro = COLOR_TARJETA
        modo = modo or ctk.get_appearance_mode()
        self.preview_canvas.configure(bg=oscuro if modo == "Dark" else claro)

    def setup_horario_ui(self, frame):
        """Opción para usar carpetas distintas de día y de noche."""
        self.horario_var = tk.BooleanVar(value=wpc.HORARIO_ACTIVO)
        ctk.CTkSwitch(
            frame,
            text="Usar carpetas distintas de noche",
            variable=self.horario_var,
            command=self._actualizar_estado_horario,
            font=self.fuente,
            progress_color=COLOR_ACENTO,
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(6, 0))

        horas_frame = ctk.CTkFrame(frame, fg_color="transparent")
        horas_frame.grid(row=1, column=0, columnspan=3, sticky="w", pady=(8, 0))
        opciones_hora = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]

        ctk.CTkLabel(horas_frame, text="Día desde:", font=self.fuente).pack(side="left")
        self.hora_dia_var = tk.StringVar(value=wpc.HORA_DIA)
        self.hora_dia_combo = ctk.CTkComboBox(
            horas_frame, variable=self.hora_dia_var, values=opciones_hora, width=100,
            height=32, corner_radius=8, font=self.fuente, dropdown_font=self.fuente,
            button_color=COLOR_ACENTO, button_hover_color=COLOR_ACENTO_HOVER,
        )
        self.hora_dia_combo.pack(side="left", padx=(8, 24))

        ctk.CTkLabel(horas_frame, text="Noche desde:", font=self.fuente).pack(side="left")
        self.hora_noche_var = tk.StringVar(value=wpc.HORA_NOCHE)
        self.hora_noche_combo = ctk.CTkComboBox(
            horas_frame, variable=self.hora_noche_var, values=opciones_hora, width=100,
            height=32, corner_radius=8, font=self.fuente, dropdown_font=self.fuente,
            button_color=COLOR_ACENTO, button_hover_color=COLOR_ACENTO_HOVER,
        )
        self.hora_noche_combo.pack(side="left", padx=8)

        self._horario_widgets = [self.hora_dia_combo, self.hora_noche_combo]

        self.portrait_noche_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_PORTRAIT_NOCHE)
        self.landscape_noche_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_NORMALES_NOCHE)
        for fila, (texto, var) in enumerate(
            [("Portrait de noche:", self.portrait_noche_var),
             ("Landscape de noche:", self.landscape_noche_var)], start=2
        ):
            ctk.CTkLabel(frame, text=texto, font=self.fuente).grid(row=fila, column=0, sticky="w", pady=6)
            entry = ctk.CTkEntry(frame, textvariable=var, height=32, corner_radius=8, font=self.fuente)
            entry.grid(row=fila, column=1, sticky="ew", pady=6, padx=10)
            boton = self._boton_secundario(frame, "Examinar", lambda v=var: self.browse_folder(v))
            boton.grid(row=fila, column=2, pady=6)
            self._horario_widgets += [entry, boton]

        frame.columnconfigure(1, weight=1)
        self._actualizar_estado_horario()

    def _actualizar_estado_horario(self):
        """Habilita los campos de horario solo si la opción está marcada."""
        estado = "normal" if self.horario_var.get() else "disabled"
        for widget in self._horario_widgets:
            widget.configure(state=estado)

    def _cargar_horario_en_ui(self):
        """Refleja en la ventana la configuración cargada por el hilo de wallpaper."""
        self.horario_var.set(wpc.HORARIO_ACTIVO)
        self.hora_dia_var.set(wpc.HORA_DIA)
        self.hora_noche_var.set(wpc.HORA_NOCHE)
        self.portrait_noche_var.set(wpc.CARPETA_IMAGENES_PORTRAIT_NOCHE)
        self.landscape_noche_var.set(wpc.CARPETA_IMAGENES_NORMALES_NOCHE)
        self._actualizar_estado_horario()

    def browse_folder(self, string_var):
        folder = filedialog.askdirectory()
        if folder:
            string_var.set(os.path.normpath(folder))

    # ─── Vistas previas ─────────────────────────────────────────────────────

    def _nombre_y_detalle_monitor(self, numero, monitor_id, info_monitores):
        """Devuelve ("Monitor 1 · DELL U2720Q", "3840 × 2160 · Horizontal")."""
        info = info_monitores.get(monitor_id.lower(), {})
        nombre = f"Monitor {numero}"
        if info.get("nombre"):
            nombre += f" · {info['nombre']}"

        ancho, alto = info.get("ancho", 0), info.get("alto", 0)
        if not (ancho and alto):
            ancho, alto = wpc.obtener_resolucion_monitor(monitor_id)
        if ancho and alto:
            orientacion = "Vertical" if alto > ancho else "Horizontal"
            detalle = f"{ancho} × {alto} · {orientacion}"
        else:
            detalle = "Resolución desconocida"
        return nombre, detalle

    def refresh_previews(self):
        """Loads and scales the currently active wallpapers into the UI."""
        # Copia: el hilo de wallpaper puede modificar el dict mientras iteramos
        wallpapers = list(wpc.current_wallpapers.items())
        self._previews_mostradas = wallpapers

        # Clear existing widgets in the preview container
        for widget in self.preview_container.winfo_children():
            widget.destroy()
            
        self.preview_images.clear() # Clear references

        if not wallpapers:
            ctk.CTkLabel(
                self.preview_container, text="Aún no se han cargado wallpapers...",
                font=self.fuente, text_color=COLOR_TEXTO_SECUNDARIO
            ).pack(pady=20, padx=10)
            return

        info_monitores = monitores_info.obtener_info_monitores()

        col = 0
        for monitor_id, img_path in wallpapers:
            if not os.path.exists(img_path):
                continue
            try:
                with Image.open(img_path) as original:
                    img = original.convert("RGB")
                # Se genera al doble de tamaño para que se vea nítida en
                # pantallas con escalado; CTkImage la ajusta al tamaño final.
                img.thumbnail((PREVIEW_MAX[0] * 2, PREVIEW_MAX[1] * 2), Image.Resampling.LANCZOS)
                escala = min(PREVIEW_MAX[0] / img.width, PREVIEW_MAX[1] / img.height)
                tamano = (max(1, round(img.width * escala)), max(1, round(img.height * escala)))
                photo = ctk.CTkImage(light_image=img, dark_image=img, size=tamano)
                self.preview_images.append(photo)

                tarjeta = ctk.CTkFrame(self.preview_container, corner_radius=10, fg_color=COLOR_TARJETA_MONITOR)
                tarjeta.grid(row=0, column=col, padx=(0 if col == 0 else 12, 0), pady=4, sticky="ns")

                ctk.CTkLabel(tarjeta, text="", image=photo).pack(padx=10, pady=(10, 6))

                nombre, detalle = self._nombre_y_detalle_monitor(col + 1, monitor_id, info_monitores)
                ctk.CTkLabel(
                    tarjeta, text=nombre, font=self.fuente_negrita, height=22,
                    wraplength=PREVIEW_MAX[0], justify="center"
                ).pack(padx=10)
                ctk.CTkLabel(
                    tarjeta, text=detalle, font=self.fuente_pequena, height=20,
                    text_color=COLOR_TEXTO_SECUNDARIO
                ).pack(padx=10, pady=(0, 10))

                if not wpc.es_imagen_negro(img_path):
                    self._crear_botones_marca(tarjeta, img_path)

                col += 1
            except Exception as e:
                logger.warning(f"Error cargando preview de {img_path}: {e}")

    # ─── Cuenta regresiva ───────────────────────────────────────────────────

    def _actualizar_contador(self):
        """Actualiza el texto del próximo cambio y refresca las previews si cambiaron."""
        if not self.root.winfo_viewable():
            self._contador_activo = False
            return

        self._mostrar_tiempo_restante()

        if list(wpc.current_wallpapers.items()) != self._previews_mostradas:
            self.refresh_previews()

        self.root.after(CONTADOR_MS, self._actualizar_contador)

    def _mostrar_tiempo_restante(self):
        proximo = wpc.proximo_cambio
        restante = None if proximo is None else proximo - time.monotonic()
        if restante is None or restante <= 0:
            texto = "Cambiando wallpaper…"
        else:
            texto = f"Próximo cambio en {formatear_tiempo(restante)}"
        self.contador_label.configure(text=texto)

    def _iniciar_contador(self):
        self._mostrar_tiempo_restante()
        if not self._contador_activo:
            self._contador_activo = True
            self.root.after(CONTADOR_MS, self._actualizar_contador)

    def _crear_botones_marca(self, tarjeta, img_path):
        """Botones Favorito / Excluir debajo de la preview de un monitor."""
        botones = ctk.CTkFrame(tarjeta, fg_color="transparent")
        botones.pack(padx=10, pady=(0, 10))
        es_fav = marcas.es_favorito(img_path)
        ctk.CTkButton(
            botones,
            text="★ Quitar favorito" if es_fav else "☆ Favorito",
            command=lambda: self.alternar_favorito(img_path),
            width=120, height=28, corner_radius=8, font=self.fuente_pequena,
            fg_color=COLOR_ACENTO if es_fav else COLOR_BOTON_SECUNDARIO,
            hover_color=COLOR_ACENTO_HOVER if es_fav else COLOR_BOTON_SECUNDARIO_HOVER,
            text_color="white" if es_fav else ("gray10", "gray92"),
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            botones, text="Excluir", command=lambda: self.excluir_en_segundo_plano(img_path),
            width=80, height=28, corner_radius=8, font=self.fuente_pequena,
            fg_color=COLOR_BOTON_SECUNDARIO, hover_color=COLOR_BOTON_SECUNDARIO_HOVER,
            text_color=("gray10", "gray92"),
        ).pack(side="left")

    # ─── Favoritos y excluidos ──────────────────────────────────────────────

    def alternar_favorito(self, img_path):
        marcas.marcar_favorito(img_path, not marcas.es_favorito(img_path))
        self.marcas_cambiadas()

    def excluir_en_segundo_plano(self, img_path):
        """Excluye la imagen y cambia los monitores que la muestran, sin bloquear la UI."""
        def tarea():
            wpc.excluir_y_reemplazar(img_path)
            self.run_on_ui_thread(self.marcas_cambiadas)
        threading.Thread(target=tarea, daemon=True, name="Excluir").start()

    def marcas_cambiadas(self):
        """Refresca previews, ventana de marcas y menú de la bandeja (hilo de Tk)."""
        if self.root.winfo_viewable():
            self.refresh_previews()
        if self.ventana_marcas is not None:
            self.ventana_marcas.recargar()
        self._actualizar_menu_bandeja()

    def abrir_ventana_marcas(self):
        if self.ventana_marcas is not None and self.ventana_marcas.win.winfo_exists():
            self.ventana_marcas.recargar()
            self.ventana_marcas.win.deiconify()
            self.ventana_marcas.win.lift()
            return
        self.ventana_marcas = VentanaMarcas(
            self.root,
            al_cambiar=self.marcas_cambiadas,
            icono=resource_path(os.path.join("assets", "icon.ico")),
        )

    def abrir_acerca_de(self):
        if self.ventana_acerca is not None and self.ventana_acerca.win.winfo_exists():
            self.ventana_acerca.win.deiconify()
            self.ventana_acerca.win.lift()
            return
        self.ventana_acerca = VentanaAcercaDe(
            self.root,
            logo=resource_path(os.path.join("assets", "logo.png")),
            icono=resource_path(os.path.join("assets", "icon.ico")),
        )

    def on_tray_acerca_de(self, icon, item):
        # Se muestra también la ventana principal: el "Acerca de" es hija de ella.
        self.run_on_ui_thread(self.show_window)
        self.run_on_ui_thread(self.abrir_acerca_de)

    # ─── Atajos de teclado ──────────────────────────────────────────────────

    def setup_atajos_ui(self, frame):
        """Campos para elegir los atajos globales de Siguiente y Negro."""
        self.atajo_siguiente_var = tk.StringVar(value=wpc.ATAJO_SIGUIENTE)
        self.atajo_negro_var = tk.StringVar(value=wpc.ATAJO_NEGRO)
        filas_atajos = [
            ("Siguiente wallpaper:", self.atajo_siguiente_var, atajos.POR_DEFECTO["siguiente"]),
            ("Negro:", self.atajo_negro_var, atajos.POR_DEFECTO["negro"]),
        ]
        for fila, (texto, var, defecto) in enumerate(filas_atajos):
            ctk.CTkLabel(frame, text=texto, font=self.fuente).grid(row=fila, column=0, sticky="w", pady=6)
            entrada = ctk.CTkEntry(frame, textvariable=var, width=220, height=32, corner_radius=8, font=self.fuente)
            entrada.grid(row=fila, column=1, sticky="w", pady=6, padx=10)
            # CTkEntry envuelve un Entry de Tk: el evento se engancha a ese
            # widget interno para que "break" evite que se escriba la tecla.
            entrada._entry.bind("<KeyPress>", lambda e, v=var: self.capturar_atajo(e, v))
            self._boton_secundario(frame, "Quitar", lambda v=var: v.set(""), ancho=90).grid(
                row=fila, column=2, pady=6, padx=(0, 6))
            self._boton_secundario(frame, "Por defecto", lambda v=var, d=defecto: v.set(d)).grid(
                row=fila, column=3, pady=6)

        self.atajos_ayuda = ctk.CTkLabel(
            frame,
            text="Haz clic en el campo y presiona la combinación (Ctrl, Alt, Shift o Win + una tecla).",
            font=self.fuente_pequena, text_color=COLOR_TEXTO_SECUNDARIO,
        )
        self.atajos_ayuda.grid(row=len(filas_atajos), column=0, columnspan=4, sticky="w", pady=(8, 0))

    def capturar_atajo(self, event, var):
        """Convierte la combinación presionada en el campo en texto de atajo."""
        if event.keysym == "Tab":
            return None  # dejar que Tab cambie de campo
        if event.keysym in ("Shift_L", "Shift_R", "Control_L", "Control_R",
                            "Alt_L", "Alt_R", "Win_L", "Win_R", "Super_L", "Super_R",
                            "Meta_L", "Meta_R", "Caps_Lock", "Num_Lock"):
            return "break"  # esperar a la tecla principal

        mods = atajos.modificadores_presionados(event.state)
        if event.keysym in ("BackSpace", "Escape") and not mods:
            var.set("")
            return "break"

        tecla = atajos.tecla_desde_evento(event.keysym, event.keycode)
        if tecla and mods:
            var.set(atajos.formatear(mods, tecla))
        else:
            self.atajos_ayuda.configure(
                text="Usa al menos Ctrl, Alt, Shift o Win junto con una letra, número, F1-F24 o flecha."
            )
        return "break"

    def aplicar_atajos(self):
        """(Re)registra los atajos globales. Devuelve {acción: error}."""
        try:
            return self.gestor_atajos.aplicar({
                "Siguiente wallpaper": (wpc.ATAJO_SIGUIENTE, self.accion_siguiente),
                "Negro": (wpc.ATAJO_NEGRO, self.poner_negro_en_segundo_plano),
            })
        except Exception as e:
            logger.exception("No se pudieron registrar los atajos de teclado")
            return {"Atajos": f"No se pudieron registrar los atajos: {e}"}

    def notificar(self, titulo, mensaje):
        """Muestra una notificación de la bandeja, si está disponible."""
        try:
            self.icon.notify(mensaje, titulo)
        except Exception as e:
            logger.warning(f"No se pudo mostrar la notificación: {e}")

    def save_config(self):
        selected_label = self.interval_combo.get()
        interval_val = next((opt["value"] for opt in wpc.OPCIONES_TIEMPO if opt["label"] == selected_label), 300)

        hora_dia = wpc.normalizar_hora(self.hora_dia_var.get(), "")
        hora_noche = wpc.normalizar_hora(self.hora_noche_var.get(), "")
        if self.horario_var.get():
            if not hora_dia or not hora_noche:
                messagebox.showerror("Error", "Escribe las horas de día y de noche como HH:MM, por ejemplo 07:00.")
                return
            if hora_dia == hora_noche:
                messagebox.showerror("Error", "La hora de día y la de noche no pueden ser iguales.")
                return

        data = {
            'intervalo': interval_val,
            'carpeta_portrait': self.portrait_var.get(),
            'carpeta_normales': self.landscape_var.get(),
            'horario_activo': self.horario_var.get(),
            'hora_dia': hora_dia or wpc.HORA_DIA,
            'hora_noche': hora_noche or wpc.HORA_NOCHE,
            'carpeta_portrait_noche': self.portrait_noche_var.get(),
            'carpeta_normales_noche': self.landscape_noche_var.get(),
            'atajo_siguiente': atajos.normalizar(self.atajo_siguiente_var.get()),
            'atajo_negro': atajos.normalizar(self.atajo_negro_var.get()),
        }
        
        try:
            wpc.guardar_configuracion(data)
            
            wpc.intervalo_actual = data['intervalo']
            wpc.CARPETA_IMAGENES_PORTRAIT = data['carpeta_portrait']
            wpc.CARPETA_IMAGENES_NORMALES = data['carpeta_normales']
            wpc.HORARIO_ACTIVO = data['horario_activo']
            wpc.HORA_DIA = data['hora_dia']
            wpc.HORA_NOCHE = data['hora_noche']
            wpc.CARPETA_IMAGENES_PORTRAIT_NOCHE = data['carpeta_portrait_noche']
            wpc.CARPETA_IMAGENES_NORMALES_NOCHE = data['carpeta_normales_noche']
            wpc.ATAJO_SIGUIENTE = data['atajo_siguiente']
            wpc.ATAJO_NEGRO = data['atajo_negro']
            wpc.trigger_event.set()

            errores_atajos = self.aplicar_atajos()
            if errores_atajos:
                messagebox.showwarning(
                    "Atajos de teclado",
                    "Algunos atajos no se pudieron activar:\n\n" + "\n".join(errores_atajos.values())
                )
            # Actualiza los atajos mostrados en el menú de la bandeja
            try:
                self.icon.update_menu()
            except Exception:
                pass

            try:
                sistema.configurar_inicio_automatico(self.autostart_var.get())
            except OSError as e:
                messagebox.showwarning("Aviso", f"No se pudo cambiar el inicio con Windows: {e}")
            
            messagebox.showinfo("Éxito", "Configuración guardada y aplicada.")
            self.hide_window()
        except Exception as e:
            logger.exception("No se pudo guardar la configuración")
            messagebox.showerror("Error", f"No se pudo guardar la configuración: {e}")

    def show_window(self):
        """Debe llamarse desde el hilo de Tkinter (usar run_on_ui_thread desde la bandeja)."""
        # Refresh the images right before showing the window
        self.refresh_previews()
        self.autostart_var.set(sistema.inicio_automatico_activo())
        self._cargar_horario_en_ui()
        self.atajo_siguiente_var.set(wpc.ATAJO_SIGUIENTE)
        self.atajo_negro_var.set(wpc.ATAJO_NEGRO)
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._iniciar_contador()

    def hide_window(self):
        self.root.withdraw()

    def _quit_ui(self):
        self.root.quit()
        self.root.destroy()

    def _refresh_if_visible(self):
        if self.root.winfo_viewable():
            self.root.after(1000, self.refresh_previews)

    def poner_negro_en_segundo_plano(self):
        """Pone el fondo negro sin bloquear la UI y luego refresca las previews."""
        def tarea():
            wpc.poner_negro()
            self.run_on_ui_thread(self._refresh_if_visible)
        threading.Thread(target=tarea, daemon=True, name="Negro").start()

    def on_black_button(self):
        self.poner_negro_en_segundo_plano()

    # ─── Callbacks de la bandeja (corren en el hilo de pystray) ─────────────

    def on_tray_settings(self, icon, item):
        self.run_on_ui_thread(self.show_window)

    def exit_app(self, icon, item):
        logger.info("Saliendo de la aplicación")
        try:
            self.gestor_atajos.detener()
        except Exception:
            logger.exception("Error dando de baja los atajos")
        icon.stop()
        self.run_on_ui_thread(self._quit_ui)

    def next_wallpaper(self, icon, item):
        self.accion_siguiente()

    def accion_siguiente(self):
        """Pasa al siguiente wallpaper (desde la bandeja o un atajo)."""
        wpc.trigger_event.set()
        # If the window is currently visible, update the previews automatically
        self.run_on_ui_thread(self._refresh_if_visible)

    def set_black(self, icon, item):
        self.poner_negro_en_segundo_plano()

    def tray_alternar_favorito(self, img_path):
        marcas.marcar_favorito(img_path, not marcas.es_favorito(img_path))
        self.run_on_ui_thread(self.marcas_cambiadas)

    def tray_excluir(self, img_path):
        self.run_on_ui_thread(self.excluir_en_segundo_plano, img_path)

    def _menu_wallpaper_actual(self):
        """Submenú dinámico: un elemento por monitor con Favorito / Excluir."""
        actuales = [
            (m, img) for m, img in list(wpc.current_wallpapers.items())
            if not wpc.es_imagen_negro(img)
        ]
        if not actuales:
            yield pystray.MenuItem("(sin wallpaper)", None, enabled=False)
            return

        def accion_fav(img):
            return lambda icon, item: self.tray_alternar_favorito(img)

        def marcado_fav(img):
            return lambda item: marcas.es_favorito(img)

        def accion_excluir(img):
            return lambda icon, item: self.tray_excluir(img)

        for i, (_, img) in enumerate(actuales):
            nombre = os.path.basename(img)
            if len(nombre) > 40:
                nombre = nombre[:37] + "..."
            etiqueta = f"Monitor {i + 1}: {nombre}" if len(actuales) > 1 else nombre
            yield pystray.MenuItem(etiqueta, pystray.Menu(
                pystray.MenuItem("Favorito", accion_fav(img), checked=marcado_fav(img)),
                pystray.MenuItem("Excluir (no volver a mostrar)", accion_excluir(img)),
            ))

    def _actualizar_menu_bandeja(self):
        # En Windows pystray arma el menú de antemano: hay que regenerarlo
        # cuando cambian los wallpapers para que el submenú muestre los actuales.
        icon = getattr(self, "icon", None)
        if icon is not None:
            try:
                icon.update_menu()
            except Exception:
                logger.exception("No se pudo actualizar el menú de la bandeja")

    def setup_tray(self):
        def con_atajo(texto, obtener_atajo):
            # pystray acepta un texto calculado: muestra el atajo actual al lado
            return lambda item: f"{texto}    ({obtener_atajo()})" if obtener_atajo() else texto

        menu = pystray.Menu(
            pystray.MenuItem(con_atajo("Siguiente Wallpaper", lambda: wpc.ATAJO_SIGUIENTE), self.next_wallpaper),
            pystray.MenuItem("Wallpaper actual", pystray.Menu(self._menu_wallpaper_actual)),
            pystray.MenuItem("Configuración", self.on_tray_settings),
            pystray.MenuItem("Acerca de", self.on_tray_acerca_de),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(con_atajo("Negro", lambda: wpc.ATAJO_NEGRO), self.set_black),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", self.exit_app)
        )
        
        icon_image = load_tray_icon()
        self.icon = pystray.Icon("WallpaperChanger", icon_image, "Wallpaper Changer", menu)
        wpc.al_cambiar_wallpapers.append(self._actualizar_menu_bandeja)
        
        threading.Thread(target=self.icon.run, daemon=True).start()

if __name__ == "__main__":
    wpc.configurar_logging()
    if not sistema.adquirir_instancia_unica():
        aviso = tk.Tk()
        aviso.withdraw()
        messagebox.showinfo(
            "Wallpaper Changer",
            "Wallpaper Changer ya se está ejecutando.\nBúscalo en la bandeja del sistema."
        )
        aviso.destroy()
        raise SystemExit(0)

    sistema.actualizar_ruta_inicio()
    # Tema moderno que sigue el modo claro u oscuro de Windows
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("green")
    root = ctk.CTk()
    app = WallpaperApp(root)
    root.mainloop()
    # Los hilos de wallpaper y bandeja son daemon; os._exit asegura que el
    # proceso no quede colgado por COM/pystray al cerrar.
    logging.shutdown()
    os._exit(0)
