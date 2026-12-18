"""Controles GTK3 del panel. Todo este módulo se ejecuta en el hilo de GTK."""

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango

from audio_backend import AudioBackend


def text_label(text="", css_class=None):
    label = Gtk.Label(label=text)
    label.set_xalign(0)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if css_class:
        label.get_style_context().add_class(css_class)
    return label


def output_check(text):
    """Conservar toda la fila pulsable y separar el texto del indicador."""
    button = Gtk.CheckButton()
    label = text_label(text)
    label.set_margin_start(8)
    label.set_max_width_chars(30)
    button.add(label)
    return button


def compact_combo():
    combo = Gtk.ComboBoxText()
    combo.set_hexpand(True)
    for cell in combo.get_cells():
        cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        cell.set_property("width-chars", 22)
    return combo


def tab_scroller():
    """La pestaña puede encogerse sin reducir la gráfica ni cortar controles."""
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_min_content_height(220)
    scroll.set_max_content_height(360)
    scroll.set_propagate_natural_height(True)
    return scroll


class VolumeControls(Gtk.Box):
    """Una fuente o dispositivo: volumen deseado separado del estado leído."""

    def __init__(self, backend, kind, item, show_heading=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.backend = backend
        self.kind = kind
        self.item = dict(item)
        self.closed = False
        self.dragging = False
        self.updating = False
        self.volume_timer = None
        self.desired_volume = None
        self.desired_mute = None
        self.shown_mute = bool(item["muted"])
        self.show_heading = show_heading

        if show_heading:
            self.get_style_context().add_class("source-row")
            self.name_label = text_label(css_class="source-name")
            self.name_label.set_line_wrap(False)
            self.name_label.set_ellipsize(Pango.EllipsizeMode.END)
            self.name_label.set_max_width_chars(40)
            self.pack_start(self.name_label, False, False, 0)

            self.media_label = text_label(css_class="source-media")
            self.media_label.set_line_wrap(False)
            self.media_label.set_ellipsize(Pango.EllipsizeMode.END)
            self.media_label.set_max_width_chars(48)
            self.media_label.set_no_show_all(True)
            self.pack_start(self.media_label, False, False, 0)

        self.slider = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, 0, 150, 1
        )
        self.slider.set_draw_value(True)
        self.slider.set_digits(0)
        self.slider.connect("format-value", lambda _scale, value: f"{value:.0f} %")
        self.slider.connect("value-changed", self._volume_changed)
        self.slider.connect("button-press-event", self._drag_started)
        self.slider.connect("button-release-event", self._drag_finished)
        self.slider.connect("grab-broken-event", self._drag_finished)
        self.slider.connect("focus-out-event", self._drag_finished)
        self.pack_start(self.slider, False, False, 0)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.mute_button = Gtk.Button()
        self.mute_button.connect("clicked", self._mute_clicked)
        actions.pack_start(self.mute_button, False, False, 0)
        self.pending_label = text_label("Aplicando…")
        self.pending_label.set_no_show_all(True)
        actions.pack_start(self.pending_label, True, True, 0)
        self.pack_start(actions, False, False, 0)
        self.connect("destroy", lambda *_args: self.close())
        self.update(item)

    def update(self, item):
        if self.closed:
            return
        self.item = dict(item)
        if self.show_heading:
            self.name_label.set_text(item["name"])
            self.name_label.set_tooltip_text(item["name"])
            media = item.get("media", "")
            self.media_label.set_text(media)
            self.media_label.set_tooltip_text(media or None)
            self.media_label.set_visible(bool(media))

        # Una lectura del servidor no desplaza el control durante la edición.
        if (not self.dragging and self.volume_timer is None
                and not self.backend.pending(self.kind, item, "volume")):
            self.desired_volume = None
            self.updating = True
            try:
                self.slider.set_value(item["volume"])
            finally:
                self.updating = False

        if not self.backend.pending(self.kind, item, "mute"):
            self.desired_mute = None
            self.shown_mute = bool(item["muted"])
        self._paint_mute()
        self.show_pending()

    def _drag_started(self, _widget, event):
        if not self.closed and event.button == 1:
            self.dragging = True
        return False

    def _drag_finished(self, *_args):
        if self.closed:
            return False
        was_dragging = self.dragging
        self.dragging = False
        if was_dragging and self.desired_volume is not None:
            self._cancel_timer()
            self._send_volume()
        return False

    def _volume_changed(self, scale):
        if self.closed or self.updating:
            return
        self.desired_volume = max(0, min(150, round(scale.get_value())))
        self.backend.invalidate()
        self._cancel_timer()
        self.volume_timer = GLib.timeout_add(90, self._send_volume)
        self.show_pending()

    def _cancel_timer(self):
        if self.volume_timer is not None:
            GLib.source_remove(self.volume_timer)
            self.volume_timer = None

    def _send_volume(self):
        self.volume_timer = None
        if not self.closed and self.desired_volume is not None:
            self.backend.set_volume(self.kind, self.item, self.desired_volume)
            self.show_pending()
        return False

    def flush_volume(self):
        # Antes de cambiar de ruta, enviar la última edición al master actual.
        if not self.closed and self.volume_timer is not None:
            self._cancel_timer()
            self._send_volume()

    def _mute_clicked(self, _button):
        if self.closed:
            return
        # Alternar el estado mostrado permite hacer varios clics seguidos.
        self.desired_mute = not self.shown_mute
        self.shown_mute = self.desired_mute
        self._paint_mute()
        self.backend.set_mute(self.kind, self.item, self.desired_mute)
        self.show_pending()

    def _paint_mute(self):
        self.mute_button.set_label(
            "Activar sonido" if self.shown_mute else "Silenciar"
        )
        context = self.get_style_context()
        if self.shown_mute:
            context.add_class("muted")
        else:
            context.remove_class("muted")

    def show_pending(self):
        if not self.closed:
            pending = (
                self.volume_timer is not None
                or self.backend.pending(self.kind, self.item, "volume")
                or self.backend.pending(self.kind, self.item, "mute")
            )
            self.pending_label.set_visible(pending)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._cancel_timer()
        self.backend.cancel(self.kind, self.item)


class OutputPage(Gtk.Box):
    """Elegir una o varias salidas sin perder cambios al refrescar el audio."""

    def __init__(self, backend):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.backend = backend
        self.closed = False
        self.updating = False
        self.initialized = False
        self.dirty = False
        self.awaiting_confirmation = False
        self.selected_names = set()
        self.server_selection = set()
        self.devices = {}
        self.device_labels = {}
        self.checks = {}
        self.check_labels = {}
        self.controls = None

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.content.get_style_context().add_class("tab-page")
        self.scroll = tab_scroller()
        self.scroll.add(self.content)
        self.pack_start(self.scroll, True, True, 0)

        self.content.pack_start(text_label("Reproducir en"), False, False, 0)
        self.choices_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.content.pack_start(self.choices_box, False, False, 0)
        self.empty = text_label("Buscando salidas…")
        self.empty.set_no_show_all(True)
        self.content.pack_start(self.empty, False, False, 0)

        self.move_existing = output_check("Mover aplicaciones abiertas")
        self.move_existing.set_active(True)
        self.content.pack_start(self.move_existing, False, False, 0)
        self.apply_button = Gtk.Button(label="Aplicar salidas")
        self.apply_button.connect("clicked", self._apply)
        self.apply_button.set_sensitive(False)
        self.content.pack_start(self.apply_button, False, False, 0)
        self.selection_label = text_label("Selecciona una o varias salidas.")
        self.content.pack_start(self.selection_label, False, False, 0)
        self.route_label = text_label()
        self.content.pack_start(self.route_label, False, False, 0)

        self.active_label = text_label()
        self.active_label.set_no_show_all(True)
        self.content.pack_start(self.active_label, False, False, 0)
        self.controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.content.pack_start(self.controls_box, False, False, 0)
        self.connect("destroy", lambda *_args: self.close())

    def update(self, devices, selection, sinks, default_name):
        if self.closed:
            return
        self.devices = {item["name"]: item for item in devices}
        self.device_labels.update(
            {item["name"]: item["description"] for item in devices}
        )
        self.server_selection = set(selection)
        waiting = self.backend.pending_outputs()

        # Solo el ACK de Aplicar, o una vista sin editar, adopta el estado real.
        if (not self.initialized
                or (self.awaiting_confirmation and not waiting)
                or (not self.dirty and not waiting)):
            self.selected_names = set(self.server_selection)
            self.dirty = False
        if self.awaiting_confirmation and not waiting:
            self.awaiting_confirmation = False
        self.initialized = True

        self.updating = True
        try:
            for name, button in list(self.checks.items()):
                if name not in self.devices:
                    button.destroy()
                    del self.checks[name]
                    del self.check_labels[name]

            for position, item in enumerate(devices):
                name = item["name"]
                button = self.checks.get(name)
                if button is None:
                    button = output_check(item["description"])
                    button.connect(
                        "toggled", lambda widget, key=name: self._toggled(widget, key)
                    )
                    self.checks[name] = button
                    self.check_labels[name] = button.get_child()
                    self.choices_box.pack_start(button, False, False, 0)
                    button.show_all()
                self.check_labels[name].set_text(item["description"])
                button.set_tooltip_text(item["description"])
                button.set_active(name in self.selected_names)
                self.choices_box.reorder_child(button, position)
        finally:
            self.updating = False

        self.empty.set_text("No hay salidas conectadas.")
        self.empty.set_visible(not devices)
        active = next((item for item in sinks if item["name"] == default_name), None)
        self._show_active(active)
        self._show_route(active)
        self.show_pending()

    def _toggled(self, button, name):
        if self.closed or self.updating:
            return
        if self.awaiting_confirmation or self.backend.pending_outputs():
            # También protege de activaciones programáticas durante la espera.
            self.updating = True
            try:
                button.set_active(name in self.selected_names)
            finally:
                self.updating = False
            return
        if name not in self.devices:
            return
        if button.get_active():
            self.selected_names.add(name)
        else:
            self.selected_names.discard(name)
        self.dirty = True
        self.show_pending()

    def _apply(self, _button):
        if (self.closed or self.awaiting_confirmation
                or self.backend.pending_outputs()):
            return
        # Una salida desconectada se recuerda, pero no se envía al servidor.
        selected = [
            item for name, item in self.devices.items()
            if name in self.selected_names
        ]
        if not selected:
            return
        if self.controls is not None:
            self.controls.flush_volume()
        self.awaiting_confirmation = True
        self.show_pending()
        self.backend.set_outputs(selected, move_existing=self.move_existing.get_active())
        self.show_pending()

    def _show_active(self, item):
        if self.controls is not None:
            if item is None or self.controls.item["token"] != item["token"]:
                self.controls.close()
                self.controls.destroy()
                self.controls = None
        if item is not None:
            if self.controls is None:
                self.controls = VolumeControls(self.backend, "sink", item)
                self.controls_box.pack_start(self.controls, False, False, 0)
                self.controls.show_all()
                self.controls.show_pending()
            else:
                self.controls.update(item)
            self.active_label.set_text("Volumen de la salida activa: " + item["description"])
        self.active_label.set_visible(item is not None)

    def _show_route(self, active):
        missing = self.server_selection - self.devices.keys()
        count = len(self.server_selection)
        if count == 1:
            name = next(iter(self.server_selection))
            description = self.device_labels.get(name, "Dispositivo no disponible")
            route = "Salida actual: " + description
        elif count > 1:
            route = f"Salida actual: {count} dispositivos"
        elif active is not None:
            route = "Salida actual: " + active["description"]
        else:
            route = "No hay una salida activa."
        if missing and count:
            route += f" ({len(missing)} no disponible{'s' if len(missing) != 1 else ''})"
        self.route_label.set_text(route)

    def show_pending(self):
        if self.closed:
            return
        waiting = self.awaiting_confirmation or self.backend.pending_outputs()
        available = self.selected_names & self.devices.keys()
        missing = self.selected_names - self.devices.keys()
        self.apply_button.set_sensitive(bool(available) and not waiting)
        self.move_existing.set_sensitive(bool(self.devices) and not waiting)
        for button in self.checks.values():
            button.set_sensitive(not waiting)
        if waiting:
            message = "Aplicando salidas…"
        elif not available:
            message = "Selecciona al menos una salida conectada."
        elif missing:
            message = "Hay selecciones no disponibles. Se aplicarán las conectadas."
        elif self.dirty:
            message = "Cambios sin aplicar."
        else:
            message = "Selecciona una o varias salidas."
        self.selection_label.set_text(message)
        if self.controls is not None:
            self.controls.set_sensitive(not waiting)
            self.controls.show_pending()

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.controls is not None:
            self.controls.close()


class DevicePage(Gtk.Box):
    """Selector del dispositivo predeterminado y sus controles de volumen."""

    def __init__(self, backend, kind):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.backend = backend
        self.kind = kind
        self.devices = {}
        self.signature = None
        self.requested_name = None
        self.updating = False
        self.closed = False
        self.controls = None

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.content.get_style_context().add_class("tab-page")
        self.scroll = tab_scroller()
        self.scroll.add(self.content)
        self.pack_start(self.scroll, True, True, 0)

        title = "Salida predeterminada" if kind == "sink" else "Micrófono predeterminado"
        self.content.pack_start(text_label(title), False, False, 0)
        self.combo = compact_combo()
        self.combo.connect("changed", self._selected)
        self.content.pack_start(self.combo, False, False, 0)

        self.move_existing = None
        if kind == "sink":
            self.move_existing = output_check("Mover aplicaciones abiertas")
            self.move_existing.set_active(True)
            self.content.pack_start(self.move_existing, False, False, 0)
        else:
            self.content.pack_start(
                text_label("Las aplicaciones pueden mantener su entrada propia."),
                False, False, 0,
            )

        self.empty = text_label("Buscando dispositivos…")
        self.empty.set_no_show_all(True)
        self.content.pack_start(self.empty, False, False, 0)
        self.controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.content.pack_start(self.controls_box, False, False, 0)

    def update(self, devices, default_name):
        if self.closed:
            return
        self.devices = {item["name"]: item for item in devices}
        signature = tuple((item["name"], item["description"]) for item in devices)
        waiting = self.backend.pending_default(self.kind)
        selected = self.requested_name if waiting else default_name
        if not waiting:
            self.requested_name = None
        if selected not in self.devices:
            selected = None

        self.updating = True
        try:
            if signature != self.signature:
                self.combo.remove_all()
                self.combo.append("", "Selecciona un dispositivo")
                for item in devices:
                    self.combo.append(item["name"], item["description"])
                self.signature = signature
            self.combo.set_active_id(selected or "")
        finally:
            self.updating = False

        self.combo.set_sensitive(bool(devices))
        if self.move_existing is not None:
            self.move_existing.set_sensitive(bool(devices))
        self.empty.set_text(
            "No hay salidas disponibles." if self.kind == "sink"
            else "No hay micrófonos disponibles."
        )
        self.empty.set_visible(not devices)
        self._show_device(self.devices.get(selected))

    def _show_device(self, item):
        if self.controls is not None:
            if item is None or self.controls.item["token"] != item["token"]:
                self.controls.close()
                self.controls.destroy()
                self.controls = None
        if item is not None:
            if self.controls is None:
                self.controls = VolumeControls(self.backend, self.kind, item)
                self.controls_box.pack_start(self.controls, False, False, 0)
                self.controls.show_all()
                self.controls.show_pending()
            else:
                self.controls.update(item)

    def _selected(self, combo):
        if self.updating or self.closed:
            return
        item = self.devices.get(combo.get_active_id())
        if item is None:
            return
        self.requested_name = item["name"]
        self._show_device(item)
        move_existing = (
            self.move_existing is not None and self.move_existing.get_active()
        )
        self.backend.set_default(self.kind, item, move_existing=move_existing)

    def show_pending(self):
        if self.controls is not None:
            self.controls.show_pending()

    def close(self):
        self.closed = True
        if self.controls is not None:
            self.controls.close()


class ProfileRow(Gtk.Box):
    def __init__(self, backend, card):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.backend = backend
        self.card = dict(card)
        self.updating = False
        self.closed = False
        self.requested_profile = None
        self.signature = None
        self.label = text_label()
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.label.set_max_width_chars(26)
        self.pack_start(self.label, False, False, 0)
        self.combo = compact_combo()
        self.combo.connect("changed", self._selected)
        self.pack_start(self.combo, False, False, 0)
        self.update(card)

    def update(self, card):
        if self.closed:
            return
        self.card = dict(card)
        self.label.set_text(card["description"])
        self.label.set_tooltip_text(card["description"])
        profiles = card["profiles"]
        signature = tuple((p["name"], p["description"]) for p in profiles)
        waiting = self.backend.pending_profile(card)
        selected = self.requested_profile if waiting else card["active_profile"]
        if not waiting:
            self.requested_profile = None
        self.updating = True
        try:
            if signature != self.signature:
                self.combo.remove_all()
                for profile in profiles:
                    self.combo.append(profile["name"], profile["description"])
                self.signature = signature
            self.combo.set_active_id(selected)
        finally:
            self.updating = False
        self.combo.set_sensitive(bool(profiles) and not waiting)

    def _selected(self, combo):
        if self.updating or self.closed:
            return
        profile = combo.get_active_id()
        if profile and profile != self.card["active_profile"]:
            self.requested_profile = profile
            self.combo.set_sensitive(False)
            self.backend.set_profile(self.card, profile)

    def close(self):
        if not self.closed:
            self.closed = True
            self.backend.cancel("card", self.card)


class AudioControls:
    """Punto de conexión entre las pestañas existentes y el servidor de audio."""

    def __init__(self, on_output_changed=None):
        self.closed = False
        self.on_output_changed = on_output_changed
        self.last_default_sink = None
        self.have_snapshot = False
        self.source_rows = {}
        self.profile_rows = {}
        self.backend = AudioBackend(
            on_snapshot=self._snapshot,
            on_status=self._status,
        )

        self.sources_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.status_label = text_label("Consultando audio…")
        self.status_label.set_no_show_all(True)
        self.sources_page.pack_start(self.status_label, False, False, 0)
        self.status_label.show()
        self.sources_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.sources_box.get_style_context().add_class("sources-box")
        self.sources_empty = text_label("No hay fuentes reproduciendo audio.", "info")
        self.sources_empty.set_no_show_all(True)
        self.sources_box.pack_start(self.sources_empty, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.sources_box)
        self.sources_page.pack_start(scroll, True, True, 0)

        self.output_page = OutputPage(self.backend)
        self.input_page = DevicePage(self.backend, "source")
        self.advanced_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.advanced_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.advanced_content.get_style_context().add_class("tab-page")
        self.advanced_content.pack_start(text_label("Perfiles de dispositivos"), False, False, 0)
        self.advanced_content.pack_start(
            text_label("Cambiar de perfil puede interrumpir el sonido unos instantes."),
            False, False, 0,
        )
        self.profiles_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.profiles_empty = text_label("No hay perfiles disponibles.")
        self.profiles_empty.set_no_show_all(True)
        self.profiles_box.pack_start(self.profiles_empty, False, False, 0)
        self.advanced_content.pack_start(self.profiles_box, False, False, 0)
        self.advanced_scroll = tab_scroller()
        self.advanced_scroll.add(self.advanced_content)
        self.advanced_page.pack_start(self.advanced_scroll, True, True, 0)

    def start(self):
        self.backend.start()

    def _status(self, message, is_error=False):
        if self.closed:
            return
        self.status_label.set_text(message)
        self.status_label.set_visible(bool(message))
        self.status_label.set_tooltip_text(message or None)
        context = self.status_label.get_style_context()
        if is_error:
            context.add_class("error")
        else:
            context.remove_class("error")
        for control in self.source_rows.values():
            control.show_pending()
        self.output_page.show_pending()
        self.input_page.show_pending()

    def _snapshot(self, snapshot):
        if self.closed:
            return
        streams = snapshot["streams"]
        active = {item["id"]: item for item in streams}
        for source_id, control in list(self.source_rows.items()):
            if (source_id not in active
                    or active[source_id]["token"] != control.item["token"]):
                control.close()
                control.destroy()
                del self.source_rows[source_id]

        for position, item in enumerate(streams, start=1):
            control = self.source_rows.get(item["id"])
            if control is None:
                control = VolumeControls(self.backend, "stream", item, show_heading=True)
                self.source_rows[item["id"]] = control
                self.sources_box.pack_start(control, False, False, 0)
                control.show_all()
                control.show_pending()
            else:
                control.update(item)
            self.sources_box.reorder_child(control, position)
        self.sources_empty.set_visible(not streams)

        self.output_page.update(
            snapshot["output_devices"], snapshot["output_selection"],
            snapshot["sinks"], snapshot["default_sink"],
        )
        self.input_page.update(snapshot["sources"], snapshot["default_source"])
        self._profiles(snapshot["cards"])

        default_sink = next(
            (item for item in snapshot["sinks"]
             if item["name"] == snapshot["default_sink"]),
            None,
        )
        # Un perfil o una reconexión puede recrear la salida con el mismo nombre.
        sink_identity = (
            (default_sink["name"], default_sink["token"])
            if default_sink is not None else None
        )
        previous_sink = self.last_default_sink
        restart_graph = self.have_snapshot and sink_identity is not None
        self.have_snapshot = True
        self.last_default_sink = sink_identity
        if (restart_graph and sink_identity != previous_sink
                and self.on_output_changed is not None):
            self.on_output_changed()

    def _profiles(self, cards):
        active = {card["token"]: card for card in cards}
        for token, row in list(self.profile_rows.items()):
            if token not in active:
                row.close()
                row.destroy()
                del self.profile_rows[token]
        for position, card in enumerate(cards, start=1):
            row = self.profile_rows.get(card["token"])
            if row is None:
                row = ProfileRow(self.backend, card)
                self.profile_rows[card["token"]] = row
                self.profiles_box.pack_start(row, False, False, 0)
                row.show_all()
            else:
                row.update(card)
            self.profiles_box.reorder_child(row, position)
        self.profiles_empty.set_visible(not cards)

    def close(self):
        if self.closed:
            return
        self.closed = True
        for control in self.source_rows.values():
            control.close()
        self.output_page.close()
        self.input_page.close()
        for row in self.profile_rows.values():
            row.close()
        self.backend.close()
