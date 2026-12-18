"""Lecturas y órdenes de audio serializadas. No crea ni modifica widgets."""

import copy
import json
import os
import re
import subprocess
import threading
from collections import OrderedDict

from gi.repository import GLib

from audio_routing import OWNER_KEY, OWNER_VALUE, RoutingView, apply_outputs, move_playback


class AudioError(Exception):
    pass


def pactl(*args):
    """Sin shell; una orden bloqueante solo se ejecuta desde el trabajador."""
    # Crear una salida combinada puede esperar a que aparezcan sus conexiones.
    # PipeWire ya reserva 2 s para ello; el cliente necesita algo más de margen.
    timeout = 8 if args and args[0] == "load-module" else 2
    try:
        result = subprocess.run(
            ["pactl", *map(str, args)],
            capture_output=True, text=True, timeout=timeout,
            env={**os.environ, "LC_ALL": "C"},
            check=True,
        )
    except FileNotFoundError as error:
        raise AudioError("No se encuentra pactl.") from error
    except subprocess.TimeoutExpired as error:
        raise AudioError("El servidor de audio no respondió a tiempo.") from error
    except subprocess.CalledProcessError as error:
        raise AudioError((error.stderr or "El servidor rechazó la orden.").strip()) from error
    return result.stdout.strip()


def read_json(*args):
    try:
        return json.loads(pactl("-f", "json", *args))
    except (ValueError, TypeError) as error:
        raise AudioError("La respuesta de audio no tiene el formato esperado.") from error


def parse_module_list(text):
    """El formato corto incluye IDs, pero sus argumentos pueden ocupar líneas.

    Solo una cabecera ID + tabulador + nombre abre otro registro. El resto
    pertenece al argumento anterior, incluidos saltos y tabuladores internos.
    """
    modules = []
    current = None
    argument = []
    header = re.compile(r"^([0-9]+)\t([^\s]+)(?:\t.*)?$")

    def finish():
        if current is None:
            return
        value = "".join(argument)
        # pactl añade un tabulador y un salto al final de cada registro.
        # El wrapper ya puede haber eliminado el terminador del último.
        for ending in ("\t\r\n", "\t\n", "\t"):
            if value.endswith(ending):
                value = value[:-len(ending)]
                break
        current["argument"] = value
        modules.append(current)

    for line in text.splitlines(keepends=True):
        match = header.fullmatch(line.rstrip("\r\n"))
        if match:
            finish()
            current = {"index": int(match[1]), "name": match[2]}
            fields = line.split("\t", 2)
            argument = [fields[2] if len(fields) > 2 else ""]
        elif current is not None:
            argument.append(line)
        elif line.strip():
            raise AudioError("La lista de módulos no tiene el formato esperado.")
    finish()
    return modules


def read_list(kind):
    if kind == "modules":
        # El JSON de pactl omite el índice necesario para verificar el dueño.
        return parse_module_list(pactl("list", "short", "modules"))
    data = read_json("list", kind)
    if not isinstance(data, list):
        raise AudioError("La lista de dispositivos no tiene el formato esperado.")
    return data


def volume_percent(item):
    """Usa el canal más alto; no depende del orden de las claves del JSON."""
    channels = item.get("volume") or {}
    levels = []
    for channel in channels.values():
        if "value" in channel:
            levels.append(float(channel["value"]) * 100 / 65536)
        elif "value_percent" in channel:
            levels.append(float(str(channel["value_percent"]).rstrip("%")))
    return round(max(levels, default=0))


def identity(kind, item):
    """Un ID reutilizado por otra fuente no debe heredar sus órdenes."""
    props = item.get("properties") or {}
    return json.dumps([
        kind, item.get("index"),
        item.get("name") if kind != "stream" else props.get("node.name"),
        props.get("object.serial"), item.get("client"),
        props.get("application.process.id"),
    ], ensure_ascii=False)


def audio_item(kind, item):
    props = item.get("properties") or {}
    mute = item.get("mute", item.get("muted", False))
    muted = mute.lower() in ("yes", "true", "1") if isinstance(mute, str) else bool(mute)
    name = item.get("name") or str(item["index"])
    if kind == "stream":
        name = props.get("application.name") or props.get("application.process.binary") or "Aplicación"
    description = item.get("description") or props.get("device.description") or name
    if kind == "sink" and props.get(OWNER_KEY) == OWNER_VALUE:
        description = "Salida combinada"
    return {
        "id": item["index"], "name": name,
        "description": description,
        "media": props.get("media.name") or "",
        "volume": volume_percent(item), "muted": muted,
        "token": identity(kind, item),
    }


def card_item(item):
    props = item.get("properties") or {}
    profiles = item.get("profiles") or {}
    if isinstance(profiles, dict):
        profiles = [dict(details, name=name) for name, details in profiles.items()]
    active = item.get("active_profile") or ""
    if isinstance(active, dict):
        active = active.get("name", "")
    available = [
        {"name": p["name"], "description": p.get("description") or p["name"]}
        for p in profiles
        if p.get("name") and (
            p["name"] == active or
            (p.get("available") is not False and str(p.get("available")).lower() != "no")
        )
    ]
    return {
        "id": item["index"], "name": item["name"],
        "description": props.get("device.description") or item["name"],
        "active_profile": active, "profiles": available,
        "token": identity("card", item),
    }


def is_monitor(item):
    monitor = item.get("monitor_of_sink")
    return (
        str(item.get("name", "")).endswith(".monitor") or
        monitor not in (None, -1, 4294967295, "-1", "4294967295", "n/a")
    )


def read_snapshot():
    info = read_json("info")
    if not isinstance(info, dict):
        raise AudioError("No se pudo identificar el servidor de audio.")
    sinks = read_list("sinks")
    routing = RoutingView(sinks, read_list("modules"))
    default_sink = info.get("default_sink_name") or ""
    return {
        "streams": [audio_item("stream", x) for x in read_list("sink-inputs")
                    if not routing.is_internal_stream(x)],
        "sinks": [audio_item("sink", x) for x in sinks],
        "output_devices": [audio_item("sink", x) for x in routing.selectable()],
        "output_selection": routing.selection(default_sink),
        "sources": [audio_item("source", x) for x in read_list("sources") if not is_monitor(x)],
        "cards": [card_item(x) for x in read_list("cards")],
        "default_sink": default_sink,
        "default_source": info.get("default_source_name") or "",
        "server_name": info.get("server_name") or "",
    }


class AudioBackend:
    """Estado en GTK; un único trabajo activo de lectura o escritura.

    Las órdenes pendientes se agrupan por control. Si entran 30 valores de
    volumen mientras una orden sigue ejecutándose, después se envía el último.
    Una escritura solo deja de estar pendiente tras releer el estado real.
    """

    LISTS = {"stream": "sink-inputs", "sink": "sinks", "source": "sources", "card": "cards"}
    COMMANDS = {"stream": "sink-input", "sink": "sink", "source": "source"}

    def __init__(self, on_snapshot, on_status):
        self.on_snapshot = on_snapshot
        self.on_status = on_status
        self._queue = OrderedDict()
        self._waiting = {}
        self._busy = False
        self._epoch = 0
        self._want_read = False
        self._timer = None
        self._closed = threading.Event()
        self._error_kind = None
        self.snapshot = None

    @staticmethod
    def key(kind, item, field):
        return kind, item["token"], field

    def pending(self, kind, item, field):
        return self.key(kind, item, field) in self._waiting

    def pending_default(self, kind):
        return ("default", kind) in self._waiting

    def pending_outputs(self):
        return self.pending_default("sink")

    def pending_profile(self, card):
        return self.pending("card", card, "profile")

    def start(self):
        if self._timer is None and not self._closed.is_set():
            self._timer = GLib.timeout_add(700, self.refresh)
            self.on_status("Consultando el audio…", False)
            self.refresh()

    def invalidate(self):
        # También se usa al editar un deslizador, antes del debounce.
        self._epoch += 1

    def refresh(self):
        if self._closed.is_set():
            return False
        self._want_read = True
        self._pump()
        return True

    def set_volume(self, kind, item, value):
        value = max(0, min(150, int(value)))
        self._enqueue(self.key(kind, item, "volume"), kind, item, "volume", value,
                      "No se pudo cambiar el volumen.")

    def set_mute(self, kind, item, muted):
        self._enqueue(self.key(kind, item, "mute"), kind, item, "mute", bool(muted),
                      "No se pudo cambiar el silencio.")

    def set_default(self, kind, item, move_existing=False):
        self._enqueue(("default", kind), kind, item, "default", bool(move_existing),
                      "No se pudo completar el cambio de dispositivo.")

    def set_outputs(self, items, move_existing=True):
        self._enqueue(("default", "sink"), "sink", {"items": list(items)},
                      "outputs", bool(move_existing),
                      "No se pudo completar la selección de salidas.")

    def set_profile(self, card, profile):
        self._enqueue(self.key("card", card, "profile"), "card", card, "profile", str(profile),
                      "No se pudo cambiar el perfil de sonido.")

    def _enqueue(self, key, kind, item, action, value, error_message):
        if self._closed.is_set():
            return
        self.invalidate()
        revision = self._epoch
        job = (key, revision, kind, copy.deepcopy(item), action, value, error_message)
        self._queue[key] = job
        self._waiting[key] = revision
        self._error_kind = None
        self.on_status("", False)
        self._pump()

    def cancel(self, kind, item):
        prefix = (kind, item["token"])
        for key in list(self._waiting):
            if key[:2] == prefix:
                self._waiting.pop(key, None)
                self._queue.pop(key, None)

    def close(self):
        self._closed.set()
        self._queue.clear()
        self._waiting.clear()
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None

    def _pump(self):
        if self._busy or self._closed.is_set():
            return
        if self._queue:
            _, job = self._queue.popitem(last=False)
            mode = "write"
        elif self._want_read:
            self._want_read = False
            job = self._epoch
            mode = "read"
        else:
            return
        self._busy = True
        try:
            threading.Thread(target=self._work, args=(mode, job), daemon=True).start()
        except RuntimeError as error:
            self._done(mode, job, None, str(error))

    def _work(self, mode, job):
        result, error = None, None
        try:
            if not self._closed.is_set():
                result = read_snapshot() if mode == "read" else self._write(job)
        except Exception as failure:
            error = str(failure)
        GLib.idle_add(self._done, mode, job, result, error)

    def _done(self, mode, job, result, error):
        self._busy = False
        if self._closed.is_set():
            return False
        if mode == "write":
            key, revision, *_, message = job
            self.invalidate()
            self._want_read = True
            if error:
                print(f"{message} {error}")
                if self._waiting.get(key) == revision:
                    self._error_kind = "write"
                    self.on_status(message + " Se volverá a consultar el estado.", True)
        elif error:
            print(f"No se pudo consultar el audio: {error}")
            self._error_kind = "read"
            self.on_status("No se pudo consultar el audio. Reintentando…", True)
            # El temporizador hará el siguiente intento, sin bucle inmediato.
            self._want_read = False
        elif job != self._epoch:
            # La lectura comenzó antes de una edición: no pisar sus controles.
            self._want_read = True
        else:
            self.snapshot = result
            # Las lecturas se ejecutan solo después de vaciar las escrituras.
            self._waiting.clear()
            if self._error_kind != "write":
                self.on_status("", False)
                self._error_kind = None
            self.on_snapshot(result)
        self._pump()
        return False

    def _run(self, *args):
        if self._closed.is_set():
            raise AudioError("El panel se ha cerrado.")
        return pactl(*args)

    def _write(self, job):
        _, _, kind, item, action, value, _ = job
        if self._closed.is_set():
            return
        if action == "outputs":
            return apply_outputs(
                item["items"], value, read_json, read_list, self._run,
                identity, self._closed.is_set,
            )
        # Volver a identificar el destino justo antes de escribir evita enviar
        # un cambio pendiente a una fila eliminada o a un índice reutilizado.
        current = next((x for x in read_list(self.LISTS[kind])
                        if identity(kind, x) == item["token"]), None)
        if current is None:
            raise AudioError("La fuente o el dispositivo ya no existe.")
        target = str(item["id"]) if kind == "stream" else item["name"]
        if action == "volume":
            self._run(f"set-{self.COMMANDS[kind]}-volume", target, f"{value}%")
        elif action == "mute":
            self._run(f"set-{self.COMMANDS[kind]}-mute", target, "1" if value else "0")
        elif action == "profile":
            profiles = card_item(current)["profiles"]
            if not any(p["name"] == value for p in profiles):
                raise AudioError("Ese perfil ya no está disponible.")
            self._run("set-card-profile", target, value)
        elif action == "default":
            self._run(f"set-default-{kind}", target)
            if kind == "sink" and value:
                move_playback(target, read_list, self._run, identity)
