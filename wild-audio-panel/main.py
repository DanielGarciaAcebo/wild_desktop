#!/usr/bin/env python3

import gi
import math
import struct
import sys
import subprocess
import threading
import cairo
import random
from pathlib import Path

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, GLib

from audio_controls import AudioControls


APP_DIR = Path(__file__).resolve().parent


def load_css():
    theme_dir = APP_DIR.parent / "wild-themes"
    if (theme_dir / "panel_theme.py").is_file():
        sys.path.insert(0, str(theme_dir))
        from panel_theme import PanelTheme

        PanelTheme(APP_DIR / "style.css")


class AudioGraph(Gtk.DrawingArea):

    def __init__(self):
        super().__init__()

        self.set_size_request(310, 300)

        self.rng = random.Random()

        self.values = [0.0] * 28
        self.peaks = [0.0] * 28

        self.bar_gains = [
            self.rng.uniform(0.12, 1.0)
            for _ in self.values
        ]

        self.change_in = [
            self.rng.randint(4, 10)
            for _ in self.values
        ]

        self.running = True
        self.proc = None

        self.latest_level = 0.0
        self.level_lock = threading.Lock()

        self.connect("style-updated", self.update_colors)
        self.update_colors(self)
        self.connect("draw", self.on_draw)
        self.connect("destroy", self.stop_audio)

        
        self.audio_thread = threading.Thread(target=self.audio_worker, daemon=True)
        self.audio_thread.start()

        # Pintado a ~60 FPS. 16 ms ≈ 60 frames por segundo.     
        GLib.timeout_add(16, self.render_frame)

    def push_value(self, raw_value):
        level = max(0.0, min(1.0, raw_value))

        for i in range(len(self.values)):
            # Cada barra cambia su objetivo en un momento distinto.
            self.change_in[i] -= 1

            if self.change_in[i] <= 0:
                self.bar_gains[i] = self.rng.uniform(0.12, 1.0)
                self.change_in[i] = self.rng.randint(4, 10)

            # Sin sonido, el objetivo siempre es cero.
            target = level * self.bar_gains[i]

            # Subida rápida y bajada suave.
            speed = 0.50 if target > self.values[i] else 0.18
            self.values[i] += (target - self.values[i]) * speed

            if self.values[i] < 0.001:
                self.values[i] = 0.0

            # El pequeño pico cae más despacio que la barra.
            self.peaks[i] = max(
                self.values[i],
                self.peaks[i] - 0.012,
            )

        self.queue_draw()

    def render_frame(self):
        """
        Pinta la gráfica a ritmo fijo usando el último nivel real leído.
        """

        if not self.running:
            return False

        with self.level_lock:
            level = self.latest_level

        self.push_value(level)
        return True

    def audio_worker(self):
        cmd = [
            "parec",
            "--raw",
            "--format=s16le",
            "--rate=48000",
            "--channels=2",
            "--latency-msec=40",
            "-d", "@DEFAULT_MONITOR@",
        ]

        proc = None

        try:
            # Los errores de parec aparecen en la terminal.
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
            )
            self.proc = proc

            while self.running:
                data = proc.stdout.read(2048)

                if not data:
                    break

                usable = len(data) - len(data) % 2

                if not usable:
                    continue

                samples = struct.unpack(
                    "<" + "h" * (usable // 2),
                    data[:usable],
                )

                rms = math.sqrt(
                    sum(sample * sample for sample in samples)
                    / len(samples)
                )

                # Escala visual:
                # debajo de -55 dB se considera silencio;
                # a partir de -10 dB alcanza el máximo.
                db = 20.0 * math.log10(
                    max(rms / 32768.0, 1e-9)
                )
                level = max(
                    0.0,
                    min(1.0, (db + 55.0) / 45.0),
                )

                with self.level_lock:
                    self.latest_level = level

        except OSError as error:
            print(f"No se pudo leer el audio: {error}")

        finally:
            with self.level_lock:
                self.latest_level = 0.0

            if proc is not None:
                if proc.poll() is None:
                    proc.terminate()

                try:
                    proc.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

                proc.stdout.close()

    def stop_audio(self, *args):
        """
        Para parec cuando se destruye la gráfica.
        """

        self.running = False

        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

        return False

    def rounded_rect(self, cr, x, y, width, height, radius):
        """
        Dibuja un rectángulo con esquinas redondeadas.
        Cairo no trae esto directo en GTK3, así que lo hacemos a mano.
        """

        radius = min(radius, width / 2, height / 2)

        cr.new_sub_path()
        cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
        cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
        cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
        cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
        cr.close_path()


    def update_colors(self, widget):
        # Consultar GTK solo al cambiar el estilo, no en cada fotograma.
        context = widget.get_style_context()
        foreground = context.get_color(Gtk.StateFlags.NORMAL)
        self.colors = {}
        for name in ("borde", "base", "malva", "rosa", "texto", "salvia"):
            found, color = context.lookup_color(name)
            if not found and name in ("borde", "base"):
                found, color = context.lookup_color("theme_bg_color")
            if not found:
                color = foreground
            self.colors[name] = (color.red, color.green, color.blue)

    def on_draw(self, widget, cr):
        width = self.get_allocated_width()
        height = self.get_allocated_height()

        if width < 60 or height < 60:
            return False

        x, y = 14, 14
        w, h = width - 28, height - 28

        # Fondo exterior.
        cr.set_source_rgba(*self.colors["borde"], 0.95)
        self.rounded_rect(cr, 0, 0, width, height, 18)
        cr.fill()

        # Fondo interior.
        cr.set_source_rgba(*self.colors["base"], 0.90)
        self.rounded_rect(cr, x, y, w, h, 14)
        cr.fill()

        cr.save()
        self.rounded_rect(cr, x, y, w, h, 14)
        cr.clip()

        # Cuadrícula discreta.
        cr.set_line_width(1)
        cr.set_source_rgba(*self.colors["texto"], 0.07)

        for i in range(1, 4):
            grid_y = y + h * i / 4
            cr.move_to(x + 12, grid_y)
            cr.line_to(x + w - 12, grid_y)

        cr.stroke()

        bottom = y + h - 12
        available_h = h - 24

        # Repartir el espacio entre todas las barras.
        slot = (w - 24) / len(self.values)
        gap = min(4.0, slot * 0.35)
        bar_w = slot - gap

        # Los colores de las barras siguen el tema activo.
        gradient = cairo.LinearGradient(
            0, bottom,
            0, bottom - available_h,
        )
        gradient.add_color_stop_rgb(0.0, *self.colors["malva"])
        gradient.add_color_stop_rgb(0.55, *self.colors["rosa"])
        gradient.add_color_stop_rgb(1.0, *self.colors["texto"])

        for i, value in enumerate(self.values):
            bar_x = x + 12 + i * slot + gap / 2
            bar_h = max(2.0, value * available_h)
            bar_y = bottom - bar_h

            # Halo alrededor de cada barra.
            cr.set_source_rgba(*self.colors["malva"], 0.12 * value)
            self.rounded_rect(
                cr,
                bar_x - 2,
                bar_y - 2,
                bar_w + 4,
                bar_h + 4,
                5,
            )
            cr.fill()

            # Barra principal.
            cr.set_source(gradient)
            self.rounded_rect(
                cr,
                bar_x,
                bar_y,
                bar_w,
                bar_h,
                bar_w / 2,
            )
            cr.fill()

            # Pico individual.
            if self.peaks[i] > 0.01:
                peak_y = (
                    bottom
                    - max(2.0, self.peaks[i] * available_h)
                    - 3
                )

                cr.set_source_rgba(*self.colors["salvia"], 0.85)
                cr.rectangle(
                    bar_x, peak_y, bar_w, 2
                )
                cr.fill()

        cr.restore()

        # Borde.
        cr.set_line_width(1)
        cr.set_source_rgba(*self.colors["malva"], 0.30)
        self.rounded_rect(cr, x, y, w, h, 14)
        cr.stroke()

        return False


class WildAudioPanel(Gtk.Window):
    def __init__(self):
        super().__init__(title="Wild Audio Panel")

        self.set_default_size(1100, 820)
        self.set_resizable(True)
        self.set_decorated(False)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        root.get_style_context().add_class("panel")
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_start(20)
        root.set_margin_end(20)

        self.add(root)

        # Layout general:
        # izquierda = gráfica + pestañas
        # derecha = fuentes
        layout = Gtk.Grid()
        layout.set_column_spacing(16)
        layout.set_row_spacing(16)
        root.pack_start(layout, True, True, 0)

        left_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        left_col.get_style_context().add_class("left-column")

        right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        right_col.get_style_context().add_class("right-column")

        layout.attach(left_col, 0, 0, 1, 1)
        layout.attach(right_col, 1, 0, 1, 1)

        # IZQUIERDA ARRIBA: gráfica
        graph_card = self.make_card("Gráfica")
        self.graph = AudioGraph()
        graph_card.pack_start(self.graph, True, True, 0)
        left_col.pack_start(graph_card, False, False, 0)

        # IZQUIERDA ABAJO: pestañas
        tabs_card = self.make_card("Paneles")

        notebook = Gtk.Notebook()
        notebook.get_style_context().add_class("tabs")

        self.audio_controls = AudioControls(
            on_output_changed=self.restart_audio_graph
        )

        output_page = self.audio_controls.output_page
        input_page = self.audio_controls.input_page
        advanced_page = self.audio_controls.advanced_page

        notebook.append_page(output_page, Gtk.Label(label="Salida"))
        notebook.append_page(input_page, Gtk.Label(label="Entrada"))
        notebook.append_page(advanced_page, Gtk.Label(label="Avanzado"))

        tabs_card.pack_start(notebook, True, True, 0)
        left_col.pack_start(tabs_card, True, True, 0)

        # DERECHA: fuentes
        sources_card = self.make_card("Fuentes")
        sources_card.pack_start(
            self.audio_controls.sources_page, True, True, 0
        )
        right_col.pack_start(sources_card, True, True, 0)

        self.connect("destroy", lambda *_: self.audio_controls.close())
        self.audio_controls.start()

    def restart_audio_graph(self):
        container = self.graph.get_parent()
        if container is None:
            return

        self.graph.destroy()
        self.graph = AudioGraph()
        container.pack_start(self.graph, True, True, 0)
        self.graph.show()

    def make_card(self, title_text):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.get_style_context().add_class("card")

        title = Gtk.Label(label=title_text)
        title.get_style_context().add_class("section-title")
        card.pack_start(title, False, False, 0)

        return card


if __name__ == "__main__":
    load_css()

    win = WildAudioPanel()
    win.connect("destroy", Gtk.main_quit)
    win.show_all()

    Gtk.main()
