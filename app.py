import os
import sys
import json
import queue
import logging
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pystray
from PIL import Image, ImageDraw, ImageTk
import mywallpaperchanger as wpc
import sistema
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

class WallpaperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wallpaper Changer Settings")
        
        # Ventana más grande para que quepan las previews y el botón Guardar
        self.root.geometry("720x800")
        self.root.minsize(720, 800)
        self.root.resizable(False, False)
        
        # Intercept the 'X' button to hide instead of close
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)

        # Icono de la ventana (Windows; iconbitmap necesita un .ico)
        try:
            self.root.iconbitmap(resource_path(os.path.join("assets", "icon.ico")))
        except Exception as e:
            logger.warning("No se pudo aplicar el icono de la ventana: %s", e)
        
        # Prevent garbage collection of images
        self.preview_images = []

        # Tkinter no es thread-safe: los callbacks de pystray corren en otro
        # hilo, así que encolan funciones aquí y el hilo de Tk las ejecuta.
        self._ui_queue: "queue.Queue" = queue.Queue()
        self.root.after(UI_QUEUE_POLL_MS, self._process_ui_queue)

        # Cargar la configuración antes de armar la UI, para que los campos
        # muestren lo guardado y no los valores por defecto.
        wpc.cargar_configuracion()

        self.apply_theme()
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

    def apply_theme(self):
        """Applies a sleek dark mode theme suitable for high-performance setups."""
        self.root.configure(bg="#1e1e1e")
        style = ttk.Style()
        
        # 'clam' theme allows for more comprehensive color customization on Windows
        style.theme_use('clam') 
        
        # Base colors
        bg_color = "#1e1e1e"
        fg_color = "#e0e0e0"
        accent_color = "#4CAF50"
        accent_hover = "#45a049"
        input_bg = "#2d2d2d"

        style.configure(".", background=bg_color, foreground=fg_color, font=("Segoe UI", 10))
        style.configure("TFrame", background=bg_color)
        style.configure("TLabelframe", background=bg_color, foreground=fg_color, bordercolor="#555555")
        style.configure("TLabelframe.Label", background=bg_color, foreground=accent_color, font=("Segoe UI", 10, "bold"))
        style.configure("TLabel", background=bg_color, foreground=fg_color)
        
        # Standard Button
        style.configure("TButton", background="#333333", foreground=fg_color, borderwidth=1, bordercolor="#555555", focuscolor="none")
        style.map("TButton", background=[('active', '#444444')])
        
        # Accent Button (Save Button)
        style.configure("Accent.TButton", background=accent_color, foreground="white", borderwidth=0, font=("Segoe UI", 10, "bold"))
        style.map("Accent.TButton", background=[('active', accent_hover)])
        
        # Inputs & Combobox
        style.configure("TEntry", fieldbackground=input_bg, foreground="white", borderwidth=1)
        style.configure("TCombobox", fieldbackground=input_bg, background="#333333", foreground="white", arrowcolor="white")

    def setup_ui(self):
        main_frame = ttk.Frame(self.root, padding="20")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- Settings Section ---
        settings_frame = ttk.LabelFrame(main_frame, text="Configuración de Directorios", padding="15")
        settings_frame.pack(fill=tk.X, pady=(0, 15))

        ttk.Label(settings_frame, text="Intervalo de tiempo:").grid(row=0, column=0, sticky=tk.W, pady=8)
        self.interval_combo = ttk.Combobox(
            settings_frame, 
            values=[opt["label"] for opt in wpc.OPCIONES_TIEMPO], 
            state="readonly",
            width=15
        )
        self.interval_combo.grid(row=0, column=1, sticky=tk.W, pady=8, padx=10)
        
        current_label = next((opt["label"] for opt in wpc.OPCIONES_TIEMPO if opt["value"] == wpc.intervalo_actual), "5 minutos")
        self.interval_combo.set(current_label)

        ttk.Button(settings_frame, text="Negro", command=self.on_black_button, width=10).grid(row=0, column=2, pady=8, padx=10)

        ttk.Label(settings_frame, text="Carpeta Portrait:").grid(row=1, column=0, sticky=tk.W, pady=8)
        self.portrait_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_PORTRAIT)
        ttk.Entry(settings_frame, textvariable=self.portrait_var).grid(row=1, column=1, sticky=tk.EW, pady=8, padx=10)
        ttk.Button(settings_frame, text="Examinar", command=lambda: self.browse_folder(self.portrait_var)).grid(row=1, column=2, pady=8)

        ttk.Label(settings_frame, text="Carpeta Landscape:").grid(row=2, column=0, sticky=tk.W, pady=8)
        self.landscape_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_NORMALES)
        ttk.Entry(settings_frame, textvariable=self.landscape_var).grid(row=2, column=1, sticky=tk.EW, pady=8, padx=10)
        ttk.Button(settings_frame, text="Examinar", command=lambda: self.browse_folder(self.landscape_var)).grid(row=2, column=2, pady=8)
        
        self.autostart_var = tk.BooleanVar(value=sistema.inicio_automatico_activo())
        ttk.Checkbutton(
            settings_frame,
            text="Iniciar con Windows",
            variable=self.autostart_var
        ).grid(row=3, column=0, columnspan=3, sticky=tk.W, pady=(8, 0))

        settings_frame.columnconfigure(1, weight=1)

        # --- Atajos de teclado ---
        atajos_frame = ttk.LabelFrame(main_frame, text="Atajos de teclado", padding="15")
        atajos_frame.pack(fill=tk.X, pady=(0, 15))

        self.atajo_siguiente_var = tk.StringVar(value=wpc.ATAJO_SIGUIENTE)
        self.atajo_negro_var = tk.StringVar(value=wpc.ATAJO_NEGRO)
        filas_atajos = [
            ("Siguiente wallpaper:", self.atajo_siguiente_var, atajos.POR_DEFECTO["siguiente"]),
            ("Negro:", self.atajo_negro_var, atajos.POR_DEFECTO["negro"]),
        ]
        for fila, (texto, var, defecto) in enumerate(filas_atajos):
            ttk.Label(atajos_frame, text=texto).grid(row=fila, column=0, sticky=tk.W, pady=6)
            entrada = ttk.Entry(atajos_frame, textvariable=var, width=24)
            entrada.grid(row=fila, column=1, sticky=tk.W, pady=6, padx=10)
            entrada.bind("<KeyPress>", lambda e, v=var: self.capturar_atajo(e, v))
            ttk.Button(atajos_frame, text="Quitar", width=8,
                       command=lambda v=var: v.set("")).grid(row=fila, column=2, pady=6, padx=(0, 6))
            ttk.Button(atajos_frame, text="Por defecto", width=11,
                       command=lambda v=var, d=defecto: v.set(d)).grid(row=fila, column=3, pady=6)

        self.atajos_ayuda = ttk.Label(
            atajos_frame,
            text="Haz clic en el campo y presiona la combinación (Ctrl, Alt, Shift o Win + una tecla).",
            font=("Segoe UI", 8),
        )
        self.atajos_ayuda.grid(row=len(filas_atajos), column=0, columnspan=4, sticky=tk.W, pady=(4, 0))

        # --- Save Button ---
        # Se empaqueta antes que las previews y abajo, para que siempre se vea.
        ttk.Button(main_frame, text="Guardar Configuración", style="Accent.TButton", command=self.save_config, width=25).pack(side=tk.BOTTOM, pady=(5, 0))

        # --- Preview Section ---
        self.preview_frame = ttk.LabelFrame(main_frame, text="Wallpapers Actuales", padding="15")
        self.preview_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))

        # Canvas + barra de desplazamiento horizontal para poder ver todas
        # las previews aunque haya más monitores de los que caben.
        self.preview_canvas = tk.Canvas(self.preview_frame, bg="#1e1e1e", highlightthickness=0)
        preview_scrollbar = ttk.Scrollbar(
            self.preview_frame, orient=tk.HORIZONTAL, command=self.preview_canvas.xview
        )
        self.preview_canvas.configure(xscrollcommand=preview_scrollbar.set)
        preview_scrollbar.pack(side=tk.BOTTOM, fill=tk.X)
        self.preview_canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        # Frame con las previews, dentro del canvas
        self.preview_container = ttk.Frame(self.preview_canvas)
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

    def browse_folder(self, string_var):
        folder = filedialog.askdirectory()
        if folder:
            string_var.set(os.path.normpath(folder))

    def refresh_previews(self):
        """Loads and scales the currently active wallpapers into the UI."""
        # Clear existing widgets in the preview container
        for widget in self.preview_container.winfo_children():
            widget.destroy()
            
        self.preview_images.clear() # Clear references

        if not wpc.current_wallpapers:
            ttk.Label(self.preview_container, text="Aún no se han cargado wallpapers...").pack(pady=20)
            return

        col = 0
        # Copia: el hilo de wallpaper puede modificar el dict mientras iteramos
        for monitor_id, img_path in list(wpc.current_wallpapers.items()):
            if os.path.exists(img_path):
                try:
                    # Open and resize image
                    img = Image.open(img_path)
                    # Use thumbnail to preserve aspect ratio
                    img.thumbnail((220, 150), Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(img)
                    self.preview_images.append(photo)
                    
                    # Image Label
                    lbl_img = ttk.Label(self.preview_container, image=photo)
                    lbl_img.grid(row=0, column=col, padx=15, pady=5)
                    
                    # Monitor Name Label (Extract a cleaner string for the UI)
                    clean_name = f"Monitor {col + 1}"
                    if '#' in monitor_id:
                        parts = monitor_id.split('#')
                        if len(parts) > 1:
                            clean_name = f"Monitor {col + 1} ({parts[1][:8]}...)"
                            
                    ttk.Label(self.preview_container, text=clean_name, font=("Segoe UI", 8)).grid(row=1, column=col, padx=15)
                    
                    col += 1
                except Exception as e:
                    logger.warning(f"Error cargando preview de {img_path}: {e}")

    # ─── Atajos de teclado ──────────────────────────────────────────────────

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
        
        data = {
            'intervalo': interval_val,
            'carpeta_portrait': self.portrait_var.get(),
            'carpeta_normales': self.landscape_var.get(),
            'atajo_siguiente': atajos.normalizar(self.atajo_siguiente_var.get()),
            'atajo_negro': atajos.normalizar(self.atajo_negro_var.get()),
        }
        
        try:
            wpc.guardar_configuracion(data)
            
            wpc.intervalo_actual = data['intervalo']
            wpc.CARPETA_IMAGENES_PORTRAIT = data['carpeta_portrait']
            wpc.CARPETA_IMAGENES_NORMALES = data['carpeta_normales']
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
        self.atajo_siguiente_var.set(wpc.ATAJO_SIGUIENTE)
        self.atajo_negro_var.set(wpc.ATAJO_NEGRO)
        self.root.deiconify()
        self.root.lift()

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

    def setup_tray(self):
        def con_atajo(texto, obtener_atajo):
            # pystray acepta un texto calculado: muestra el atajo actual al lado
            return lambda item: f"{texto}    ({obtener_atajo()})" if obtener_atajo() else texto

        menu = pystray.Menu(
            pystray.MenuItem(con_atajo("Siguiente Wallpaper", lambda: wpc.ATAJO_SIGUIENTE), self.next_wallpaper),
            pystray.MenuItem("Configuración", self.on_tray_settings),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(con_atajo("Negro", lambda: wpc.ATAJO_NEGRO), self.set_black),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", self.exit_app)
        )
        
        icon_image = load_tray_icon()
        self.icon = pystray.Icon("WallpaperChanger", icon_image, "Wallpaper Changer", menu)
        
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
    root = tk.Tk()
    app = WallpaperApp(root)
    root.mainloop()
    # Los hilos de wallpaper y bandeja son daemon; os._exit asegura que el
    # proceso no quede colgado por COM/pystray al cerrar.
    logging.shutdown()
    os._exit(0)
