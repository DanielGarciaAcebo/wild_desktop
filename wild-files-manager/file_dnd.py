"""Arrastrar archivos locales; las transferencias las realiza FileBackend."""

from typing import NamedTuple
from urllib.parse import urlsplit

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, Gtk

from storage_places import StoragePlaces


class _Press(NamedTuple):
    x: int
    y: int
    row: Gtk.TreePath
    path: str
    deferred: bool
    ctrl: bool
    plain: bool


def paths_from_uris(uris):
    """Rechaza toda la selección si contiene una ubicación no local."""
    if not uris:
        raise ValueError("El arrastre no contiene archivos.")
    paths = []
    for uri in uris:
        parts = urlsplit(uri)
        if (parts.scheme.lower() != "file" or parts.netloc.lower() not in ("", "localhost")
                or parts.query or parts.fragment or not parts.path.startswith("/")):
            raise ValueError("Sólo puedes arrastrar archivos y carpetas locales.")
        path = Gio.File.new_for_uri(uri).get_path()
        if not path or "\x00" in path:
            raise ValueError("El arrastre contiene una ruta local no válida.")
        if path not in paths:
            paths.append(path)
    return paths


class FileDragDrop:
    """Integración con FileManagerWindow, sin modificar el modelo de la lista.

    La ventana llama a operation_finished al terminar FileBackend, a
    cancel_pending al navegar y a close al destruirse. add_place registra cada
    botón lateral; remove_place permite reconstruir los accesos del usuario.
    """

    def __init__(self, window):
        self.window = window
        self.tree = window.tree
        self.closed = False
        self._places = {}
        self._drop = None
        self._transfer_active = False
        self._press = None
        self._last_click = None
        self._source_paths = []
        self._source_context = None
        self._targets = [Gtk.TargetEntry.new("text/uri-list", 0, 0)]
        self._target_list = Gtk.TargetList.new(self._targets)
        self.storage = StoragePlaces(
            window, self._storage_ready, self._storage_error, window._notice
        )

        # El inicio manual conserva una selección múltiple al arrastrar una fila
        # ya seleccionada: el clic sólo la reduce si se suelta sin arrastrar.
        self.tree.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK
                             | Gdk.EventMask.POINTER_MOTION_MASK)
        self.tree.connect("button-press-event", self._press_event)
        self.tree.connect("button-release-event", self._release_event)
        self.tree.connect("motion-notify-event", self._source_motion)
        self.tree.connect("drag-begin", self._source_begin)
        self.tree.connect("drag-data-get", self._source_data)
        self.tree.connect("drag-data-delete", self._source_delete)
        self.tree.connect("drag-end", self._source_end)
        self._connect_destination(self.tree)

    def _connect_destination(self, widget):
        # Sin Gtk.DestDefaults.DROP: GTK no debe anunciar éxito ni pedir borrar
        # el origen antes de que termine nuestra transferencia asíncrona.
        widget.drag_dest_set(Gtk.DestDefaults(0), self._targets,
                             Gdk.DragAction.COPY | Gdk.DragAction.MOVE)
        return [
            widget.connect("drag-motion", self._motion),
            widget.connect("drag-leave", self._leave),
            widget.connect("drag-drop", self._dropped),
            widget.connect("drag-data-received", self._received),
        ]

    def add_place(self, widget, path=None, label=None, fallback_path=None):
        self.remove_place(widget)
        destination = ("storage", label, fallback_path) if label is not None else ("path", path)
        self._places[widget] = (destination, self._connect_destination(widget))

    def remove_place(self, widget):
        if self._drop is not None and self._drop.get("widget") is widget and not self._transfer_active:
            self.cancel_pending()
        old = self._places.pop(widget, None)
        if old is not None:
            for signal in old[1]:
                if widget.handler_is_connected(signal):
                    widget.disconnect(signal)
            widget.drag_dest_unset()

    def _press_event(self, tree, event):
        press, self._press = self._press, None
        if (event.button != 1 or not self.window._can_act() or self._source_context is not None
                or event.window != tree.get_bin_window()):
            self._last_click = None
            return False
        hit = tree.get_path_at_pos(int(event.x), int(event.y))
        if not hit:
            self._last_click = None
            return False
        path = tree.get_model()[hit[0]][0]["path"]
        if event.type == Gdk.EventType.DOUBLE_BUTTON_PRESS:
            # GDK envía PRESS, RELEASE, PRESS, DOUBLE_PRESS, RELEASE. Si
            # reservamos el segundo PRESS para arrastrar, GTK no lo contó.
            # Activar sólo en ese caso evita abrir dos veces un archivo.
            last, self._last_click = self._last_click, None
            if press is None or not press.deferred:
                return False
            if press.plain and last == press.path == path and press.row == hit[0]:
                tree.row_activated(hit[0], hit[1])
            else:
                # Mantener el clic normal (por ejemplo, Ctrl para desmarcar).
                self._press = press
            return True
        if event.type != Gdk.EventType.BUTTON_PRESS:
            self._last_click = None
            return False
        selection = tree.get_selection()
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        defer_selection = not shift and selection.path_is_selected(hit[0])
        plain = not (ctrl or shift or event.state & Gdk.ModifierType.MOD1_MASK)
        self._press = _Press(int(event.x), int(event.y), hit[0].copy(), path,
                             defer_selection, ctrl, plain)
        if defer_selection:
            tree.grab_focus()
            return True
        return False

    def _release_event(self, tree, event):
        press, self._press = self._press, None
        self._last_click = None
        if (event.button != 1 or press is None or self._source_context is not None
                or not self.window._can_act()):
            return False
        self._last_click = press.path if press.plain else None
        if not press.deferred:
            return False
        if press.ctrl:
            tree.get_selection().unselect_path(press.row)
        else:
            tree.set_cursor(press.row)
        return True

    def _source_motion(self, tree, event):
        if self._press is None or not event.state & Gdk.ModifierType.BUTTON1_MASK:
            return False
        if not self.window._can_act() or self._source_context is not None:
            return False
        if not tree.drag_check_threshold(self._press.x, self._press.y, int(event.x), int(event.y)):
            return False
        self._source_paths = [entry["path"] for entry in self.window.selected_entries()]
        if not self._source_paths:
            return False
        self._press = None
        self._last_click = None
        self._source_context = tree.drag_begin_with_coordinates(
            self._target_list, Gdk.DragAction.COPY | Gdk.DragAction.MOVE,
            1, event, -1, -1,
        )
        return True

    def _source_begin(self, _tree, context):
        self._source_context = context
        Gtk.drag_set_icon_name(context, "text-x-generic-symbolic", 0, 0)

    def _source_data(self, tree, _context, selection, _info, _time):
        selection.set_uris([Gio.File.new_for_path(path).get_uri() for path in self._source_paths])
        tree.stop_emission_by_name("drag-data-get")

    def _source_delete(self, tree, _context):
        # El receptor de text/uri-list realiza la operación de archivos. Dentro
        # de Wild Files ya ha movido FileBackend; borrar aquí sería hacerlo dos veces.
        tree.stop_emission_by_name("drag-data-delete")

    def _source_end(self, _tree, _context):
        self._source_context = None
        self._source_paths = []
        self._press = None
        if not self.closed and not self.window.closed and not self.window.backend.busy:
            # Una operación externa puede haber cambiado los orígenes. Recarga
            # sin navegar: navigate borraría el aviso de un drop fallido.
            self.window.backend.refresh()

    def _destination(self, widget, x, y):
        if widget is not self.tree:
            registered = self._places.get(widget)
            return registered[0] if registered is not None else None
        bx, by = self.tree.convert_widget_to_bin_window_coords(int(x), int(y))
        hit = self.tree.get_path_at_pos(bx, by)
        if hit:
            entry = self.tree.get_model()[hit[0]][0]
            return ("path", entry["path"]) if entry["is_dir"] else None
        return ("path", self.window.current_path) if self.window.current_path else None

    def _can_receive(self):
        return not self.closed and self.window._can_act() and self._drop is None

    def _action(self, widget, context):
        actions = context.get_actions()
        state = Gdk.ModifierType(0)
        current, modifiers = Gtk.get_current_event_state()
        if current:
            state = modifiers
        elif widget.get_window() is not None and context.get_device() is not None:
            state = widget.get_window().get_device_position(context.get_device())[3]
        if state & Gdk.ModifierType.CONTROL_MASK:
            choice = Gdk.DragAction.COPY
        elif state & Gdk.ModifierType.SHIFT_MASK:
            choice = Gdk.DragAction.MOVE
        elif Gtk.drag_get_source_widget(context) is self.tree:
            choice = Gdk.DragAction.MOVE
        else:
            choice = context.get_suggested_action()
            if choice not in (Gdk.DragAction.COPY, Gdk.DragAction.MOVE):
                choice = Gdk.DragAction.COPY
        return choice if actions & choice else Gdk.DragAction(0)

    def _target(self, widget, context):
        target = widget.drag_dest_find_target(context, None)
        return target if target is not None and target.name() == "text/uri-list" else None

    def _motion(self, widget, context, x, y, time):
        destination = self._destination(widget, x, y)
        allowed = self._can_receive() and destination and self._target(widget, context) is not None
        action = self._action(widget, context) if allowed else Gdk.DragAction(0)
        Gdk.drag_status(context, action, time)
        if action:
            widget.drag_highlight()
        else:
            widget.drag_unhighlight()
        if widget is self.tree:
            bx, by = self.tree.convert_widget_to_bin_window_coords(int(x), int(y))
            hit = self.tree.get_path_at_pos(bx, by)
            self.tree.set_drag_dest_row(hit[0] if action and hit else None,
                                       Gtk.TreeViewDropPosition.INTO_OR_AFTER)
        return True

    def _leave(self, widget, _context, _time):
        widget.drag_unhighlight()
        if widget is self.tree:
            self.tree.set_drag_dest_row(None, Gtk.TreeViewDropPosition.INTO_OR_AFTER)

    def _dropped(self, widget, context, x, y, time):
        destination = self._destination(widget, x, y)
        target = self._target(widget, context)
        # Conserva la acción que mostraba el cursor. Releer Ctrl al soltar el
        # ratón podría convertir una copia negociada en un movimiento.
        action = context.get_selected_action()
        if action not in (Gdk.DragAction.COPY, Gdk.DragAction.MOVE) or not context.get_actions() & action:
            action = Gdk.DragAction(0)
        self._leave(widget, context, time)
        if not self._can_receive() or not destination or target is None or not action:
            return False
        self._drop = {"widget": widget, "context": context, "time": time, "destination": destination,
                      "move": action == Gdk.DragAction.MOVE, "paths": None}
        Gdk.drag_status(context, action, time)
        widget.drag_get_data(context, target, time)
        return True

    def _received(self, widget, context, _x, _y, selection, _info, _time):
        widget.stop_emission_by_name("drag-data-received")
        pending = self._drop
        if pending is None or context != pending["context"] or pending["paths"] is not None:
            return
        if self.closed or self.window.closed or self.window.backend.busy:
            self._finish(False)
            return
        try:
            pending["paths"] = paths_from_uris(selection.get_uris())
        except (ValueError, TypeError) as error:
            self.window._error(str(error))
            self._finish(False)
            return
        destination = pending["destination"]
        if destination[0] == "storage":
            self.storage.open(destination[1], destination[2])
        else:
            self._start_transfer(destination[1])

    def _storage_ready(self, _label, path):
        self._start_transfer(path)

    def _storage_error(self, message):
        if self._drop is not None:
            self.window._error(message)
            self._finish(False)

    def _start_transfer(self, destination):
        pending = self._drop
        if pending is None:
            return
        if self.closed or self.window.closed or self.window.backend.busy:
            self._finish(False)
            return
        self._transfer_active = True
        try:
            accepted = self.window.backend.transfer(pending["paths"], destination, move=pending["move"])
        except Exception as error:
            self.window._error(str(error))
            accepted = False
        if not accepted:
            self._finish(False)

    def operation_finished(self, success):
        if self._transfer_active:
            self._finish(bool(success))

    def _finish(self, success):
        pending, self._drop = self._drop, None
        self._transfer_active = False
        if pending is not None:
            # FileBackend ha copiado/movido; nunca pedir un segundo borrado al emisor.
            Gtk.drag_finish(pending["context"], bool(success), False, pending["time"])

    def cancel_pending(self):
        self._press = None
        self._last_click = None
        if not self._transfer_active:
            self.storage.cancel()
            self._finish(False)

    def close(self):
        if not self.closed:
            self.closed = True
            self.storage.close()
            self._finish(False)
            for widget in list(self._places):
                self.remove_place(widget)
