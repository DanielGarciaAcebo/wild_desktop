"""Rutas multisalida de PulseAudio/PipeWire. Sin GTK ni estado en disco.

Los grupos pertenecen al servidor de audio: cerrar el panel no los elimina.
Se reutilizan por sus destinos y nunca se descargan módulos ajenos.
"""

import hashlib
import json
import re
import shlex
import time


MODULE = "module-combine-sink"
OWNER_KEY = "wild.audio.panel"
OWNER_VALUE = "multi-v1"
NAME_PREFIX = "wild_audio_multi_"
SAFE_NAME = re.compile(r"^[A-Za-z0-9_.:-]+$")
COMBINE_GROUP = re.compile(r"^combine-(?:sink|source|capture|playback)-")


class RoutingError(Exception):
    pass


def truth(value):
    return value is True or str(value).lower() in ("1", "true", "yes")


def module_arguments(module):
    text = module.get("argument", module.get("arguments", "")) or ""
    if not isinstance(text, str):
        return {}
    try:
        parts = shlex.split(text)
    except ValueError:
        return {}
    return dict(part.split("=", 1) for part in parts if "=" in part)


def group_name(names):
    canonical = json.dumps(sorted(set(names)), separators=(",", ":"))
    return NAME_PREFIX + hashlib.sha256(canonical.encode()).hexdigest()[:16]


def valid_module_id(value):
    value = str(value)
    return value if value.isdecimal() and value != "4294967295" else None


def explicitly_unavailable(sink):
    ports = sink.get("ports") or []
    if isinstance(ports, dict):
        ports = list(ports.values())
    if not isinstance(ports, list) or not ports:
        return False

    def port_unavailable(port):
        if not isinstance(port, dict):
            return False
        value = port.get("availability", port.get("available"))
        return value is False or str(value).strip().lower().replace("_", " ") in {
            "no", "not available", "unavailable", "false",
        }

    return all(port_unavailable(port) for port in ports)


class RoutingView:
    """Relaciona módulos, sinks virtuales y streams internos del combinador."""

    def __init__(self, sinks, modules):
        self.sinks = sinks
        self.modules = [m for m in modules if m.get("name") == MODULE]
        self.module_ids = {str(m["index"]) for m in self.modules if "index" in m}
        self.groups = {}
        self.names = set()
        self.link_groups = set()
        self.combine_groups = set()
        self.infrastructure_ids = set(self.module_ids)
        for module in self.modules:
            args = module_arguments(module)
            name = args.get("sink_name")
            members = args.get("sinks", args.get("slaves", ""))
            if name:
                self.names.add(name)
                self.groups[name] = {
                    "module": module,
                    "members": [n.strip() for n in members.split(",") if n.strip()],
                }
        for sink in sinks:
            props = sink.get("properties") or {}
            # Un link-group une las dos caras de un filtro. Mover su salida
            # al mismo filtro (o a un grupo que lo incluye) crearía un bucle.
            if props.get("node.link-group"):
                self.link_groups.add(str(props["node.link-group"]))
            for owner in (sink.get("owner_module"), props.get("pulse.module.id")):
                module_id = valid_module_id(owner)
                if module_id is not None:
                    self.infrastructure_ids.add(module_id)
            if self.is_combined_sink(sink):
                self.names.add(sink.get("name", ""))
                self.combine_groups.update(
                    str(props[key]) for key in ("node.group", "node.link-group")
                    if props.get(key)
                )

    def _combine_owner(self, item):
        props = item.get("properties") or {}
        return (
            str(item.get("owner_module")) in self.module_ids
            or str(props.get("pulse.module.id")) in self.module_ids
        )

    def is_combined_sink(self, item):
        props = item.get("properties") or {}
        group = props.get("node.link-group") or props.get("node.group") or ""
        return (
            self._combine_owner(item)
            or item.get("name") in self.names
            or props.get(OWNER_KEY) == OWNER_VALUE
            or "combine-sink" in str(item.get("driver", ""))
            or (truth(props.get("node.virtual")) and bool(COMBINE_GROUP.match(str(group))))
        )

    def is_internal_stream(self, item):
        props = item.get("properties") or {}
        groups = [str(props[key]) for key in ("node.group", "node.link-group") if props.get(key)]
        node_name = str(props.get("node.name", ""))
        return (
            str(item.get("owner_module")) in self.infrastructure_ids
            or str(props.get("pulse.module.id")) in self.infrastructure_ids
            or "combine-sink" in str(item.get("driver", ""))
            or str(props.get("node.link-group", "")) in self.link_groups
            or any(group in self.combine_groups for group in groups)
            or (
                truth(props.get("node.virtual"))
                and (
                    any(COMBINE_GROUP.match(group) for group in groups)
                    or any(node_name.startswith("playback." + name + "_") for name in self.names if name)
                    or node_name.startswith("playback.combine_stream_")
                )
            )
        )

    def selectable(self):
        return [sink for sink in self.sinks
                if not self.is_combined_sink(sink) and not explicitly_unavailable(sink)]

    def selection(self, default_name):
        group = self.groups.get(default_name)
        if group:
            # No filtrar desconectados: forman parte de la ruta guardada.
            return list(group["members"])
        current = next((s for s in self.sinks if s.get("name") == default_name), None)
        if current is not None and not self.is_combined_sink(current):
            return [default_name]
        return []

    def owned_group(self, names):
        wanted = sorted(set(names))
        name = group_name(wanted)
        group = self.groups.get(name)
        sink = next((s for s in self.sinks if s.get("name") == name), None)
        if (group is None or sink is None
                or sorted(group["members"]) != wanted
                or (sink.get("properties") or {}).get(OWNER_KEY) != OWNER_VALUE):
            return None
        # El nombre, marcador, módulo y lista de miembros deben coincidir.
        module_id = str(group["module"].get("index"))
        props = sink.get("properties") or {}
        owners = {str(sink.get("owner_module")), str(props.get("pulse.module.id"))}
        if module_id not in owners:
            return None
        return sink


def validate_outputs(items, view, identity):
    if not items:
        raise RoutingError("Selecciona al menos una salida.")
    available = {sink["name"]: sink for sink in view.selectable()}
    selected = []
    names = set()
    for item in items:
        name = item.get("name", "")
        if not SAFE_NAME.fullmatch(name):
            raise RoutingError("El nombre de una salida no admite esta ruta multisalida.")
        current = available.get(name)
        if current is None or identity("sink", current) != item.get("token"):
            raise RoutingError("Una salida seleccionada se ha desconectado o ha cambiado. Vuelve a seleccionarla.")
        if name not in names:
            selected.append(current)
            names.add(name)
    return selected


def move_playback(target, read_list, run, identity):
    """Mueve aplicaciones, nunca las conexiones internas de un combinador."""
    view = RoutingView(read_list("sinks"), read_list("modules"))
    failures = []
    candidates = [x for x in read_list("sink-inputs") if not view.is_internal_stream(x)]
    for previous in candidates:
        token = identity("stream", previous)
        current = next((x for x in read_list("sink-inputs") if identity("stream", x) == token), None)
        if current is None or view.is_internal_stream(current):
            continue
        try:
            run("move-sink-input", str(current["index"]), target)
        except Exception as error:
            failures.append(str(error))
    if failures:
        raise RoutingError("La salida cambió, pero alguna aplicación no pudo moverse. " + failures[0])


def apply_outputs(items, move_existing, read_json, read_list, run, identity, is_closed):
    """Crea primero el grupo y solo cambia la ruta tras validar su existencia."""
    def ensure_open():
        if is_closed():
            raise RoutingError("El panel se ha cerrado.")

    def current_view():
        ensure_open()
        return RoutingView(read_list("sinks"), read_list("modules"))

    ensure_open()
    view = current_view()
    selected = validate_outputs(items, view, identity)
    names = sorted(sink["name"] for sink in selected)
    if len(names) == 1:
        target = names[0]
    else:
        group = view.owned_group(names)
        if group is None:
            target = group_name(names)
            if target in view.names or any(s.get("name") == target for s in view.sinks):
                raise RoutingError("Ya existe otra salida con el nombre reservado para este grupo.")
            info = read_json("info")
            if not isinstance(info, dict):
                raise RoutingError("No se pudo identificar el servidor de audio.")
            pipewire = "pipewire" in str(info.get("server_name", "")).lower()
            args = [
                MODULE,
                "sink_name=" + target,
                ("sinks=" if pipewire else "slaves=") + ",".join(names),
                "sink_properties=" + OWNER_KEY + "=" + OWNER_VALUE,
            ]
            if pipewire:
                args.append("latency_compensate=true")
            ensure_open()
            run("load-module", *args)
            # PipeWire puede publicar el nodo unos instantes después del módulo.
            for attempt in range(4):
                view = current_view()
                group = view.owned_group(names)
                if group is not None:
                    break
                if attempt < 3:
                    time.sleep(0.05)
            if group is None:
                raise RoutingError("El grupo no está disponible; se conserva la salida anterior.")
        target = group["name"]

    # Revalidar después de crear/reutilizar un grupo: un dispositivo pudo salir.
    view = current_view()
    validate_outputs(items, view, identity)
    if len(names) > 1 and view.owned_group(names) is None:
        raise RoutingError("La salida combinada ha cambiado; se conserva la salida anterior.")
    ensure_open()
    run("set-default-sink", target)
    if move_existing:
        ensure_open()
        move_playback(target, read_list, run, identity)
    return target
