"""Accesos personales persistentes; estas operaciones se ejecutan en un worker.

El módulo sólo guarda nombres y rutas. Nunca crea, borra ni mueve la carpeta
referenciada. La interfaz comprueba con Gio que la ruta elegida sea una carpeta.
"""

from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import tempfile
import uuid


MAX_BOOKMARKS = 128
MAX_BYTES = 256 * 1024


class BookmarkError(ValueError):
    """Error que puede mostrarse directamente en la interfaz."""


def _name(value):
    if not isinstance(value, str):
        raise BookmarkError("Escribe un nombre para el acceso.")
    value = value.strip()
    if not value or len(value) > 80 or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise BookmarkError("El nombre debe tener entre 1 y 80 caracteres, sin saltos de línea.")
    return value


def _path(value):
    if not isinstance(value, (str, os.PathLike)):
        raise BookmarkError("El acceso necesita la ruta de una carpeta local.")
    value = os.fspath(value)
    if not isinstance(value, str) or not value or len(value) > 4096 or "\x00" in value:
        raise BookmarkError("La ruta del acceso no es válida.")
    value = os.path.expanduser(value)
    if not os.path.isabs(value):
        raise BookmarkError("Usa una ruta local absoluta, por ejemplo /home/usuario/Documentos.")
    return os.path.normpath(value)


class BookmarkStore:
    """load/add/rename/remove devuelven dicts independientes con id, name y path."""

    def __init__(self, path=None):
        if path is None:
            config = os.environ.get("XDG_CONFIG_HOME", "")
            root = Path(config) if os.path.isabs(config) else Path.home() / ".config"
            path = root / "wild-file-manager" / "bookmarks.json"
        self.path = Path(_path(path))

    def load(self):
        try:
            with self.path.open("rb") as file:
                raw = file.read(MAX_BYTES + 1)
        except FileNotFoundError:
            return []
        except OSError as error:
            raise BookmarkError(f"No se pudieron leer los accesos: {error}") from error
        try:
            if len(raw) > MAX_BYTES:
                raise ValueError("Archivo demasiado grande")
            data = json.loads(raw.decode("utf-8"))
            if (not isinstance(data, dict) or set(data) != {"version", "bookmarks"}
                    or type(data["version"]) is not int or data["version"] != 1
                    or not isinstance(data["bookmarks"], list)
                    or len(data["bookmarks"]) > MAX_BOOKMARKS):
                raise ValueError("Formato desconocido")
            items, identities, paths = [], set(), set()
            for item in data["bookmarks"]:
                if not isinstance(item, dict) or set(item) != {"id", "name", "path"}:
                    raise ValueError("Acceso incompleto")
                identity = item["id"]
                if not isinstance(identity, str) or not re.fullmatch(r"[0-9a-f]{32}", identity):
                    raise ValueError("Identificador no válido")
                name, path = _name(item["name"]), _path(item["path"])
                if identity in identities or path in paths:
                    raise ValueError("Acceso duplicado")
                identities.add(identity)
                paths.add(path)
                items.append({"id": identity, "name": name, "path": path})
            return items
        except (ValueError, TypeError, UnicodeError, RecursionError) as error:
            raise BookmarkError(
                f"El archivo de accesos no es válido. Se conserva sin modificar: {self.path}"
            ) from error

    @contextmanager
    def _locked(self):
        """Serializa cambios incluso si otra instancia escribe al mismo tiempo."""
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            lock_path = self.path.with_name(self.path.name + ".lock")
            descriptor = os.open(lock_path, os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            try:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError as error:
                    raise BookmarkError(
                        "Otro proceso está guardando los accesos. Vuelve a intentarlo."
                    ) from error
                yield
            finally:
                os.close(descriptor)
        except OSError as error:
            raise BookmarkError(f"No se pudieron guardar los accesos: {error}") from error

    def _save(self, items):
        data = json.dumps({"version": 1, "bookmarks": items}, ensure_ascii=True, indent=2) + "\n"
        if len(data.encode("utf-8")) > MAX_BYTES:
            raise BookmarkError("Los accesos guardados ocupan demasiado espacio. Acorta sus nombres o rutas.")
        temporary = None
        try:
            descriptor, temporary = tempfile.mkstemp(prefix=".bookmarks-", suffix=".tmp", dir=self.path.parent)
            with os.fdopen(descriptor, "w", encoding="utf-8") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass

    def add(self, name, path):
        name, path = _name(name), _path(path)
        with self._locked():
            items = self.load()
            if any(item["path"] == path for item in items):
                raise BookmarkError("Esa carpeta ya tiene un acceso guardado.")
            if len(items) >= MAX_BOOKMARKS:
                raise BookmarkError(f"Ya tienes {MAX_BOOKMARKS} accesos. Quita alguno antes de añadir otro.")
            items.append({"id": uuid.uuid4().hex, "name": name, "path": path})
            self._save(items)
            return items

    def rename(self, bookmark_id, name):
        name = _name(name)
        with self._locked():
            items = self.load()
            for item in items:
                if item["id"] == bookmark_id:
                    item["name"] = name
                    self._save(items)
                    return items
            raise BookmarkError("El acceso ya no existe. Vuelve a abrir el gestor para actualizar la lista.")

    def remove(self, bookmark_id):
        with self._locked():
            items = self.load()
            remaining = [item for item in items if item["id"] != bookmark_id]
            if len(remaining) == len(items):
                raise BookmarkError("El acceso ya no existe. Vuelve a abrir el gestor para actualizar la lista.")
            self._save(remaining)
            return remaining
