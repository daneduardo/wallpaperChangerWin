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
        self.root.geometry("720x840")
        self.root.minsize(720, 840)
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

        # La configuración se carga antes de armar la ventana, para que
        # los campos muestren lo guardado y no los valores por defecto.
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
        style.map("TCombobox", foreground=[('disabled', '#888888')], arrowcolor=[('disabled', '#666666')])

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

        # --- Horario día / noche ---
        self.setup_horario_ui(main_frame)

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

    def setup_horario_ui(self, parent):
        """Opción para usar carpetas distintas de día y de noche."""
        frame = ttk.LabelFrame(parent, text="Wallpapers de día y de noche", padding="15")
        frame.pack(fill=tk.X, pady=(0, 15))

        self.horario_var = tk.BooleanVar(value=wpc.HORARIO_ACTIVO)
        ttk.Checkbutton(
            frame,
            text="Usar carpetas distintas de noche",
            variable=self.horario_var,
            command=self._actualizar_estado_horario,
        ).grid(row=0, column=0, columnspan=3, sticky=tk.W)

        horas_frame = ttk.Frame(frame)
        horas_frame.grid(row=1, column=0, columnspan=3, sticky=tk.W, pady=(8, 0))
        opciones_hora = [f"{h:02d}:{m:02d}" for h in range(24) for m in (0, 30)]

        ttk.Label(horas_frame, text="Día desde:").pack(side=tk.LEFT)
        self.hora_dia_var = tk.StringVar(value=wpc.HORA_DIA)
        self.hora_dia_combo = ttk.Combobox(horas_frame, textvariable=self.hora_dia_var, values=opciones_hora, width=7)
        self.hora_dia_combo.pack(side=tk.LEFT, padx=(8, 20))

        ttk.Label(horas_frame, text="Noche desde:").pack(side=tk.LEFT)
        self.hora_noche_var = tk.StringVar(value=wpc.HORA_NOCHE)
        self.hora_noche_combo = ttk.Combobox(horas_frame, textvariable=self.hora_noche_var, values=opciones_hora, width=7)
        self.hora_noche_combo.pack(side=tk.LEFT, padx=8)

        self._horario_widgets = [self.hora_dia_combo, self.hora_noche_combo]

        ttk.Label(frame, text="Portrait de noche:").grid(row=2, column=0, sticky=tk.W, pady=(8, 0))
        self.portrait_noche_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_PORTRAIT_NOCHE)
        entry = ttk.Entry(frame, textvariable=self.portrait_noche_var)
        entry.grid(row=2, column=1, sticky=tk.EW, pady=(8, 0), padx=10)
        boton = ttk.Button(frame, text="Examinar", command=lambda: self.browse_folder(self.portrait_noche_var))
        boton.grid(row=2, column=2, pady=(8, 0))
        self._horario_widgets += [entry, boton]

        ttk.Label(frame, text="Landscape de noche:").grid(row=3, column=0, sticky=tk.W, pady=(8, 0))
        self.landscape_noche_var = tk.StringVar(value=wpc.CARPETA_IMAGENES_NORMALES_NOCHE)
        entry = ttk.Entry(frame, textvariable=self.landscape_noche_var)
        entry.grid(row=3, column=1, sticky=tk.EW, pady=(8, 0), padx=10)
        boton = ttk.Button(frame, text="Examinar", command=lambda: self.browse_folder(self.landscape_noche_var))
        boton.grid(row=3, column=2, pady=(8, 0))
        self._horario_widgets += [entry, boton]

        frame.columnconfigure(1, weight=1)
        self._actualizar_estado_horario()

    def _actualizar_estado_horario(self):
        """Habilita los campos de horario solo si la opción está marcada."""
        activo = self.horario_var.get()
        for widget in self._horario_widgets:
            if isinstance(widget, ttk.Combobox):
                widget.configure(state="normal" if activo else "disabled")
            else:
                widget.state(["!disabled"] if activo else ["disabled"])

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
            wpc.trigger_event.set()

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
        icon.stop()
        self.run_on_ui_thread(self._quit_ui)

    def next_wallpaper(self, icon, item):
        wpc.trigger_event.set()
        # If the window is currently visible, update the previews automatically
        self.run_on_ui_thread(self._refresh_if_visible)

    def set_black(self, icon, item):
        self.poner_negro_en_segundo_plano()

    def setup_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("Siguiente Wallpaper", self.next_wallpaper),
            pystray.MenuItem("Configuración", self.on_tray_settings),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Negro", self.set_black),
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
