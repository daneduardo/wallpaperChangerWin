import os
import json
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pystray
from PIL import Image, ImageDraw, ImageTk
import mywallpaperchanger as wpc
import sistema

CONFIG_FILE = "wallpaper_config.json"

def create_icon_image(width, height, color1, color2):
    """Generates a simple icon for the system tray."""
    image = Image.new('RGB', (width, height), color1)
    dc = ImageDraw.Draw(image)
    dc.rectangle((width // 2, 0, width, height // 2), fill=color2)
    dc.rectangle((0, height // 2, width // 2, height), fill=color2)
    return image

class WallpaperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Wallpaper Changer Settings")
        
        # Expanded window size to accommodate image previews
        self.root.geometry("650x540")
        self.root.resizable(False, False)
        
        # Intercept the 'X' button to hide instead of close
        self.root.protocol("WM_DELETE_WINDOW", self.hide_window)
        
        # Prevent garbage collection of images
        self.preview_images = []

        self.apply_theme()
        self.setup_ui()
        
        # Start the UI hidden
        self.root.withdraw()
        
        # Thread 2: Start wallpaper worker daemon
        wpc.cargar_configuracion()
        self.wallpaper_thread = threading.Thread(target=wpc.bucle_wallpaper, daemon=True)
        self.wallpaper_thread.start()

        # Thread 1: Setup and start Tray Icon
        self.setup_tray()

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

        # --- Preview Section ---
        self.preview_frame = ttk.LabelFrame(main_frame, text="Wallpapers Actuales", padding="15")
        self.preview_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 15))
        
        # Center the previews inside the LabelFrame
        self.preview_container = ttk.Frame(self.preview_frame)
        self.preview_container.pack(expand=True)

        # --- Save Button ---
        ttk.Button(main_frame, text="Guardar Configuración", style="Accent.TButton", command=self.save_config, width=25).pack(pady=(5, 0))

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
        for monitor_id, img_path in wpc.current_wallpapers.items():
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
                    print(f"Error cargando preview de {img_path}: {e}")

    def save_config(self):
        selected_label = self.interval_combo.get()
        interval_val = next((opt["value"] for opt in wpc.OPCIONES_TIEMPO if opt["label"] == selected_label), 300)
        
        data = {
            'intervalo': interval_val,
            'carpeta_portrait': self.portrait_var.get(),
            'carpeta_normales': self.landscape_var.get()
        }
        
        try:
            with open(CONFIG_FILE, 'w') as f:
                json.dump(data, f, indent=4)
            
            wpc.intervalo_actual = data['intervalo']
            wpc.CARPETA_IMAGENES_PORTRAIT = data['carpeta_portrait']
            wpc.CARPETA_IMAGENES_NORMALES = data['carpeta_normales']
            wpc.trigger_event.set()

            try:
                sistema.configurar_inicio_automatico(self.autostart_var.get())
            except OSError as e:
                messagebox.showwarning("Aviso", f"No se pudo cambiar el inicio con Windows: {e}")
            
            messagebox.showinfo("Éxito", "Configuración guardada y aplicada.")
            self.hide_window()
        except Exception as e:
            messagebox.showerror("Error", f"No se pudo guardar la configuración: {e}")

    def show_window(self):
        # Refresh the images right before showing the window
        self.refresh_previews()
        self.autostart_var.set(sistema.inicio_automatico_activo())
        self.root.after(0, self.root.deiconify)
        self.root.after(0, self.root.lift)

    def hide_window(self):
        self.root.withdraw()

    def exit_app(self, icon, item):
        icon.stop()
        self.root.quit()
        os._exit(0)

    def next_wallpaper(self, icon, item):
        wpc.trigger_event.set()
        # If the window is currently visible, update the previews automatically
        if self.root.winfo_viewable():
            self.root.after(1000, self.refresh_previews)

    def setup_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("Siguiente Wallpaper", self.next_wallpaper),
            pystray.MenuItem("Configuración", lambda icon, item: self.show_window()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Salir", self.exit_app)
        )
        
        icon_image = create_icon_image(64, 64, '#1e1e1e', '#4CAF50')
        self.icon = pystray.Icon("WallpaperChanger", icon_image, "Wallpaper Changer", menu)
        
        threading.Thread(target=self.icon.run, daemon=True).start()

if __name__ == "__main__":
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