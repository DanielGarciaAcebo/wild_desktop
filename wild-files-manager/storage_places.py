"""Accesos a discos por su nombre; se consultan o montan sólo al pulsarlos."""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gio, GLib, Gtk


class StoragePlaces:
    """on_open(nombre, ruta), on_error(mensaje) y on_status(mensaje)."""

    def __init__(self, parent, on_open, on_error, on_status=None, monitor=None):
        self.parent = parent
        self.on_open = on_open
        self.on_error = on_error
        self.on_status = on_status or (lambda _message: None)
        self.monitor = monitor if monitor is not None else Gio.VolumeMonitor.get()
        self.closed = False
        self._generation = 0
        self._cancellable = None
        self._mount_operation = None
        self._label = None

    def _matches(self, label):
        """Une las vistas mount/volume del mismo montaje sin elegir por orden."""
        wanted = label.casefold()
        found = []

        def add(kind, obj):
            if not any(old_kind == kind and old_obj == obj for old_kind, old_obj in found):
                found.append((kind, obj))

        for mount in self.monitor.get_mounts():
            if mount.get_name().casefold() == wanted:
                add("mount", mount)
        for volume in self.monitor.get_volumes():
            if volume.get_name().casefold() == wanted:
                mount = volume.get_mount()
                add("mount", mount) if mount is not None else add("volume", volume)
        return found

    def open(self, label, fallback_path=None):
        if self.closed:
            return
        if self._label == label and self._cancellable is not None:
            return
        self.cancel()
        generation = self._generation
        self._label = label
        self._cancellable = Gio.Cancellable()
        self.on_status(f"Buscando «{label}»…")
        try:
            matches = self._matches(label)
            if len(matches) > 1:
                self._fail(
                    generation,
                    f"Hay varios discos llamados «{label}». "
                    "Abre su ruta concreta con Ctrl+L para elegir el correcto.",
                )
            elif matches:
                kind, item = matches[0]
                if kind == "mount":
                    self._open_mount(generation, label, item)
                else:
                    self._mount(generation, label, item)
            elif fallback_path is not None:
                self._fallback(generation, label, fallback_path)
            else:
                self._fail(
                    generation,
                    f"No se encuentra un disco llamado «{label}». "
                    "Comprueba que esté conectado y que ese sea su nombre en el sistema.",
                )
        except Exception as error:
            self._fail(generation, f"No se pudo abrir «{label}». {error}")

    def _current(self, generation):
        return not self.closed and generation == self._generation and self._cancellable is not None

    def _finish(self):
        self._cancellable = None
        self._mount_operation = None
        self._label = None

    def _fail(self, generation, message):
        if self._current(generation):
            self._finish()
            self.on_error(message)

    def _open_mount(self, generation, label, mount):
        if not self._current(generation):
            return
        path = mount.get_root().get_path()
        if path is None:
            self._fail(generation, f"«{label}» no ofrece una ruta local que este gestor pueda abrir.")
            return
        self._finish()
        self.on_open(label, path)

    def _mount(self, generation, label, volume):
        if not volume.can_mount():
            self._fail(generation, f"El sistema no permite montar «{label}» desde este acceso.")
            return
        operation = Gtk.MountOperation.new(self.parent)
        self._mount_operation = operation
        self.on_status(f"Montando «{label}»…")

        def mounted(source, result, *_args):
            error = None
            try:
                source.mount_finish(result)
            except Exception as failure:
                error = failure
            if not self._current(generation):
                return
            if error is not None:
                already_mounted = isinstance(error, GLib.Error) and error.matches(
                    Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED
                )
                if not already_mounted:
                    self._fail(generation, f"No se pudo montar «{label}». {error}")
                    return
            mount = source.get_mount()
            if mount is None:
                self._fail(generation, f"«{label}» aún no ofrece una carpeta montada. Vuelve a pulsar su acceso.")
                return
            self._open_mount(generation, label, mount)

        volume.mount(
            Gio.MountMountFlags.NONE, operation, self._cancellable, mounted, None
        )

    def _fallback(self, generation, label, path):
        file = Gio.File.new_for_path(str(path))

        def checked(source, result, *_args):
            error, info = None, None
            try:
                info = source.query_info_finish(result)
            except Exception as failure:
                error = failure
            if not self._current(generation):
                return
            if error is not None:
                self._fail(
                    generation,
                    f"No se encuentra «{label}» como disco y no se puede abrir {path}. {error}",
                )
            elif info.get_file_type() != Gio.FileType.DIRECTORY:
                self._fail(generation, f"El acceso {path} no es una carpeta.")
            else:
                self._finish()
                self.on_open(label, str(path))

        file.query_info_async(
            "standard::type", Gio.FileQueryInfoFlags.NONE, GLib.PRIORITY_DEFAULT,
            self._cancellable, checked, None,
        )

    def cancel(self):
        self._generation += 1
        cancellable, operation = self._cancellable, self._mount_operation
        self._finish()
        if cancellable is not None:
            cancellable.cancel()
        if operation is not None:
            # Cierra también cualquier diálogo de credenciales del montaje.
            operation.emit("aborted")

    def close(self):
        if not self.closed:
            self.cancel()
            self.closed = True

