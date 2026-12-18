#!/usr/bin/env python3
"""Ventana GTK3 del panel Bluetooth. BlueZ conserva el estado de los dispositivos."""

import sys
from functools import lru_cache
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gio, Gtk, Pango

from bluetooth_backend import BluetoothBackend


APP_DIR = Path(__file__).resolve().parent


# Auriculares de 16 × 16. Cada punto transparente deja ver la tarjeta.
HEADPHONES = (
    ".....######.....",
    "...##LLLmmm##...",
    "..#Lmmssssmmm#..",
    ".#Lm##....##ms#.",
    ".#ms#......#ms#.",
    "#Lm#........#ms#",
    "#ms#........#ms#",
    "#ss###....###ss#",
    ".##La#....#aL##.",
    "#Lm#a#....#a#mL#",
    "#Lm#a#....#a#mm#",
    "#mm#a#....#a#mm#",
    "#ms#a#....#a#ms#",
    ".#s#s#....#s#s#.",
    "..#ss#....#ss#..",
    "...##......##...",
)


@lru_cache(maxsize=8)
def headphone_pixbuf(colors):
    data = ["16 16 6 1", ". c None"]
    data.extend(f"{key} c {color}" for key, color in zip("#smLa", colors))
    icon = GdkPixbuf.Pixbuf.new_from_xpm_data(data + list(HEADPHONES))
    return icon.scale_simple(48, 48, GdkPixbuf.InterpType.NEAREST)


def headphone_icon(image, connected):
    context = image.get_style_context()
    colors = []
    for role in ("borde", "canto", "malva", "texto", "salvia" if connected else "canto"):
        found, color = context.lookup_color(role)
        if not found:
            return None
        rgb = (color.red, color.green, color.blue)
        colors.append("#" + "".join(f"{round(c * 255):02x}" for c in rgb))
    return headphone_pixbuf(tuple(colors))


def label(text="", css_class=None, wrap=True):
    widget = Gtk.Label(label=text)
    widget.set_xalign(0)
    widget.set_line_wrap(wrap)
    if css_class:
        widget.get_style_context().add_class(css_class)
    return widget


def button(text, callback, css_class=None):
    widget = Gtk.Button(label=text)
    widget.connect("clicked", callback)
    if css_class:
        widget.get_style_context().add_class(css_class)
    return widget


def card(title):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    box.get_style_context().add_class("card")
    box.pack_start(label(title, "section-title"), False, False, 0)
    return box


def load_css():
    theme_dir = APP_DIR.parent / "wild-themes"
    if (theme_dir / "panel_theme.py").is_file():
        sys.path.insert(0, str(theme_dir))
        from panel_theme import PanelTheme

        PanelTheme(APP_DIR / "style.css")


class DeviceRow(Gtk.Box):
    def __init__(self, panel, device):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.panel = panel
        self.device = dict(device)
        self.updating = False
        self.get_style_context().add_class("device-row")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.icon = Gtk.Image()
        self.icon.connect("style-updated", self._refresh_icon)
        header.pack_start(self.icon, False, False, 0)
        names = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.name = label(css_class="device-name", wrap=False)
        self.name.set_ellipsize(Pango.EllipsizeMode.END)
        self.name.set_max_width_chars(38)
        self.address = label(css_class="device-meta", wrap=False)
        names.pack_start(self.name, False, False, 0)
        names.pack_start(self.address, False, False, 0)
        header.pack_start(names, True, True, 0)
        self.pack_start(header, False, False, 0)

        self.details = label(css_class="device-meta")
        self.pack_start(self.details, False, False, 0)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.connect_button = button("Conectar", self._connect, "primary")
        actions.pack_start(self.connect_button, False, False, 0)
        self.pair_button = button("Emparejar", self._pair)
        self.pair_button.set_no_show_all(True)
        actions.pack_start(self.pair_button, False, False, 0)
        self.forget_button = button("Olvidar", self._forget, "danger")
        self.forget_button.set_no_show_all(True)
        actions.pack_end(self.forget_button, False, False, 0)
        self.pack_start(actions, False, False, 0)

        self.trusted = Gtk.CheckButton(label="Confiar en este dispositivo")
        self.trusted.get_style_context().add_class("trust-toggle")
        self.trusted.set_halign(Gtk.Align.START)
        self.trusted.set_tooltip_text("Permitir futuras conexiones sin pedir autorización otra vez.")
        self.trusted.connect("toggled", self._trust)
        self.pack_start(self.trusted, False, False, 0)

    def _refresh_icon(self, image):
        name = self.device.get("icon") or "bluetooth-symbolic"
        if name.removesuffix("-symbolic") in ("audio-headphones", "audio-headset"):
            icon = headphone_icon(image, self.device["connected"])
            if icon is not None:
                if image.get_storage_type() != Gtk.ImageType.PIXBUF or image.get_pixbuf() != icon:
                    image.set_from_pixbuf(icon)
                return
        if image.get_storage_type() != Gtk.ImageType.ICON_NAME or image.get_icon_name()[0] != name:
            image.set_from_icon_name(name, Gtk.IconSize.DIALOG)

    def update(self, device, state):
        self.device = dict(device)
        path = device["path"]
        adapters = {item["path"]: item for item in state["adapters"]}
        adapter = adapters.get(device["adapter"], {})
        adapter_busy = bool(state["busy"].get(device["adapter"]))
        usable = bool(state["ready"] and adapter.get("powered") and not adapter_busy)
        busy = state["busy"].get(path, "")
        pairing = state.get("pairing_path") == path
        blocked = bool(device.get("blocked"))

        self.name.set_text(device["name"])
        self.name.set_tooltip_text(device["name"])
        self.address.set_text(device["address"])
        self._refresh_icon(self.icon)
        if busy:
            status = busy
        elif blocked:
            status = "Bloqueado en el sistema"
        elif device["connected"]:
            status = "Conectado"
        elif device["paired"]:
            status = "Emparejado · Desconectado"
        else:
            status = "Sin emparejar"
        if device.get("battery") is not None:
            status += f" · Batería {device['battery']} %"
        if device.get("rssi") is not None:
            status += f" · Señal {device['rssi']} dBm"
        self.details.set_text(status)
        context = self.get_style_context()
        if device["connected"]:
            context.add_class("connected")
        else:
            context.remove_class("connected")

        self.connect_button.set_label("Desconectar" if device["connected"] else "Conectar")
        self.connect_button.set_sensitive(usable and not busy and (not blocked or device["connected"]))
        self.pair_button.set_label("Cancelar emparejado" if pairing else "Emparejar")
        self.pair_button.set_visible(pairing or not device["paired"])
        self.pair_button.set_sensitive(
            bool(state["ready"]) if pairing else
            usable and not busy and not blocked and state.get("agent_ready", False)
            and not state.get("pairing_path")
        )
        self.forget_button.set_visible(bool(device["paired"] or device["trusted"]))
        self.forget_button.set_sensitive(bool(state["ready"]) and not busy and not adapter_busy)
        self.updating = True
        try:
            self.trusted.set_active(bool(device["trusted"]))
        finally:
            self.updating = False
        self.trusted.set_sensitive(
            bool(state["ready"]) and not busy and not adapter_busy
            and bool(device["paired"] or device["trusted"])
        )

    def _connect(self, _button):
        if self.panel.closed:
            return
        action = (self.panel.backend.disconnect_device if self.device["connected"]
                  else self.panel.backend.connect_device)
        action(self.device["path"])

    def _pair(self, _button):
        if self.panel.closed:
            return
        path = self.device["path"]
        action = (self.panel.backend.cancel_pairing if self.panel.state.get("pairing_path") == path
                  else self.panel.backend.pair_device)
        action(path)

    def _trust(self, check):
        if not self.updating and not self.panel.closed:
            self.panel.backend.set_trusted(self.device["path"], bool(check.get_active()))

    def _forget(self, _button):
        if not self.panel.closed:
            self.panel.confirm_forget(self.device)


class BluetoothWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Wild Bluetooth Panel")
        self.set_default_size(1100, 1000)
        self.set_resizable(True)
        self.set_decorated(False)
        self.closed = False
        self.updating = False
        self.adapter_signature = None
        self.rows = {}
        self.forget_dialogs = {}
        self.prompt = None
        self.state = {
            "ready": False, "adapters": [], "selected_adapter": None,
            "devices": [], "busy": {}, "scan_owned": False,
            "pairing_path": None, "agent_ready": False,
        }

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        root.get_style_context().add_class("panel")
        root.set_margin_top(20)
        root.set_margin_bottom(20)
        root.set_margin_start(20)
        root.set_margin_end(20)
        self.add(root)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        root.pack_start(body, True, True, 0)

        sidebar = card("Conexión")
        sidebar.set_size_request(280, -1)
        sidebar.set_valign(Gtk.Align.START)
        body.pack_start(sidebar, False, False, 0)
        sidebar.pack_start(label("Adaptador", "subtitle"), False, False, 0)
        self.adapter_combo = Gtk.ComboBoxText()
        for cell in self.adapter_combo.get_cells():
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            cell.set_property("width-chars", 20)
        self.adapter_combo.connect("changed", self._adapter_changed)
        sidebar.pack_start(self.adapter_combo, False, False, 0)
        power_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        power_row.pack_start(label("Bluetooth encendido"), True, True, 0)
        self.power = Gtk.Switch()
        self.power.set_valign(Gtk.Align.CENTER)
        self.power.connect("state-set", self._power_changed)
        power_row.pack_end(self.power, False, False, 0)
        sidebar.pack_start(power_row, False, False, 0)
        self.adapter_status = label("Conectando con Bluetooth…", "device-meta")
        sidebar.pack_start(self.adapter_status, False, False, 0)
        self.scan_button = button("Buscar dispositivos", self._scan, "primary")
        sidebar.pack_start(self.scan_button, False, False, 0)
        sidebar.pack_start(label("La búsqueda se detiene sola a los 30 segundos.", "subtitle"), False, False, 0)
        self.status = label("Cargando dispositivos…", "device-meta")
        self.status.set_no_show_all(True)
        self.status.show()
        sidebar.pack_start(self.status, False, False, 0)
        self.retry_button = button("Reintentar", lambda *_: self.backend.refresh())
        self.retry_button.set_no_show_all(True)
        sidebar.pack_start(self.retry_button, False, False, 0)

        devices = card("Dispositivos")
        devices.set_hexpand(True)
        body.pack_start(devices, True, True, 0)
        filters = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Buscar por nombre o dirección")
        self.search.set_hexpand(True)
        self.search.connect("search-changed", lambda *_: self._filter_rows())
        filters.pack_start(self.search, True, True, 0)
        self.filter_combo = Gtk.ComboBoxText()
        for key, name in (("all", "Todos"), ("connected", "Conectados"),
                          ("paired", "Emparejados"), ("new", "Sin emparejar")):
            self.filter_combo.append(key, name)
        self.filter_combo.set_active_id("all")
        self.filter_combo.connect("changed", lambda *_: self._filter_rows())
        filters.pack_end(self.filter_combo, False, False, 0)
        devices.pack_start(filters, False, False, 0)
        self.count = label(css_class="subtitle")
        devices.pack_start(self.count, False, False, 0)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.device_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        scroll.add(self.device_box)
        devices.pack_start(scroll, True, True, 0)
        self.empty = label("Cargando dispositivos…", "empty")
        self.empty.set_no_show_all(True)
        self.device_box.pack_start(self.empty, False, False, 0)
        self.empty.show()

        self.backend = BluetoothBackend(
            on_state=self._state_changed, on_status=self._status_changed,
            on_prompt=self._on_prompt, on_prompt_cancel=self._on_prompt_cancel,
        )
        self.connect("key-press-event", self._key_pressed)
        self.connect("destroy", self._closed)
        self._state_changed(self.state)

    def _state_changed(self, state):
        if self.closed:
            return
        self.state = state
        adapters = state["adapters"]
        selected = state["selected_adapter"]
        current = next((item for item in adapters if item["path"] == selected), None)
        signature = tuple((item["path"], item["name"], item["address"]) for item in adapters)
        self.updating = True
        try:
            if signature != self.adapter_signature:
                self.adapter_combo.remove_all()
                for item in adapters:
                    self.adapter_combo.append(item["path"], f"{item['name']} · {item['address']}")
                self.adapter_signature = signature
            self.adapter_combo.set_active_id(selected)
            powered = bool(current and current["powered"])
            self.power.set_state(powered)
            self.power.set_active(powered)
        finally:
            self.updating = False
        busy = bool(state["busy"].get(selected))
        usable = bool(state["ready"] and current)
        self.adapter_combo.set_sensitive(
            bool(state["ready"] and adapters) and not busy and not state.get("pairing_path")
        )
        self.power.set_sensitive(usable and not busy and not state.get("pairing_path"))
        self.scan_button.set_sensitive(usable and powered and not busy)
        self.scan_button.set_label("Detener búsqueda" if state["scan_owned"] else "Buscar dispositivos")
        if not state["ready"]:
            text = "El servicio Bluetooth no está disponible."
        elif not current:
            text = "No se ha detectado ningún adaptador Bluetooth."
        elif state["busy"].get(selected):
            text = state["busy"][selected]
        elif not powered:
            text = "Bluetooth apagado."
        elif state["scan_owned"]:
            text = "Buscando dispositivos cercanos…"
        elif current.get("discovering"):
            text = "Hay una búsqueda activa en otra aplicación."
        else:
            text = "Bluetooth encendido."
        self.adapter_status.set_text(text)
        self.retry_button.set_visible(not state["ready"])

        live = {item["path"]: item for item in state["devices"]}
        for path in list(self.rows):
            if path not in live:
                self.rows.pop(path).destroy()
                dialog = self.forget_dialogs.pop(path, None)
                if dialog is not None:
                    dialog.destroy()
        ordered = sorted(state["devices"], key=lambda d: (
            not d["connected"], not d["paired"], d["name"].casefold(), d["address"], d["path"]
        ))
        for position, item in enumerate(ordered, start=1):
            row = self.rows.get(item["path"])
            if row is None:
                row = DeviceRow(self, item)
                self.rows[item["path"]] = row
                self.device_box.pack_start(row, False, False, 0)
                row.show_all()
            row.update(item, state)
            self.device_box.reorder_child(row, position)
        self._filter_rows()

    def _status_changed(self, message, is_error=False):
        if self.closed:
            return
        self.status.set_text(message)
        self.status.set_visible(bool(message))
        context = self.status.get_style_context()
        if is_error:
            context.add_class("error")
        else:
            context.remove_class("error")

    def _filter_rows(self):
        if self.closed:
            return
        query = self.search.get_text().strip().casefold()
        choice = self.filter_combo.get_active_id() or "all"
        visible = 0
        for row in self.rows.values():
            item = row.device
            matches = query in (item["name"] + " " + item["address"]).casefold()
            matches = matches and (
                choice == "all" or (choice == "connected" and item["connected"])
                or (choice == "paired" and item["paired"])
                or (choice == "new" and not item["paired"])
            )
            row.set_visible(bool(matches))
            visible += bool(matches)
        self.count.set_text(f"{visible} de {len(self.rows)} dispositivos")
        if self.rows:
            message = "No hay dispositivos que coincidan con el filtro."
        elif not self.state["ready"]:
            message = "Esperando al servicio Bluetooth…"
        elif not self.state["adapters"]:
            message = "Conecta un adaptador Bluetooth para comenzar."
        else:
            message = "Pulsa Buscar dispositivos y pon el dispositivo en modo de emparejado."
        self.empty.set_text(message)
        self.empty.set_visible(visible == 0)

    def _adapter_changed(self, combo):
        if not self.updating and not self.closed and combo.get_active_id():
            self.backend.set_adapter(combo.get_active_id())

    def _power_changed(self, _switch, powered):
        if self.updating:
            return False
        if not self.closed and self.state["ready"]:
            self.backend.set_powered(bool(powered))
        return True

    def _scan(self, _button):
        if not self.closed:
            if self.state["scan_owned"]:
                self.backend.stop_scan()
            else:
                self.backend.start_scan()

    def confirm_forget(self, device):
        path = device["path"]
        if path in self.forget_dialogs:
            self.forget_dialogs[path].present()
            return
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE, text="¿Olvidar este dispositivo?",
        )
        dialog.get_style_context().add_class("bluetooth-dialog")
        dialog.format_secondary_text(
            f"{device['name']}\n{device['address']}\n\nTendrás que emparejarlo de nuevo para volver a usarlo."
        )
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Olvidar", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        self.forget_dialogs[path] = dialog

        def response(widget, answer):
            if self.forget_dialogs.get(path) is not widget:
                return
            self.forget_dialogs.pop(path, None)
            widget.destroy()
            if answer == Gtk.ResponseType.OK and not self.closed and path in self.rows:
                self.backend.remove_device(path)

        dialog.connect("response", response)
        dialog.show_all()

    def _on_prompt(self, request, respond):
        if self.closed:
            if request["kind"] != "display":
                respond(None)
            return
        if self.prompt and self.prompt["request"]["id"] == request["id"]:
            self.prompt["request"] = dict(request)
            self._update_prompt_text()
            return
        self._clear_prompt()
        kind = request["kind"]
        titles = {
            "pin": "Introduce el PIN", "passkey": "Introduce el código",
            "confirm": "Confirma el código", "authorize": "Autorizar conexión",
            "display": "Código de emparejado",
        }
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE, text=titles.get(kind, "Emparejado Bluetooth"),
        )
        dialog.get_style_context().add_class("bluetooth-dialog")
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        if kind != "display":
            dialog.add_button("Confirmar" if kind != "authorize" else "Permitir", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        entry = None
        error = label("", "error")
        error.set_no_show_all(True)
        if kind in ("pin", "passkey"):
            entry = Gtk.Entry()
            entry.set_max_length(6 if kind == "passkey" else 16)
            entry.set_activates_default(False)
            if kind == "passkey":
                entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
            dialog.get_content_area().pack_start(entry, False, False, 8)
        dialog.get_content_area().pack_start(error, False, False, 0)
        self.prompt = {
            "request": dict(request), "respond": respond, "dialog": dialog,
            "entry": entry, "error": error,
        }
        dialog.connect("response", self._prompt_response)
        self._update_prompt_text()
        dialog.show_all()
        if entry:
            entry.grab_focus()

    def _update_prompt_text(self):
        prompt = self.prompt
        if prompt is None:
            return
        item = prompt["request"]
        name = item.get("name") or item["device"]
        text = name + "\n" + (item.get("address") or "")
        kind = item["kind"]
        if kind == "confirm":
            text += "\n\n¿Aparece este mismo código en el otro dispositivo?\n" + str(item.get("code", ""))
        elif kind == "display":
            text += "\n\nEscribe este código en el otro dispositivo y pulsa Intro:\n" + str(item.get("code", ""))
            if item.get("entered") is not None:
                text += f"\nDígitos introducidos: {item['entered']}"
        elif kind == "pin":
            text += "\n\nIntroduce el PIN indicado por el dispositivo."
        elif kind == "passkey":
            text += "\n\nIntroduce el código numérico que muestra el dispositivo (hasta 6 cifras)."
        else:
            text += "\n\n¿Permitir esta conexión Bluetooth?"
            service = item.get("service")
            if service:
                text += "\nServicio: " + str(service)
        prompt["dialog"].format_secondary_text(text)

    def _prompt_response(self, dialog, response):
        prompt = self.prompt
        if prompt is None or prompt["dialog"] is not dialog:
            return
        request = prompt["request"]
        kind = request["kind"]
        value = None
        if response == Gtk.ResponseType.OK and kind != "display":
            value = True
            if kind in ("pin", "passkey"):
                value = prompt["entry"].get_text()
                valid = (1 <= len(value.encode("utf-8")) <= 16) if kind == "pin" else (
                    1 <= len(value) <= 6 and value.isascii() and value.isdigit()
                )
                if not valid:
                    prompt["error"].set_text("Introduce un PIN válido." if kind == "pin" else "Usa entre 1 y 6 cifras.")
                    prompt["error"].show()
                    return
        respond = prompt["respond"]
        self._clear_prompt()
        if kind == "display":
            if not self.closed:
                self.backend.cancel_pairing(request["device"])
        else:
            respond(value)

    def _on_prompt_cancel(self, request_id):
        if self.prompt and self.prompt["request"]["id"] == request_id:
            self._clear_prompt()

    def _clear_prompt(self):
        old = self.prompt
        self.prompt = None
        if old is not None:
            old["dialog"].destroy()

    def _key_pressed(self, _window, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def _closed(self, *_args):
        if self.closed:
            return
        self.closed = True
        self._clear_prompt()
        dialogs = list(self.forget_dialogs.values())
        self.forget_dialogs.clear()
        for dialog in dialogs:
            dialog.destroy()
        self.backend.close()


class BluetoothApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.wildfly.BluetoothPanel", flags=Gio.ApplicationFlags.FLAGS_NONE)
        self.window = None

    def do_activate(self):
        if self.window is not None:
            self.window.destroy()
            return
        load_css()
        window = BluetoothWindow(self)
        self.window = window
        window.connect("destroy", self._window_closed)
        window.show_all()
        window._state_changed(window.state)
        window.present()
        window.backend.start()

    def _window_closed(self, window):
        if self.window is window:
            self.window = None


if __name__ == "__main__":
    raise SystemExit(BluetoothApplication().run(sys.argv))
