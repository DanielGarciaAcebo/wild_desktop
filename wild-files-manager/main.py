#!/usr/bin/env python3
"""Interfaz GTK3 de Wild Files; las operaciones de disco viven en file_backend."""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

from file_backend import FileBackend, filename_key
from bookmarks import BookmarkStore
from file_dnd import FileDragDrop
from pixel_folders import folder_icon, place_image
from storage_places import StoragePlaces


APP_DIR = Path(__file__).resolve().parent


def display_text(value):
    return str(value).encode("utf-8", "replace").decode("utf-8")


def label(text="", css_class=None):
    widget = Gtk.Label(label=display_text(text))
    widget.set_xalign(0)
    if css_class:
        widget.get_style_context().add_class(css_class)
    return widget


def icon_button(icon, tooltip, callback):
    widget = Gtk.Button()
    widget.add(place_image(icon))
    widget.set_tooltip_text(tooltip)
    widget.get_style_context().add_class("tool-button")
    widget.connect("clicked", callback)
    return widget


def load_css():
    theme_dir = APP_DIR.parent / "wild-themes"
    if (theme_dir / "panel_theme.py").is_file():
        sys.path.insert(0, str(theme_dir))
        from panel_theme import PanelTheme

        PanelTheme(APP_DIR / "style.css")


class FileManagerWindow(Gtk.ApplicationWindow):
    def __init__(self, application):
        super().__init__(application=application, title="Wild Files")
        self.set_default_size(1100, 1000)
        self.set_decorated(False)
        self.set_app_paintable(True)
        self.connect("screen-changed", self._screen_changed)
        self._screen_changed()

        self.closed = False
        self.loading = False
        self.filling = False
        self.current_path = None
        self.entries = []
        self.history = []
        self.history_index = -1
        self.pending_navigation = None
        self.pending_selection = set()
        self.clipboard_paths = []
        self.clipboard_move = False
        self.operation_failed = False
        self.operation_active = False
        self.operation_kind = None
        self.operation_clipboard = None
        self.populate_generation = 0
        self.populate_source = None
        self.intent_serial = 0
        self.dialogs = set()
        self.place_buttons = {}
        self.storage_buttons = {}
        self.storage_paths = {}
        self.storage_fallbacks = {}
        self.bookmarks = []
        self.bookmark_buttons = {}
        self.bookmarks_busy = False
        self.bookmark_store = BookmarkStore()
        self.bookmark_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wild-bookmarks")

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root.get_style_context().add_class("file-panel")
        root.set_margin_top(18)
        root.set_margin_bottom(18)
        root.set_margin_start(18)
        root.set_margin_end(18)
        self.add(root)

        toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        toolbar.get_style_context().add_class("toolbar")
        self.back_button = icon_button(
            "go-previous-symbolic", "Atrás · Alt+Izquierda", lambda *_: self.go_back()
        )
        self.forward_button = icon_button(
            "go-next-symbolic", "Adelante · Alt+Derecha", lambda *_: self.go_forward()
        )
        self.up_button = icon_button(
            "go-up-symbolic", "Carpeta superior · Alt+Arriba", lambda *_: self.go_up()
        )
        for item in (self.back_button, self.forward_button, self.up_button):
            toolbar.pack_start(item, False, False, 0)
        self.path_entry = Gtk.Entry()
        self.path_entry.set_placeholder_text("Ruta de una carpeta · Ctrl+L")
        self.path_entry.get_style_context().add_class("path-entry")
        self.path_entry.set_hexpand(True)
        self.path_entry.connect("activate", self._path_activated)
        toolbar.pack_start(self.path_entry, True, True, 0)
        self.terminal_button = icon_button(
            "utilities-terminal-symbolic", "Abrir terminal en esta carpeta",
            lambda *_: self.open_terminal(),
        )
        toolbar.pack_start(self.terminal_button, False, False, 0)
        self.refresh_button = icon_button(
            "view-refresh-symbolic", "Recargar · F5", lambda *_: self.refresh()
        )
        toolbar.pack_start(self.refresh_button, False, False, 0)
        self.hidden_button = Gtk.ToggleButton()
        self.hidden_button.add(Gtk.Image.new_from_icon_name(
            "view-reveal-symbolic", Gtk.IconSize.BUTTON
        ))
        self.hidden_button.set_tooltip_text("Mostrar archivos ocultos · Ctrl+H")
        self.hidden_button.connect("toggled", lambda *_: self._refilter())
        toolbar.pack_start(self.hidden_button, False, False, 0)
        root.pack_start(toolbar, False, False, 0)

        body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        root.pack_start(body, True, True, 0)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        sidebar.get_style_context().add_class("sidebar")
        sidebar.set_size_request(170, -1)
        places_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        places_header.pack_start(label("Lugares", "section-title"), True, True, 0)
        self.add_place_button = icon_button(
            "list-add-symbolic", "Añadir acceso · Ctrl+D", lambda *_: self.add_bookmark()
        )
        self.add_place_button.get_style_context().add_class("add-place-button")
        places_header.pack_end(self.add_place_button, False, False, 0)
        sidebar.pack_start(places_header, False, False, 0)
        places_scroll = Gtk.ScrolledWindow()
        places_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        places_scroll.set_hexpand(False)
        self.places_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        places_scroll.add(self.places_box)
        sidebar.pack_start(places_scroll, True, True, 0)
        self._add_place(self.places_box, "Inicio", str(Path.home()), "user-home-symbolic")
        seen = {os.path.abspath(str(Path.home()))}
        places = (
            ("Descargas", GLib.UserDirectory.DIRECTORY_DOWNLOAD, "folder-download-symbolic"),
            ("Documentos", GLib.UserDirectory.DIRECTORY_DOCUMENTS, "folder-documents-symbolic"),
        )
        for name, special, icon in places:
            path = GLib.get_user_special_dir(special)
            if path and os.path.abspath(path) not in seen:
                seen.add(os.path.abspath(path))
                self._add_place(self.places_box, name, path, icon)
        self.places_box.pack_start(Gtk.Separator(), False, False, 6)
        self._add_storage_place(self.places_box, "HDD", str(Path.home() / "HDD"))
        self._add_storage_place(self.places_box, "SDD_free", str(Path.home() / "SDD_free"))
        self._add_place(self.places_box, "Sistema", "/", "drive-harddisk-symbolic")
        self.custom_places = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.places_box.pack_start(self.custom_places, False, False, 0)
        body.pack_start(sidebar, False, False, 0)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        content.get_style_context().add_class("file-content")
        content.set_hexpand(True)
        body.pack_start(content, True, True, 0)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text("Filtrar nombres en esta carpeta · Ctrl+F")
        self.search.connect("search-changed", lambda *_: self._refilter())
        self.search.connect("stop-search", self._stop_search)
        self.search.set_hexpand(True)
        search_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        search_box.get_style_context().add_class("search-box")
        search_box.pack_start(self.search, True, True, 0)
        self.new_button = icon_button(
            "folder-new-symbolic", "Nueva carpeta · Ctrl+Shift+N", lambda *_: self.new_folder()
        )
        self.new_button.get_style_context().add_class("search-action")
        search_box.pack_end(self.new_button, False, False, 0)
        content.pack_start(search_box, False, False, 0)

        self.message = label(css_class="notice")
        self.message.set_line_wrap(True)
        self.message.set_max_width_chars(75)
        self.message.set_no_show_all(True)
        content.pack_start(self.message, False, False, 0)

        self.store = Gtk.ListStore(object, str, str, str, str, str)
        self.filter_model = self.store.filter_new()
        self.filter_model.set_visible_func(self._visible)
        self.tree = Gtk.TreeView(model=self.filter_model)
        self.tree.set_activate_on_single_click(False)
        self.tree.set_enable_search(False)
        self.tree.set_headers_visible(True)
        self.tree.set_rubber_banding(True)
        self.tree.get_style_context().add_class("file-list")
        self.folder_pixbuf = folder_icon(self.tree)
        self.tree.connect("style-updated", self._refresh_folder_icon)
        selection = self.tree.get_selection()
        selection.set_mode(Gtk.SelectionMode.MULTIPLE)
        selection.connect("changed", lambda *_: self._selection_changed())
        self.tree.connect("row-activated", self._row_activated)
        self.tree.connect("button-press-event", self._context_menu)

        name_column = Gtk.TreeViewColumn("Nombre")
        icon_cell = Gtk.CellRendererPixbuf()
        icon_cell.set_property("stock-size", Gtk.IconSize.LARGE_TOOLBAR)
        icon_cell.set_property("xpad", 3)
        name_column.pack_start(icon_cell, False)
        name_column.set_cell_data_func(icon_cell, self._file_icon)
        name_cell = Gtk.CellRendererText()
        name_cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column.pack_start(name_cell, True)
        name_column.add_attribute(name_cell, "text", 2)
        name_column.set_expand(True)
        name_column.set_min_width(150)
        name_column.set_resizable(True)
        self.tree.append_column(name_column)
        for title, index, width in (("Tipo", 3, 128), ("Tamaño", 4, 86), ("Modificado", 5, 146)):
            cell = Gtk.CellRendererText()
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
            if index == 4:
                cell.set_property("xalign", 1.0)
            column = Gtk.TreeViewColumn(title, cell, text=index)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            column.set_fixed_width(width)
            column.set_resizable(True)
            self.tree.append_column(column)
        self.sort_key = "name"
        self.sort_descending = False
        for column, key in zip(self.tree.get_columns(), ("name", "type", "size", "mtime")):
            column.set_clickable(True)
            column.connect("clicked", self._sort_clicked, key)
        name_column.set_sort_indicator(True)
        name_column.set_sort_order(Gtk.SortType.ASCENDING)
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self.tree)
        content.pack_start(scroll, True, True, 0)

        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.get_style_context().add_class("statusbar")
        self.spinner = Gtk.Spinner()
        footer.pack_start(self.spinner, False, False, 0)
        self.status = label("Abriendo carpeta…")
        self.status.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        footer.pack_start(self.status, True, True, 0)
        root.pack_start(footer, False, False, 0)

        self.backend = FileBackend(
            self._loaded, self._backend_error, self._loading_changed, self._operation_changed
        )
        self.storage_places = StoragePlaces(
            self, self._storage_opened, self._error, self._notice
        )
        self.file_dnd = FileDragDrop(self)
        for path, widget in self.place_buttons.items():
            self.file_dnd.add_place(widget, path=path)
        for name, widget in self.storage_buttons.items():
            self.file_dnd.add_place(widget, label=name, fallback_path=self.storage_fallbacks[name])
        self.connect("key-press-event", self._key_pressed)
        self.connect("delete-event", self._delete_event)
        self.connect("destroy", self._destroyed)
        self._update_actions()
        self._bookmarks_job(self.bookmark_store.load)

    def _screen_changed(self, *_args):
        screen = self.get_screen()
        visual = screen.get_rgba_visual() if screen is not None else None
        if visual is not None and not self.get_realized():
            self.set_visual(visual)

    def _refresh_folder_icon(self, tree):
        # Todas las filas usan el mismo dibujo. Una paleta nueva no recarga el disco.
        self.folder_pixbuf = folder_icon(tree)
        tree.queue_draw()

    def _file_icon(self, _column, cell, model, tree_iter, _data=None):
        # GTK reutiliza la celda; asignar siempre la imagen de la fila actual.
        name = model.get_value(tree_iter, 1)
        if name == "folder-symbolic" and self.folder_pixbuf is not None:
            cell.set_property("pixbuf", self.folder_pixbuf)
        else:
            cell.set_property("icon-name", name)

    def _add_place(self, sidebar, name, path, icon):
        widget = Gtk.Button()
        widget.get_style_context().add_class("place-button")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.pack_start(place_image(icon), False, False, 0)
        row.pack_start(label(name), True, True, 0)
        widget.add(row)
        widget.set_tooltip_text(display_text(path))
        widget.connect("clicked", lambda *_: self.navigate(path))
        sidebar.pack_start(widget, False, False, 0)
        self.place_buttons[path] = widget

    def _add_storage_place(self, sidebar, name, fallback_path=None):
        widget = Gtk.Button()
        widget.get_style_context().add_class("place-button")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.pack_start(Gtk.Image.new_from_icon_name(
            "drive-harddisk-symbolic", Gtk.IconSize.BUTTON
        ), False, False, 0)
        row.pack_start(label(name), True, True, 0)
        widget.add(row)
        widget.set_tooltip_text(f"Abrir {name}; montar el disco si hace falta")
        widget.connect("clicked", lambda *_: self._storage_clicked(name, fallback_path))
        sidebar.pack_start(widget, False, False, 0)
        self.storage_buttons[name] = widget
        self.storage_fallbacks[name] = fallback_path

    def _bookmarks_job(self, action, on_success=None, on_error=None):
        """Lee y escribe la configuración fuera del hilo de GTK."""
        if self.closed or self.bookmarks_busy:
            return False
        self.bookmarks_busy = True
        self._update_actions()

        def completed(future):
            try:
                bookmarks, error = future.result(), None
            except Exception as exception:
                bookmarks, error = None, str(exception)

            def apply_result():
                if self.closed:
                    return False
                self.bookmarks_busy = False
                if error is not None:
                    (on_error or self._error)(error)
                else:
                    self.bookmarks = bookmarks
                    self._render_bookmarks()
                    if on_success is not None:
                        on_success()
                self._update_actions()
                return False

            GLib.idle_add(apply_result)

        self.bookmark_worker.submit(action).add_done_callback(completed)
        return True

    def _render_bookmarks(self):
        for widget in self.bookmark_buttons.values():
            self.file_dnd.remove_place(widget)
        self.bookmark_buttons.clear()
        for child in self.custom_places.get_children():
            child.destroy()
        if self.bookmarks:
            self.custom_places.pack_start(Gtk.Separator(), False, False, 6)
        for bookmark in self.bookmarks:
            widget = Gtk.Button()
            widget.get_style_context().add_class("place-button")
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.pack_start(place_image("folder-symbolic"), False, False, 0)
            name = label(bookmark["name"])
            name.set_ellipsize(Pango.EllipsizeMode.END)
            name.set_max_width_chars(16)
            row.pack_start(name, True, True, 0)
            widget.add(row)
            widget.set_tooltip_text(display_text(bookmark["name"] + "\n" + bookmark["path"]))
            widget.connect("clicked", lambda _widget, path=bookmark["path"]: self.navigate(path))
            widget.connect("button-press-event", self._bookmark_context_menu, bookmark)
            self.custom_places.pack_start(widget, False, False, 0)
            self.bookmark_buttons[bookmark["id"]] = widget
            self.file_dnd.add_place(widget, path=bookmark["path"])
        self.custom_places.show_all()
        self._update_place_active()

    def add_bookmark(self):
        if self._can_act() and not self.bookmarks_busy:
            return self._bookmark_dialog()

    def rename_bookmark(self, bookmark):
        if not self.closed and not self.bookmarks_busy and not self.backend.busy:
            return self._bookmark_dialog(bookmark)

    def remove_bookmark(self, bookmark):
        if not self.closed and not self.bookmarks_busy and not self.backend.busy:
            self._bookmarks_job(
                lambda: self.bookmark_store.remove(bookmark["id"]),
                lambda: self._notice("Acceso quitado. La carpeta se conserva."),
            )

    def _bookmark_context_menu(self, widget, event, bookmark):
        if event.button != 3 or self.closed or self.bookmarks_busy or self.backend.busy:
            return False
        menu = Gtk.Menu()
        for title, action in (
            ("Renombrar acceso", lambda: self.rename_bookmark(bookmark)),
            ("Quitar acceso", lambda: self.remove_bookmark(bookmark)),
        ):
            item = Gtk.MenuItem(label=title)
            item.connect("activate", lambda _item, fn=action: fn())
            menu.append(item)
        menu.attach_to_widget(widget, None)
        menu.connect("selection-done", lambda item: item.destroy())
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def _bookmark_dialog(self, bookmark=None):
        title = "Renombrar acceso" if bookmark else "Añadir acceso"
        dialog = Gtk.Dialog(title=title, transient_for=self, modal=True, destroy_with_parent=True)
        dialog.get_style_context().add_class("file-dialog")
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Guardar", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.set_default_size(520, -1)
        area = dialog.get_content_area()
        area.set_spacing(10)
        for side in ("top", "bottom", "start", "end"):
            getattr(area, "set_margin_" + side)(18)
        area.pack_start(label("Nombre"), False, False, 0)
        name_entry = Gtk.Entry()
        name_entry.set_max_length(80)
        initial_path = bookmark["path"] if bookmark else self.current_path
        initial_name = bookmark["name"] if bookmark else (os.path.basename(initial_path) or "Sistema")
        name_entry.set_text(display_text(initial_name))
        name_entry.set_activates_default(True)
        area.pack_start(name_entry, False, False, 0)
        path_entry = None
        browse_button = None
        if bookmark is None:
            area.pack_start(label("Carpeta"), False, False, 0)
            path_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            path_entry = Gtk.Entry()
            path_entry.set_hexpand(True)
            path_entry.set_text(display_text(initial_path))
            path_entry.set_activates_default(True)
            path_row.pack_start(path_entry, True, True, 0)
            browse_button = icon_button(
                "folder-open-symbolic", "Elegir carpeta",
                lambda *_: self._choose_bookmark_folder(dialog, path_entry),
            )
            path_row.pack_end(browse_button, False, False, 0)
            area.pack_start(path_row, False, False, 0)
        error_label = label("", "error")
        error_label.set_line_wrap(True)
        error_label.set_max_width_chars(55)
        error_label.set_no_show_all(True)
        area.pack_start(error_label, False, False, 0)
        state = {"alive": True, "checking": False, "saving": False, "cancellable": None}
        self.dialogs.add(dialog)

        def destroyed(*_args):
            state["alive"] = False
            if state["cancellable"] is not None:
                state["cancellable"].cancel()
            self.dialogs.discard(dialog)

        def set_busy(busy):
            state["checking"] = busy
            dialog.set_response_sensitive(Gtk.ResponseType.OK, not busy)
            if not busy:
                state["saving"] = False
                dialog.set_response_sensitive(Gtk.ResponseType.CANCEL, True)
            name_entry.set_sensitive(not busy)
            if path_entry is not None:
                path_entry.set_sensitive(not busy)
                browse_button.set_sensitive(not busy)

        def failed(message):
            if state["alive"] and not self.closed:
                set_busy(False)
                error_label.set_text(display_text(message))
                error_label.show()
            elif not self.closed:
                self._error(message)

        def saved():
            if state["alive"]:
                dialog.destroy()
            self._notice("Acceso guardado.")

        def persist(action):
            state["saving"] = True
            dialog.set_response_sensitive(Gtk.ResponseType.CANCEL, False)
            if not self._bookmarks_job(action, saved, failed):
                failed("Espera a que termine de guardarse el acceso anterior.")

        def response(widget, answer):
            if answer != Gtk.ResponseType.OK:
                if not state["saving"]:
                    widget.destroy()
                return
            if state["checking"] or self.closed:
                return
            name = name_entry.get_text().strip()
            if not name:
                failed("Escribe un nombre para el acceso.")
                return
            set_busy(True)
            error_label.hide()
            if bookmark is not None:
                persist(lambda: self.bookmark_store.rename(bookmark["id"], name))
                return
            path = os.path.expanduser(path_entry.get_text())
            if not os.path.isabs(path) or "\x00" in path:
                failed("Escribe una ruta local absoluta o elige una carpeta.")
                return
            path = os.path.normpath(path)
            state["cancellable"] = Gio.Cancellable()

            def inspected(source, result, *_args):
                try:
                    info = source.query_info_finish(result)
                except Exception as exception:
                    if state["alive"] and not self.closed:
                        failed("No se pudo abrir la carpeta. " + str(exception))
                    return
                if not state["alive"] or self.closed:
                    return
                state["cancellable"] = None
                if info.get_file_type() != Gio.FileType.DIRECTORY:
                    failed("El acceso debe apuntar a una carpeta.")
                    return
                persist(lambda: self.bookmark_store.add(name, path))

            Gio.File.new_for_path(path).query_info_async(
                "standard::type", Gio.FileQueryInfoFlags.NONE,
                GLib.PRIORITY_DEFAULT, state["cancellable"], inspected, None,
            )

        dialog.connect("destroy", destroyed)
        dialog.connect("delete-event", lambda *_: state["saving"])
        dialog.connect("response", response)
        dialog.show_all()
        name_entry.grab_focus()
        name_entry.select_region(0, -1)
        return dialog

    def _choose_bookmark_folder(self, parent, path_entry):
        chooser = Gtk.FileChooserDialog(
            title="Elegir carpeta", transient_for=parent, modal=True,
            destroy_with_parent=True, action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        chooser.get_style_context().add_class("file-dialog")
        chooser.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        chooser.add_button("Elegir", Gtk.ResponseType.OK)
        chooser.set_local_only(True)
        initial = os.path.expanduser(path_entry.get_text())
        if os.path.isabs(initial):
            chooser.set_current_folder(initial)
        self.dialogs.add(chooser)
        chooser.connect("destroy", lambda *_: self.dialogs.discard(chooser))

        def response(widget, answer):
            if answer == Gtk.ResponseType.OK and not self.closed:
                path = widget.get_filename()
                if path:
                    path_entry.set_text(display_text(path))
            widget.destroy()

        chooser.connect("response", response)
        chooser.show_all()
        return chooser

    def _update_place_active(self):
        places = list(self.place_buttons.items())
        places += [(self.storage_paths.get(name), widget)
                   for name, widget in self.storage_buttons.items()]
        places += [(bookmark["path"], self.bookmark_buttons[bookmark["id"]])
                   for bookmark in self.bookmarks if bookmark["id"] in self.bookmark_buttons]
        for path, widget in places:
            context = widget.get_style_context()
            if path is not None and os.path.abspath(path) == self.current_path:
                context.add_class("active")
            else:
                context.remove_class("active")

    def _storage_clicked(self, name, fallback_path):
        if self.closed or self.backend.busy:
            return
        self.file_dnd.cancel_pending()
        self.intent_serial += 1
        self.pending_selection.clear()
        self.storage_places.open(name, fallback_path)

    def _storage_opened(self, name, path):
        if not self.closed:
            self.storage_paths[name] = path
            self.navigate(path)

    def navigate(self, path, mode="new", history_index=None):
        if self.closed or self.backend.busy:
            return
        self.storage_places.cancel()
        self.file_dnd.cancel_pending()
        self.intent_serial += 1
        path = os.path.expanduser(path)
        if not os.path.isabs(path):
            path = os.path.join(self.current_path or str(Path.home()), path)
        self.pending_navigation = (mode, history_index)
        self._notice("")
        self.backend.load(os.path.abspath(path))

    def open_target(self, path):
        """Un argumento de archivo muestra su carpeta; no ejecuta ese archivo."""
        if self.closed or self.backend.busy:
            return
        self.storage_places.cancel()
        self.file_dnd.cancel_pending()
        path = os.path.abspath(os.path.expanduser(path))
        self.intent_serial += 1
        serial = self.intent_serial
        file = Gio.File.new_for_path(path)

        def inspected(source, result, *_args):
            try:
                info = source.query_info_finish(result)
            except Exception as error:
                if not self.closed and serial == self.intent_serial:
                    self._error("No se pudo abrir la ruta. " + str(error))
                return
            if self.closed or serial != self.intent_serial:
                return
            if info.get_file_type() == Gio.FileType.DIRECTORY:
                self.navigate(path)
            else:
                self.pending_selection = {path}
                self.navigate(os.path.dirname(path))

        file.query_info_async(
            "standard::type", Gio.FileQueryInfoFlags.NONE,
            GLib.PRIORITY_DEFAULT, None, inspected, None,
        )

    def _path_activated(self, entry):
        path = entry.get_text()
        if path:
            self.tree.grab_focus()
            self.navigate(path)

    def go_back(self):
        if self.history_index > 0:
            index = self.history_index - 1
            self.navigate(self.history[index], "history", index)

    def go_forward(self):
        if self.history_index + 1 < len(self.history):
            index = self.history_index + 1
            self.navigate(self.history[index], "history", index)

    def go_up(self):
        if self.current_path:
            parent = os.path.dirname(self.current_path)
            if parent != self.current_path:
                self.navigate(parent)

    def refresh(self):
        if not self.closed and not self.backend.busy and self.current_path:
            self.navigate(self.current_path, "refresh")

    def _loaded(self, path, entries):
        if self.closed:
            return
        restore = set(self.pending_selection)
        self.pending_selection.clear()
        changed = path != self.current_path
        if not changed:
            restore.update(item["path"] for item in self.selected_entries())
        elif not restore and self.current_path and os.path.dirname(self.current_path) == path:
            restore.add(self.current_path)
        mode, index = self.pending_navigation or ("refresh", None)
        self.pending_navigation = None
        if mode == "history" and index is not None and 0 <= index < len(self.history):
            self.history_index = index
        elif not self.history or path != self.history[self.history_index]:
            self.history = self.history[:self.history_index + 1] + [path]
            self.history_index = len(self.history) - 1
        self.current_path = path
        self.path_entry.set_text(display_text(path))
        self.path_entry.set_tooltip_text(display_text(path))
        self.entries = entries  # El backend ya las ordena por nombre en segundo plano.
        self._update_place_active()

        self.populate_generation += 1
        generation = self.populate_generation
        if self.populate_source is not None:
            GLib.source_remove(self.populate_source)
            self.populate_source = None
        self.filling = True
        self.store.clear()
        if changed and self.search.get_text():
            self.search.set_text("")
        remaining = iter(self.entries)

        def fill():
            if self.closed or generation != self.populate_generation:
                return False
            for _ in range(150):
                try:
                    item = next(remaining)
                except StopIteration:
                    self.populate_source = None
                    if self.sort_key != "name" or self.sort_descending:
                        self._apply_order()
                    if restore:
                        self._restore_selection(restore)
                    self.filling = False
                    self._update_actions()
                    if (self._can_act() and not self.dialogs
                            and self.get_focus() not in (self.path_entry, self.search)):
                        self.tree.grab_focus()
                    self._update_status()
                    return False
                self.store.append(self._row_values(item))
            self._update_status()
            return True

        self.populate_source = GLib.idle_add(fill)
        self._update_actions()

    def _restore_selection(self, paths):
        # Los índices de la vista no coinciden con los del almacén si hay ocultos.
        first = True
        for row in self.filter_model:
            if row[0]["path"] not in paths:
                continue
            if first:
                self.tree.set_cursor(row.path)
                self.tree.scroll_to_cell(row.path, None, False, 0.0, 0.0)
                if len(paths) == 1:
                    return
                first = False
            else:
                self.tree.get_selection().select_path(row.path)

    def _sort_clicked(self, column, key):
        if not self._can_act():
            return
        self.sort_descending = self.sort_key == key and not self.sort_descending
        self.sort_key = key
        for header in self.tree.get_columns():
            header.set_sort_indicator(header == column)
        column.set_sort_order(Gtk.SortType.DESCENDING if self.sort_descending
                              else Gtk.SortType.ASCENDING)
        self._apply_order()
        self.tree.grab_focus()

    def _apply_order(self):
        # Reordenar el modelo conserva la selección; no se vuelve a leer el disco.
        entries = self.entries
        if len(entries) < 2:
            return
        if self.sort_key == "type":
            keys = [row[3].casefold() for row in self.store]
        elif self.sort_key == "name":
            keys = [filename_key(item) for item in entries]
        else:
            # Bytes y marca temporal reales, no el tamaño y la fecha formateados.
            keys = [item[self.sort_key] for item in entries]
        order = sorted(range(len(entries)), key=keys.__getitem__, reverse=self.sort_descending)
        order.sort(key=lambda i: not entries[i]["is_dir"])
        self.entries = [entries[i] for i in order]
        self.store.reorder(order)

    @staticmethod
    def _row_values(item):
        content_type = item.get("content_type")
        kind = "Archivo"
        if item["is_dir"]:
            kind = "Carpeta"
        elif content_type and content_type != "application/octet-stream":
            kind = Gio.content_type_get_description(content_type) or "Archivo"
        if item.get("is_symlink"):
            kind = "Enlace a carpeta" if item["is_dir"] else "Enlace"
        size = "—" if item["is_dir"] else GLib.format_size(max(0, int(item.get("size") or 0)))
        try:
            modified = datetime.fromtimestamp(item["mtime"]).strftime("%d/%m/%Y %H:%M")
        except (ValueError, TypeError, OverflowError, OSError):
            modified = "—"
        return [item, item.get("icon_name") or "text-x-generic-symbolic",
                display_text(item["display_name"]), display_text(kind), size, modified]

    def _loading_changed(self, loading):
        if self.closed:
            return
        self.loading = bool(loading)
        if not loading and self.pending_navigation is not None:
            self.pending_navigation = None
            self.pending_selection.clear()
            if self.current_path:
                self.path_entry.set_text(display_text(self.current_path))
        self._update_actions()
        self._update_status()

    def _operation_changed(self, busy, message):
        if self.closed:
            return
        if busy:
            self.storage_places.cancel()
            self.file_dnd.cancel_pending()
            self.operation_active = True
            self.operation_failed = False
            self._notice(message)
        else:
            self.operation_active = False
            self.file_dnd.operation_finished(not self.operation_failed)
            if not self.operation_failed:
                self._notice(message)
                if self.operation_kind == "move" and self.operation_clipboard == self.clipboard_paths:
                    self.clipboard_paths = []
                    self.clipboard_move = False
            elif self.operation_kind == "move" and self.operation_clipboard == self.clipboard_paths:
                # Tras un movimiento parcial sólo quedan pendientes los orígenes
                # que aún existen; lexists incluye los enlaces simbólicos rotos.
                previous_count = len(self.clipboard_paths)
                self.clipboard_paths = [path for path in self.clipboard_paths if os.path.lexists(path)]
                if not self.clipboard_paths:
                    self.clipboard_move = False
                if len(self.clipboard_paths) != previous_count:
                    self._notice(
                        self.message.get_text()
                        + f" Quedan {len(self.clipboard_paths)} elementos pendientes en el portapapeles.",
                        True,
                    )
            self.operation_kind = None
            self.operation_clipboard = None
        self._update_actions()
        self._update_status()

    def _backend_error(self, message):
        if self.operation_active:
            self.operation_failed = True
        self._error(message)

    def _error(self, message):
        if self.closed:
            return
        self._notice(message, True)
        print(display_text(message), file=sys.stderr, flush=True)

    def _notice(self, message, error=False):
        self.message.set_text(display_text(message))
        self.message.set_visible(bool(message))
        context = self.message.get_style_context()
        if error:
            context.add_class("error")
        else:
            context.remove_class("error")

    def _visible(self, model, tree_iter, _data=None):
        item = model[tree_iter][0]
        if item.get("is_hidden") and not self.hidden_button.get_active():
            return False
        return self.search.get_text().strip().casefold() in item["display_name"].casefold()

    def _refilter(self):
        if not hasattr(self, "filter_model") or self.closed:
            return
        self.filter_model.refilter()
        self._selection_changed()

    def _stop_search(self, *_args):
        self.search.set_text("")
        self.tree.grab_focus()

    def selected_entries(self):
        model, paths = self.tree.get_selection().get_selected_rows()
        return [model[path][0] for path in paths]

    def _selection_changed(self):
        if hasattr(self, "backend") and not self.closed and not self.filling:
            self._update_actions()
            self._update_status()

    def _update_actions(self):
        busy = self.backend.busy
        ready = bool(self.current_path and not busy and not self.loading and not self.filling)
        self.new_button.set_sensitive(ready)
        self.terminal_button.set_sensitive(ready)
        self.add_place_button.set_sensitive(ready and not self.bookmarks_busy)
        self.back_button.set_sensitive(not busy and self.history_index > 0)
        self.forward_button.set_sensitive(not busy and self.history_index + 1 < len(self.history))
        self.up_button.set_sensitive(not busy and bool(self.current_path) and self.current_path != "/")
        self.path_entry.set_sensitive(not busy)
        self.refresh_button.set_sensitive(not busy and bool(self.current_path))
        self.tree.set_sensitive(not busy and not self.loading and not self.filling)
        for widget in self.place_buttons.values():
            widget.set_sensitive(not busy)
        for widget in self.storage_buttons.values():
            widget.set_sensitive(not busy)
        for widget in self.bookmark_buttons.values():
            widget.set_sensitive(not busy)
        if busy or self.loading or self.filling:
            self.spinner.start()
        else:
            self.spinner.stop()

    def _update_status(self):
        if self.backend.busy:
            text = "Operación en curso…"
        elif self.loading or self.filling:
            text = "Cargando carpeta…"
        else:
            shown = self.filter_model.iter_n_children(None)
            count = len(self.selected_entries())
            text = f"{shown} de {len(self.entries)} elementos"
            if shown == 0:
                text += " · Sin coincidencias" if self.search.get_text() else " · Carpeta vacía o elementos ocultos"
            if count:
                text += f" · {count} seleccionados"
            if self.clipboard_paths:
                action = "para mover" if self.clipboard_move else "para copiar"
                text += f" · {len(self.clipboard_paths)} {action}"
        self.status.set_text(text)

    def _can_act(self):
        return bool(not self.closed and self.current_path and not self.backend.busy
                    and not self.loading and not self.filling)

    def _row_activated(self, _tree, path, _column):
        if self._can_act():
            self._open_entry(self.filter_model[path][0])

    def _open_selected(self):
        if self._can_act():
            entries = self.selected_entries()
            if len(entries) == 1:
                self._open_entry(entries[0])

    def open_terminal(self):
        if not self._can_act():
            return
        try:
            launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.NONE)
            launcher.set_cwd(self.current_path)
            launcher.spawnv(["alacritty", "--working-directory", self.current_path])
        except GLib.Error as error:
            self._error("No se pudo abrir Alacritty en esta carpeta. " + str(error))

    def _open_entry(self, item):
        if item["is_dir"]:
            self.navigate(item["path"])
            return

        def launched(_source, result, *_args):
            try:
                Gio.AppInfo.launch_default_for_uri_finish(result)
            except Exception as error:
                if not self.closed:
                    self._error("No se pudo abrir el archivo. " + str(error))

        try:
            uri = Gio.File.new_for_path(item["path"]).get_uri()
            context = self.get_display().get_app_launch_context()
            Gio.AppInfo.launch_default_for_uri_async(uri, context, None, launched, None)
        except Exception as error:
            self._error("No se pudo abrir el archivo. " + str(error))

    def copy_selected(self, move=False):
        if not self._can_act():
            return
        paths = [item["path"] for item in self.selected_entries()]
        if paths:
            self.clipboard_paths = paths
            self.clipboard_move = bool(move)
            self._notice("Selección preparada. Abre la carpeta de destino y pulsa Ctrl+V.")
            self._update_actions()
            self._update_status()

    def paste(self):
        if not self._can_act() or not self.clipboard_paths:
            return
        self.operation_kind = "move" if self.clipboard_move else "copy"
        self.operation_clipboard = list(self.clipboard_paths)
        self.backend.transfer(list(self.clipboard_paths), self.current_path, move=self.clipboard_move)

    def _name_dialog(self, title, initial, action):
        dialog = Gtk.Dialog(title=title, transient_for=self, modal=True, destroy_with_parent=True)
        dialog.get_style_context().add_class("file-dialog")
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Aceptar", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        area = dialog.get_content_area()
        area.set_spacing(10)
        area.set_margin_top(18)
        area.set_margin_bottom(18)
        area.set_margin_start(18)
        area.set_margin_end(18)
        area.pack_start(label(title, "section-title"), False, False, 0)
        entry = Gtk.Entry()
        entry.set_text(display_text(initial))
        entry.set_width_chars(35)
        entry.set_activates_default(True)
        area.pack_start(entry, False, False, 0)
        error = label("", "error")
        error.set_no_show_all(True)
        area.pack_start(error, False, False, 0)
        self.dialogs.add(dialog)
        dialog.connect("destroy", lambda *_: self.dialogs.discard(dialog))

        def response(widget, answer):
            if answer == Gtk.ResponseType.OK:
                name = entry.get_text()
                if not name or name in (".", "..") or "/" in name or "\x00" in name:
                    error.set_text("Escribe un nombre válido sin barras.")
                    error.show()
                    return
                widget.destroy()
                if not self.closed and not self.backend.busy:
                    action(name)
            else:
                widget.destroy()

        dialog.connect("response", response)
        dialog.show_all()
        entry.grab_focus()
        entry.select_region(0, -1)
        return dialog

    def new_folder(self):
        if self._can_act():
            directory = self.current_path
            self._name_dialog("Nueva carpeta", "Carpeta nueva", lambda name: self.backend.mkdir(directory, name))

    def rename_selected(self):
        entries = self.selected_entries()
        if self._can_act() and len(entries) == 1:
            item = entries[0]
            self._name_dialog("Renombrar", item["name"], lambda name: self.backend.rename(item["path"], name))

    def trash_selected(self):
        entries = self.selected_entries()
        if not self._can_act() or not entries:
            return
        paths = [item["path"] for item in entries]
        dialog = Gtk.MessageDialog(
            transient_for=self, modal=True, destroy_with_parent=True,
            message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
            text=f"¿Enviar {len(paths)} elemento(s) a la papelera?",
        )
        dialog.get_style_context().add_class("file-dialog")
        names = [display_text(item["display_name"]) for item in entries[:5]]
        if len(entries) > 5:
            names.append(f"… y {len(entries) - 5} más")
        dialog.format_secondary_text("\n".join(names))
        dialog.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dialog.add_button("Enviar a la papelera", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        self.dialogs.add(dialog)
        dialog.connect("destroy", lambda *_: self.dialogs.discard(dialog))

        def response(widget, answer):
            widget.destroy()
            if answer == Gtk.ResponseType.OK and not self.closed and not self.backend.busy:
                self.backend.trash(paths)

        dialog.connect("response", response)
        dialog.show_all()
        return dialog

    def _context_menu(self, tree, event):
        if (event.button != 3 or event.type != Gdk.EventType.BUTTON_PRESS
                or event.window != tree.get_bin_window() or not self._can_act()):
            return False
        tree.grab_focus()
        hit = tree.get_path_at_pos(int(event.x), int(event.y))
        selection = tree.get_selection()
        if hit:
            path = hit[0]
            if not selection.path_is_selected(path):
                selection.unselect_all()
                selection.select_path(path)
        else:
            selection.unselect_all()
        count = len(self.selected_entries())
        menu = Gtk.Menu()
        actions = (
            ("Abrir", self._open_selected, count == 1),
            ("Copiar", lambda: self.copy_selected(False), count > 0),
            ("Cortar", lambda: self.copy_selected(True), count > 0),
            ("Pegar", self.paste, bool(self.clipboard_paths)),
            ("Renombrar", self.rename_selected, count == 1),
            ("Enviar a la papelera", self.trash_selected, count > 0),
            ("Nueva carpeta", self.new_folder, True),
        )
        for text, action, sensitive in actions:
            item = Gtk.MenuItem(label=text)
            item.set_sensitive(sensitive)
            item.connect("activate", lambda _item, fn=action: fn())
            menu.append(item)
        menu.attach_to_widget(tree, None)
        menu.connect("selection-done", lambda widget: widget.destroy())
        menu.show_all()
        menu.popup_at_pointer(event)
        return True

    def _key_pressed(self, _window, event):
        key = Gdk.keyval_to_lower(event.keyval)
        ctrl = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(event.state & Gdk.ModifierType.MOD1_MASK)
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if ctrl and key in (Gdk.KEY_l, Gdk.KEY_f):
            entry = self.path_entry if key == Gdk.KEY_l else self.search
            entry.grab_focus()
            entry.select_region(0, -1)
            return True
        if ctrl and key in (Gdk.KEY_q, Gdk.KEY_w):
            self.request_close()
            return True
        focus = self.get_focus()
        if key == Gdk.KEY_Escape and focus is self.path_entry:
            self.path_entry.set_text(display_text(self.current_path or ""))
            self.tree.grab_focus()
            return True
        if key == Gdk.KEY_Down and focus is self.search and self._can_act():
            self._refilter()
            if self.filter_model.iter_n_children(None):
                self.tree.grab_focus()
                self.tree.set_cursor(Gtk.TreePath.new_first())
            return True
        if isinstance(focus, (Gtk.Entry, Gtk.TextView)):
            return False
        if ctrl and key == Gdk.KEY_h:
            self.hidden_button.set_active(not self.hidden_button.get_active())
        elif ctrl and shift and key == Gdk.KEY_n:
            self.new_folder()
        elif ctrl and key == Gdk.KEY_d:
            self.add_bookmark()
        elif ctrl and key == Gdk.KEY_c:
            self.copy_selected(False)
        elif ctrl and key == Gdk.KEY_x:
            self.copy_selected(True)
        elif ctrl and key == Gdk.KEY_v:
            self.paste()
        elif ctrl and key == Gdk.KEY_a:
            self.tree.get_selection().select_all()
        elif key == Gdk.KEY_F5 or (ctrl and key == Gdk.KEY_r):
            self.refresh()
        elif key == Gdk.KEY_F2:
            self.rename_selected()
        elif key in (Gdk.KEY_Delete, Gdk.KEY_KP_Delete) and not shift:
            self.trash_selected()
        elif alt and key == Gdk.KEY_Left:
            self.go_back()
        elif alt and key == Gdk.KEY_Right:
            self.go_forward()
        elif (alt and key == Gdk.KEY_Up) or (
                key == Gdk.KEY_BackSpace and focus is self.tree and not (alt or ctrl or shift)):
            self.go_up()
        elif key == Gdk.KEY_Escape and focus is self.tree:
            if self.search.get_text():
                self._stop_search()
            else:
                self.tree.get_selection().unselect_all()
        elif key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            if focus is not self.tree:
                return False
            self._open_selected()
        else:
            return False
        return True

    def request_close(self):
        if self.backend.busy:
            self._notice("Espera a que termine la operación antes de cerrar.")
            return False
        self.destroy()
        return True

    def _delete_event(self, *_args):
        if self.backend.busy:
            self._notice("Espera a que termine la operación antes de cerrar.")
            return True
        return False

    def _destroyed(self, *_args):
        if self.closed:
            return
        self.closed = True
        self.file_dnd.close()
        self.storage_places.close()
        self.bookmark_worker.shutdown(wait=False, cancel_futures=True)
        self.intent_serial += 1
        self.populate_generation += 1
        if self.populate_source is not None:
            GLib.source_remove(self.populate_source)
            self.populate_source = None
        for dialog in list(self.dialogs):
            dialog.destroy()
        self.backend.close()


class FileManagerApplication(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="org.wildfly.Files", flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.window = None
        self.css_loaded = False

    def _ensure_window(self):
        if self.window is None:
            css_error = None
            if not self.css_loaded:
                try:
                    load_css()
                    self.css_loaded = True
                except Exception as error:
                    css_error = "No se pudo cargar style.css. " + str(error)
            window = FileManagerWindow(self)
            self.window = window
            window.connect("destroy", self._window_destroyed)
            window.show_all()
            if css_error:
                window._error(css_error)
        return self.window

    def do_activate(self):
        window = self._ensure_window()
        window.present()
        if window.current_path is None and not window.loading:
            window.navigate(str(Path.home()))

    def do_open(self, files, _n_files, _hint):
        window = self._ensure_window()
        window.present()
        if files:
            path = files[0].get_path()
            if path is None:
                window._error("Esta versión abre rutas locales del equipo.")
            else:
                window.open_target(path)

    def _window_destroyed(self, window):
        if self.window is window:
            self.window = None


if __name__ == "__main__":
    raise SystemExit(FileManagerApplication().run(sys.argv))
