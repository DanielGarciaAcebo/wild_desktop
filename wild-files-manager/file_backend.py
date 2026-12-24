"""Archivos locales: trabajo en segundo plano, sin sobrescritura ni borrado definitivo.

Las copias recursivas usan descriptores y O_NOFOLLOW para no recorrer enlaces.
Entre discos, mover copia y verifica antes de retirar el origen. No es una
transacción: ante cambios concurrentes conserva los datos y comunica las rutas.
Los callbacks se entregan siempre en el contexto principal de GLib.
"""

from concurrent.futures import ThreadPoolExecutor
import ctypes
import errno
import hashlib
import mimetypes
import os
import re
import shutil
import stat
import threading
import uuid

from gi.repository import Gio, GLib


# Linux ofrece el renombrado sin reemplazo como operación atómica. Una
# comprobación exists() seguida de rename() podría pisar un archivo concurrente.
_libc = ctypes.CDLL(None, use_errno=True)
_rename_noreplace = getattr(_libc, "renameat2", None)
if _rename_noreplace is not None:
    _rename_noreplace.argtypes = [
        ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint,
    ]
    _rename_noreplace.restype = ctypes.c_int


class FileOperationError(Exception):
    pass


def display_text(value):
    """GTK necesita UTF-8 válido; la ruta original nunca se transforma."""
    return str(value).encode("utf-8", "replace").decode("utf-8")


def local_path(path):
    path = os.fspath(path)
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if not path or "\x00" in path:
        raise FileOperationError("Introduce una ruta local válida.")
    if path.startswith(("file://", "smb://", "sftp://", "trash://")):
        raise FileOperationError("Usa una ruta local, por ejemplo /home/usuario/Documentos.")
    return os.path.abspath(os.path.expanduser(path))


def valid_name(name):
    if (not isinstance(name, str) or not name or name in (".", "..")
            or "/" in name or "\x00" in name):
        raise FileOperationError("Escribe un nombre, sin barras ni rutas completas.")
    return name


def error_message(error):
    if isinstance(error, FileOperationError):
        return str(error)
    if isinstance(error, FileExistsError):
        return "Ya existe un archivo o una carpeta con ese nombre. No se ha sobrescrito."
    if isinstance(error, PermissionError):
        return "No tienes permiso para realizar esta operación en esa carpeta."
    if isinstance(error, FileNotFoundError):
        return "El archivo o la carpeta ya no está disponible."
    if isinstance(error, NotADirectoryError):
        return "La ruta indicada no es una carpeta."
    if isinstance(error, GLib.Error):
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.EXISTS):
            return "Ya existe un archivo o una carpeta con ese nombre. No se ha sobrescrito."
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.PERMISSION_DENIED):
            return "No tienes permiso para realizar esta operación en esa carpeta."
        if error.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_FOUND):
            return "El archivo o la carpeta ya no está disponible."
    return display_text(error)


def _icon_for(content_type, is_dir, broken_link):
    if broken_link:
        return "emblem-unreadable-symbolic"
    if is_dir:
        return "folder-symbolic"
    if content_type.startswith("image/"):
        return "image-x-generic-symbolic"
    if content_type.startswith("audio/"):
        return "audio-x-generic-symbolic"
    if content_type.startswith("video/"):
        return "video-x-generic-symbolic"
    if content_type == "application/pdf":
        return "application-pdf-symbolic"
    if any(value in content_type for value in ("zip", "compressed", "x-tar", "gzip")):
        return "package-x-generic-symbolic"
    return "text-x-generic-symbolic"


def filename_key(item):
    """Orden natural: foto2 antes que foto10, incluso si hay varios números."""
    parts = re.split(r"([0-9]+)", item["display_name"].casefold())
    return tuple(int(part) if i % 2 else part for i, part in enumerate(parts)), item["name"]


def read_directory(path, canceled=None):
    """Devuelve metadatos, incluidos ocultos; la interfaz aplica los filtros."""
    result = []
    with os.scandir(path) as directory:
        for item in directory:
            if canceled is not None and canceled.is_set():
                return None
            try:
                own_stat = item.stat(follow_symlinks=False)
            except FileNotFoundError:
                continue
            is_link = stat.S_ISLNK(own_stat.st_mode)
            broken_link = False
            target_stat = own_stat
            if is_link:
                try:
                    target_stat = item.stat(follow_symlinks=True)
                except OSError:
                    broken_link = True
            is_dir = stat.S_ISDIR(target_stat.st_mode)
            content_type = "inode/directory" if is_dir else (
                mimetypes.guess_type(item.name)[0] or "application/octet-stream"
            )
            result.append({
                "path": os.path.join(path, item.name),
                "name": item.name,
                "display_name": display_text(item.name),
                "is_dir": is_dir,
                "is_symlink": is_link,
                "is_hidden": item.name.startswith("."),
                "size": target_stat.st_size if not is_dir else 0,
                "mtime": target_stat.st_mtime,
                "content_type": content_type,
                "icon_name": _icon_for(content_type, is_dir, broken_link),
            })
    result.sort(key=lambda item: (not item["is_dir"], filename_key(item)))
    return result


def _source_paths(paths):
    if isinstance(paths, (str, bytes, os.PathLike)):
        paths = [paths]
    sources = list(dict.fromkeys(local_path(path) for path in paths))
    if not sources:
        raise FileOperationError("Selecciona al menos un archivo o una carpeta.")
    for path in sources:
        if os.path.dirname(path) == path:
            raise FileOperationError("No se puede operar sobre la raíz del sistema.")
        os.lstat(path)  # Los enlaces rotos también son archivos seleccionables.
    # Si se seleccionan una carpeta y un descendiente, procesa sólo la carpeta.
    return [path for path in sources if not any(
        other != path and not os.path.islink(other) and os.path.isdir(other)
        and os.path.commonpath((other, path)) == other
        for other in sources
    )]


def _transfer_plan(paths, destination):
    sources = _source_paths(paths)
    destination = local_path(destination)
    if not os.path.isdir(destination):
        raise FileOperationError("El destino no es una carpeta disponible.")
    real_destination = os.path.realpath(destination)
    targets = set()
    plan = []
    for source in sources:
        source_stat = os.lstat(source)
        if stat.S_ISDIR(source_stat.st_mode):
            real_source = os.path.realpath(source)
            if os.path.commonpath((real_source, real_destination)) == real_source:
                raise FileOperationError("No puedes copiar o mover una carpeta dentro de sí misma.")
        target = os.path.join(destination, os.path.basename(source))
        if target in targets:
            raise FileOperationError("Hay dos elementos con el mismo nombre en la selección.")
        if os.path.lexists(target):
            raise FileOperationError(
                f"Ya existe «{display_text(os.path.basename(target))}» en el destino. "
                "No se ha sobrescrito."
            )
        targets.add(target)
        plan.append((source, target))
    return plan


def _same_object(expected, actual):
    return (expected.st_dev, expected.st_ino, stat.S_IFMT(expected.st_mode)) == (
        actual.st_dev, actual.st_ino, stat.S_IFMT(actual.st_mode)
    )


def _unchanged(expected, actual, renamed=False):
    fields = ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_nlink")
    return all(getattr(expected, field) == getattr(actual, field) for field in fields) and (
        renamed or expected.st_ctime_ns == actual.st_ctime_ns
    )


def _mount_id(fd):
    # st_dev no distingue un bind mount de otra ruta del mismo disco.
    try:
        with open(f"/proc/self/fdinfo/{fd}", encoding="ascii") as info:
            for line in info:
                if line.startswith("mnt_id:"):
                    return int(line.split()[1])
    except (OSError, ValueError):
        pass
    raise FileOperationError("No se pueden comprobar los montajes del origen. Usa Copiar.")


def _xattrs(fd, name=None):
    # /proc mantiene fijo el padre también para los enlaces, cuyo O_PATH no
    # admite fgetxattr. follow_symlinks=False consulta el propio enlace.
    target = fd if name is None else f"/proc/self/fd/{fd}/{name}"
    options = {} if name is None else {"follow_symlinks": False}
    try:
        return {key: os.getxattr(target, key, **options)
                for key in os.listxattr(target, **options)}
    except OSError as error:
        if error.errno in (errno.ENOTSUP, errno.EOPNOTSUPP):
            return {}
        raise


def _preserve_xattrs(fd, attributes, name=None):
    target = fd if name is None else f"/proc/self/fd/{fd}/{name}"
    options = {} if name is None else {"follow_symlinks": False}
    try:
        for key, value in attributes.items():
            os.setxattr(target, key, value, **options)
        copied = _xattrs(fd, name)
        if any(copied.get(key) != value for key, value in attributes.items()):
            raise OSError("atributos no conservados")
    except OSError as error:
        raise FileOperationError(
            "El destino no permite conservar los atributos extendidos o permisos ACL. "
            "El origen no se ha retirado; puedes usar Copiar."
        ) from error


class _HashingReader:
    def __init__(self, reader):
        self.reader = reader
        self.digest = hashlib.sha256()

    def read(self, size=-1):
        data = self.reader.read(size)
        self.digest.update(data)
        return data


def _copy_at(source_parent, source_name, target_parent, target_name, ancestors,
             checked=False, mount_id=None):
    """Copiar exclusivamente y sin recorrer enlaces, incluso si cambia una entrada."""
    source_stat = os.stat(source_name, dir_fd=source_parent, follow_symlinks=False)
    mode = source_stat.st_mode
    node = {"stat": source_stat}
    if stat.S_ISLNK(mode):
        link_target = os.readlink(source_name, dir_fd=source_parent)
        if checked:
            node["xattrs"] = _xattrs(source_parent, source_name)
        os.symlink(link_target, target_name, dir_fd=target_parent)
        if checked:
            _preserve_xattrs(target_parent, node["xattrs"], target_name)
            after = os.stat(source_name, dir_fd=source_parent, follow_symlinks=False)
            if not _unchanged(source_stat, after):
                raise FileOperationError("El origen ha cambiado durante la copia.")
        node["link"] = link_target
        return node if checked else None
    if stat.S_ISDIR(mode):
        identity = (source_stat.st_dev, source_stat.st_ino)
        if identity in ancestors:
            raise FileOperationError("La carpeta contiene un ciclo de montajes; se ha detenido la copia.")
        source_fd = os.open(source_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=source_parent)
        try:
            if not _same_object(source_stat, os.fstat(source_fd)):
                raise FileOperationError("El origen ha cambiado durante la copia.")
            if checked:
                actual_mount = _mount_id(source_fd)
                if mount_id is not None and actual_mount != mount_id:
                    raise FileOperationError("El origen contiene otro montaje. Usa Copiar para conservarlo.")
                mount_id = actual_mount
                node["mount"] = mount_id
                node["xattrs"] = _xattrs(source_fd)
            os.mkdir(target_name, mode=0o700, dir_fd=target_parent)
            target_fd = os.open(target_name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=target_parent)
            try:
                if checked:
                    node["children"] = {}
                with os.scandir(source_fd) as directory:
                    for entry in directory:
                        child_node = _copy_at(
                            source_fd, entry.name, target_fd, entry.name,
                            ancestors | {identity}, checked, mount_id,
                        )
                        if checked:
                            node["children"][entry.name] = child_node
                if checked and not _unchanged(source_stat, os.fstat(source_fd)):
                    raise FileOperationError("El origen ha cambiado durante la copia.")
                os.fchmod(target_fd, stat.S_IMODE(mode) & 0o777)
                if checked:
                    _preserve_xattrs(target_fd, node["xattrs"])
                os.utime(target_fd, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
            finally:
                os.close(target_fd)
        finally:
            os.close(source_fd)
        return node if checked else None
    if not stat.S_ISREG(mode):
        raise FileOperationError("No se copian sockets, tuberías ni archivos especiales.")
    if checked and source_stat.st_nlink != 1:
        raise FileOperationError("El origen contiene enlaces duros que este movimiento no conserva. Usa Copiar.")
    source_fd = os.open(source_name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                        dir_fd=source_parent)
    try:
        if not _same_object(source_stat, os.fstat(source_fd)):
            raise FileOperationError("El origen ha cambiado durante la copia.")
        if checked:
            actual_mount = _mount_id(source_fd)
            if mount_id is not None and actual_mount != mount_id:
                raise FileOperationError("El origen contiene otro montaje. Usa Copiar para conservarlo.")
            node["mount"] = actual_mount
            node["xattrs"] = _xattrs(source_fd)
        target_fd = os.open(target_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                            0o600, dir_fd=target_parent)
        try:
            with os.fdopen(source_fd, "rb", closefd=False) as source_file:
                with os.fdopen(target_fd, "wb", closefd=False) as target_file:
                    reader = _HashingReader(source_file) if checked else source_file
                    shutil.copyfileobj(reader, target_file, 1024 * 1024)
                    target_file.flush()
                    if checked:
                        node["digest"] = reader.digest.digest()
                        os.fsync(target_fd)
            if checked and not _unchanged(source_stat, os.fstat(source_fd)):
                raise FileOperationError("El origen ha cambiado durante la copia.")
            os.fchmod(target_fd, stat.S_IMODE(mode) & 0o777)
            if checked:
                _preserve_xattrs(target_fd, node["xattrs"])
            os.utime(target_fd, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        finally:
            os.close(target_fd)
    finally:
        os.close(source_fd)
    return node if checked else None


def copy_path(source, target):
    source_parent = os.open(os.path.dirname(source), os.O_RDONLY | os.O_DIRECTORY)
    try:
        target_parent = os.open(os.path.dirname(target), os.O_RDONLY | os.O_DIRECTORY)
        try:
            target_stat = os.fstat(target_parent)
            _copy_at(source_parent, os.path.basename(source), target_parent,
                     os.path.basename(target), {(target_stat.st_dev, target_stat.st_ino)})
        finally:
            os.close(target_parent)
    finally:
        os.close(source_parent)


def _rename_at(source_parent, source, target_parent, target):
    """RENAME_NOREPLACE; EXDEV queda disponible para el movimiento entre discos."""
    if _rename_noreplace is None:
        raise FileOperationError("Este sistema no admite mover sin sobrescribir. Usa Copiar.")
    result = _rename_noreplace(source_parent, os.fsencode(source),
                               target_parent, os.fsencode(target), 1)
    if result == 0:
        return
    error_number = ctypes.get_errno()
    if error_number in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
        raise FileOperationError("Este sistema de archivos no admite mover sin sobrescribir. Usa Copiar.")
    raise OSError(error_number, os.strerror(error_number), target)


def _verify_at(parent_fd, name, node, renamed=False):
    """Valida identidad, contenido y árbol sin seguir enlaces; no modifica nada."""
    expected = node["stat"]
    before = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if not _unchanged(expected, before, renamed):
        raise FileOperationError("El origen ha cambiado durante el movimiento.")
    if stat.S_ISLNK(before.st_mode):
        if os.readlink(name, dir_fd=parent_fd) != node["link"]:
            raise FileOperationError("El enlace del origen ha cambiado.")
        if _xattrs(parent_fd, name) != node["xattrs"]:
            raise FileOperationError("Los atributos del enlace de origen han cambiado.")
        after = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    else:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        if stat.S_ISDIR(before.st_mode):
            flags |= os.O_DIRECTORY
        fd = os.open(name, flags, dir_fd=parent_fd)
        try:
            if not _same_object(before, os.fstat(fd)) or _mount_id(fd) != node["mount"]:
                raise FileOperationError("El origen o sus montajes han cambiado.")
            if _xattrs(fd) != node["xattrs"]:
                raise FileOperationError("Los atributos del origen han cambiado.")
            if "children" in node:
                if set(os.listdir(fd)) != set(node["children"]):
                    raise FileOperationError("El contenido de la carpeta de origen ha cambiado.")
                for child, child_node in node["children"].items():
                    _verify_at(fd, child, child_node)
            else:
                digest = hashlib.sha256()
                while True:
                    data = os.read(fd, 1024 * 1024)
                    if not data:
                        break
                    digest.update(data)
                if digest.digest() != node["digest"]:
                    raise FileOperationError("El contenido del archivo de origen ha cambiado.")
            after = os.fstat(fd)
        finally:
            os.close(fd)
        entry = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if not _unchanged(before, entry):
            raise FileOperationError("El origen ha cambiado durante la comprobación.")
    if not _unchanged(before, after):
        raise FileOperationError("El origen ha cambiado durante la comprobación.")


def _private_directory(parent_fd, prefix):
    # UUID + mkdir exclusivo: nunca reutiliza una carpeta de otra operación.
    name = prefix + uuid.uuid4().hex
    os.mkdir(name, 0o700, dir_fd=parent_fd)
    return name, os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)


def _remove_verified_at(parent_fd, name, node, holding_fd):
    """Retira sólo entradas copiadas: captura cada nombre y valida antes de borrar.

    La carpeta holding es privada y está en el mismo disco. No se usa rmtree.
    Un escritor con un descriptor ya abierto no puede congelarse: el movimiento
    debe hacerse con archivos que no estén siendo editados.
    """
    before = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if not _unchanged(node["stat"], before):
        raise FileOperationError("El origen ha cambiado antes de retirarlo.")
    if "children" in node:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
        try:
            if not _same_object(before, os.fstat(fd)) or _mount_id(fd) != node["mount"]:
                raise FileOperationError("La carpeta de origen o sus montajes han cambiado.")
            if set(os.listdir(fd)) != set(node["children"]):
                raise FileOperationError("La carpeta de origen ha cambiado antes de retirarla.")
            for child, child_node in node["children"].items():
                _remove_verified_at(fd, child, child_node, holding_fd)
            if os.listdir(fd):
                raise FileOperationError("Han aparecido archivos nuevos en el origen; se conservan.")
            if not _same_object(before, os.stat(name, dir_fd=parent_fd, follow_symlinks=False)):
                raise FileOperationError("La carpeta de origen ha sido sustituida.")
        finally:
            os.close(fd)

    captured = "entry-" + uuid.uuid4().hex
    _rename_at(parent_fd, name, holding_fd, captured)
    try:
        if "children" in node:
            after = os.stat(captured, dir_fd=holding_fd, follow_symlinks=False)
            if not _same_object(before, after):
                raise FileOperationError("La carpeta de origen ha sido sustituida.")
            # rmdir falla si alguien añadió contenido; nunca lo recorre ni borra.
            os.rmdir(captured, dir_fd=holding_fd)
        else:
            _verify_at(holding_fd, captured, node, renamed=True)
            os.unlink(captured, dir_fd=holding_fd)
    except Exception:
        # Si apareció un sustituto bajo el nombre antiguo, lo conserva también.
        try:
            _rename_at(holding_fd, captured, parent_fd, name)
        except Exception:
            pass  # El caller informa siempre de la ruta de holding si no está vacía.
        raise


def _move_across_filesystems(source, target):
    """Copia comprobada, publicación exclusiva y retirada conservadora del origen."""
    source_parent = os.open(os.path.dirname(source), os.O_RDONLY | os.O_DIRECTORY)
    target_parent = None
    stage_fd = holding_fd = None
    stage_name = holding_name = None
    captured = published = False
    source_name, target_name = os.path.basename(source), os.path.basename(target)
    try:
        target_parent = os.open(os.path.dirname(target), os.O_RDONLY | os.O_DIRECTORY)
        if os.path.lexists(target):
            raise FileExistsError(target)
        stage_name, stage_fd = _private_directory(target_parent, ".wild-files-copy-")
        target_stat = os.fstat(target_parent)
        node = _copy_at(source_parent, source_name, stage_fd, "data",
                        {(target_stat.st_dev, target_stat.st_ino)}, checked=True)
        _verify_at(source_parent, source_name, node)

        holding_name, holding_fd = _private_directory(source_parent, ".wild-files-source-")
        _rename_at(source_parent, source_name, holding_fd, "data")
        captured = True
        # Renombrar cambia ctime; el resto y el contenido deben coincidir.
        _verify_at(holding_fd, "data", node, renamed=True)
        node["stat"] = os.stat("data", dir_fd=holding_fd, follow_symlinks=False)
        _rename_at(stage_fd, "data", target_parent, target_name)
        published = True
        # Una última comprobación completa precede a cualquier retirada.
        _verify_at(holding_fd, "data", node)
        _remove_verified_at(holding_fd, "data", node, holding_fd)
        captured = False
    except Exception as error:
        notes = []
        if captured:
            try:
                _rename_at(holding_fd, "data", source_parent, source_name)
                captured = False
                if published:
                    notes.append("Los elementos pendientes del origen se han restaurado en «"
                                 + display_text(source) + "»; el origen puede haber quedado parcial.")
                else:
                    notes.append("El origen se ha restaurado en «" + display_text(source) + "».")
            except Exception:
                notes.append("El origen o sus elementos pendientes se conservan en «"
                             + display_text(os.path.join(os.path.dirname(source), holding_name)) + "».")
        else:
            notes.append("El origen se conserva.")
        if published:
            notes.append("La copia completa está en «" + display_text(target) + "».")
        elif stage_fd is not None and os.listdir(stage_fd):
            notes.append("La copia provisional, que puede estar incompleta, está en «"
                         + display_text(os.path.join(os.path.dirname(target), stage_name)) + "».")
        if not captured and holding_fd is not None and os.listdir(holding_fd):
            holding_path = os.path.join(os.path.dirname(source), holding_name)
            notes.append("Conserva también los datos de recuperación de «" + display_text(holding_path) + "».")
        raise FileOperationError(error_message(error) + " " + " ".join(notes)) from error
    finally:
        # Sólo carpetas vacías propias; jamás limpia datos incompletos a ciegas.
        for parent, name, fd in ((target_parent, stage_name, stage_fd),
                                  (source_parent, holding_name, holding_fd)):
            if fd is not None:
                os.close(fd)
                try:
                    os.rmdir(name, dir_fd=parent)
                except OSError:
                    pass
        if target_parent is not None:
            os.close(target_parent)
        os.close(source_parent)


def move_path(source, target):
    """Renombrado atómico; entre discos copia comprobada sin sobrescribir."""
    try:
        _rename_at(-100, source, -100, target)  # AT_FDCWD
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        _move_across_filesystems(source, target)


class FileBackend:
    def __init__(self, on_loaded, on_error, on_loading, on_operation):
        self.on_loaded = on_loaded
        self.on_error = on_error
        self.on_loading = on_loading
        self.on_operation = on_operation
        self.current_path = None
        self.busy = False
        self.closed = False
        self._generation = 0
        self._load_cancel = None
        self._list_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wild-files-list")
        self._operation_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="wild-files-operation")

    def _error(self, error):
        message = error_message(error)
        print(message, flush=True)
        if not self.closed:
            self.on_error(message)
        return message

    def load(self, path):
        if self.closed:
            return False
        self._generation += 1
        generation = self._generation
        if self._load_cancel is not None:
            self._load_cancel.set()
        canceled = threading.Event()
        self._load_cancel = canceled
        self.on_loading(True)
        try:
            path = local_path(path)
        except Exception as error:
            self._error(error)
            self.on_loading(False)
            return False
        future = self._list_pool.submit(read_directory, path, canceled)
        future.add_done_callback(lambda result: GLib.idle_add(
            self._loaded, generation, path, result
        ))
        return True

    def _loaded(self, generation, path, future):
        if self.closed or generation != self._generation:
            return False
        try:
            entries = future.result()
            if entries is not None:
                self.current_path = path
                self.on_loaded(path, entries)
        except Exception as error:
            self._error(error)
        finally:
            if not self.closed:
                self.on_loading(False)
        return False

    def refresh(self):
        if self.current_path is not None:
            return self.load(self.current_path)
        return False

    def _operate(self, message, action):
        if self.closed:
            return False
        if self.busy:
            self._error(FileOperationError("Espera a que termine la operación actual."))
            return False
        self.busy = True
        self.on_operation(True, message)
        future = self._operation_pool.submit(action)
        future.add_done_callback(lambda result: GLib.idle_add(self._operation_finished, result))
        return True

    def _operation_finished(self, future):
        if self.closed:
            return False
        try:
            message = future.result()
        except Exception as error:
            message = self._error(error)
        self.busy = False
        self.on_operation(False, message)
        self.refresh()
        return False

    def mkdir(self, directory, name):
        def action():
            target = os.path.join(local_path(directory), valid_name(name))
            os.mkdir(target)
            return "Carpeta creada."
        return self._operate("Creando carpeta…", action)

    def rename(self, path, new_name):
        def action():
            source = local_path(path)
            target = os.path.join(os.path.dirname(source), valid_name(new_name))
            if source == target:
                return "El nombre no ha cambiado."
            if os.path.dirname(source) == source:
                raise FileOperationError("No se puede renombrar la raíz del sistema.")
            if os.path.lexists(target):
                raise FileExistsError(target)
            move_path(source, target)
            return "Nombre actualizado."
        return self._operate("Renombrando…", action)

    def transfer(self, paths, destination, move=False):
        paths = list(paths) if not isinstance(paths, (str, bytes, os.PathLike)) else [paths]

        def action():
            plan = _transfer_plan(paths, destination)
            done = 0
            for source, target in plan:
                try:
                    (move_path if move else copy_path)(source, target)
                    done += 1
                except Exception as error:
                    detail = error_message(error)
                    partial = f" Completados: {done} de {len(plan)}."
                    if not move:
                        partial += " El origen se conserva; puede quedar una copia incompleta en el destino."
                    raise FileOperationError(detail + partial) from error
            verb = "movido" if move else "copiado"
            return f"{done} elemento{'s' if done != 1 else ''} {verb}{'s' if done != 1 else ''}."

        return self._operate("Moviendo…" if move else "Copiando…", action)

    def trash(self, paths):
        paths = list(paths) if not isinstance(paths, (str, bytes, os.PathLike)) else [paths]

        def action():
            sources = _source_paths(paths)
            done = 0
            for path in sources:
                try:
                    Gio.File.new_for_path(path).trash(None)
                    done += 1
                except Exception as error:
                    raise FileOperationError(
                        "No se pudo enviar a la papelera: " + error_message(error)
                        + f" Completados: {done} de {len(sources)}. No se ha borrado definitivamente."
                    ) from error
            return f"{done} elemento{'s' if done != 1 else ''} enviado{'s' if done != 1 else ''} a la papelera."

        return self._operate("Enviando a la papelera…", action)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self._generation += 1
        if self._load_cancel is not None:
            self._load_cancel.set()
        self._list_pool.shutdown(wait=False, cancel_futures=True)
        self._operation_pool.shutdown(wait=False, cancel_futures=True)
