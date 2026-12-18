"""Control de BlueZ con D-Bus asíncrono; no interpreta texto de bluetoothctl.

Los callbacks y las señales de Gio se reciben en el hilo de GTK. Las propiedades
mostradas proceden de BlueZ y las filas conservan la identidad de su objeto.
"""

from gi.repository import Gio, GLib

from bluetooth_agent import PairingAgent


BLUEZ = "org.bluez"
ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"
BATTERY = "org.bluez.Battery1"
PROPERTIES = "org.freedesktop.DBus.Properties"


def cached(proxy, name, default=None):
    value = proxy.get_cached_property(name) if proxy is not None else None
    return value.unpack() if value is not None else default


def error_text(error):
    detail = str(error)
    explanations = {
        "AuthenticationCanceled": "Emparejado cancelado.",
        "AuthenticationRejected": "El dispositivo rechazó el emparejado.",
        "AuthenticationFailed": "No se pudo autenticar el dispositivo. Comprueba el código y su modo de emparejado.",
        "AuthenticationTimeout": "El dispositivo no respondió al emparejado a tiempo.",
        "ConnectionAttemptFailed": "No se pudo conectar. Comprueba que el dispositivo esté encendido y cerca.",
        "NotReady": "El adaptador no está listo. Comprueba que Bluetooth esté encendido.",
        "NotAuthorized": "El sistema no ha autorizado esta operación de Bluetooth.",
        "AccessDenied": "El sistema no ha autorizado esta operación de Bluetooth.",
        "InProgress": "Ya hay una operación en curso en ese dispositivo.",
        "NotSupported": "Ese dispositivo o adaptador no admite la operación.",
    }
    for name, message in explanations.items():
        if name in detail:
            return message
    if "rfkill" in detail.lower() or "blocked" in detail.lower():
        return "Bluetooth está bloqueado. Revisa el modo avión o el interruptor físico del equipo."
    return detail


class BluetoothBackend:
    """Una operación pendiente por objeto, señales de estado y escaneo propio."""

    def __init__(self, on_state, on_status, on_prompt, on_prompt_cancel):
        self.on_state = on_state
        self.on_status = on_status
        self.on_prompt = on_prompt
        self.on_prompt_cancel = on_prompt_cancel
        self.manager = None
        self.connection = None
        self.agent = None
        self.agent_ready = False
        self.selected_adapter = None
        self.pairing_path = None
        self.closed = False
        self._owner = None
        self._generation = 0
        self._starting = False
        self._startup_cancel = None
        self._startup_timer = None
        self._startup_timeout = False
        self._signal_ids = []
        self._emit_id = None
        self._operations = {}
        self._canceling_pairs = set()
        self._scan_leases = set()
        self._scan_timers = {}
        self._stop_requested = set()
        self._stop_after = {}
        self._refreshing = set()
        self._refresh_versions = {}

    def start(self):
        if self.closed or self.manager is not None or self._starting:
            return
        self._starting = True
        self._startup_timeout = False
        self._startup_cancel = Gio.Cancellable()
        self._status("Consultando Bluetooth…")
        self._schedule_state()
        self._startup_timer = GLib.timeout_add_seconds(10, self._startup_expired)
        Gio.DBusObjectManagerClient.new_for_bus(
            Gio.BusType.SYSTEM,
            Gio.DBusObjectManagerClientFlags.DO_NOT_AUTO_START,
            BLUEZ, "/", None, None, self._startup_cancel,
            self._manager_ready, None,
        )

    def _startup_expired(self):
        self._startup_timer = None
        if self._starting and not self.closed:
            self._startup_timeout = True
            self._startup_cancel.cancel()
        return False

    def _manager_ready(self, _source, result, *_args):
        if self._startup_timer is not None:
            GLib.source_remove(self._startup_timer)
            self._startup_timer = None
        self._starting = False
        try:
            manager = Gio.DBusObjectManagerClient.new_for_bus_finish(result)
        except Exception as error:
            if not self.closed:
                message = "Bluetooth no respondió a tiempo." if self._startup_timeout else error_text(error)
                self._status("No se pudo consultar Bluetooth. " + message, True)
                self._schedule_state()
            return
        if self.closed:
            return
        self.manager = manager
        self.connection = manager.get_connection()
        for signal in ("object-added", "interface-added", "interface-removed"):
            self._signal_ids.append(manager.connect(signal, self._objects_changed))
        self._signal_ids.append(manager.connect("object-removed", self._object_removed))
        self._signal_ids.append(manager.connect(
            "interface-proxy-properties-changed", self._properties_changed
        ))
        self._signal_ids.append(manager.connect("notify::name-owner", self._owner_changed))
        self._owner_changed()

    def _owner_changed(self, *_args):
        if self.closed or self.manager is None:
            return
        owner = self.manager.get_name_owner()
        if owner == self._owner and owner is not None:
            return
        self._generation += 1
        self._clear_session()
        self._owner = owner
        if owner is None:
            self._status("El servicio Bluetooth no está disponible. Comprueba bluetooth.service.", True)
        else:
            self.agent = PairingAgent(
                self.connection, lambda: self._owner, self.get_device,
                self.on_prompt, self.on_prompt_cancel,
            )
            generation = self._generation
            agent = self.agent

            def registered(error):
                if self.closed or generation != self._generation or agent is not self.agent:
                    return
                self.agent_ready = error is None
                if error is not None:
                    self._status("No se pudo preparar el emparejado. " + error_text(error), True)
                else:
                    self._status("")
                self._schedule_state()

            self.agent.register(registered)
        self._schedule_state()

    def _objects_changed(self, *_args):
        self._schedule_state()

    def _object_removed(self, _manager, obj):
        path = obj.get_object_path()
        operation = self._operations.pop(path, None)
        if operation is not None:
            operation["cancel"].cancel()
        self._forget_scan(path)
        self._stop_requested.discard(path)
        self._stop_after.pop(path, None)
        if self.pairing_path == path:
            self.pairing_path = None
            if self.agent is not None:
                self.agent.cancel_pending(path)
        self._canceling_pairs.discard(path)
        self._schedule_state()

    def _properties_changed(self, _manager, obj, proxy, _changed, invalidated):
        if self.closed:
            return
        if invalidated:
            self._refresh_properties(obj.get_object_path(), proxy.get_interface_name())
        if proxy.get_interface_name() == ADAPTER and cached(proxy, "Powered") is False:
            self._forget_scan(obj.get_object_path())
        self._schedule_state()

    def _proxy(self, path, interface):
        if self.manager is None or not self._owner or not path:
            return None
        return self.manager.get_interface(path, interface)

    def get_device(self, path):
        proxy = self._proxy(path, DEVICE)
        if proxy is None:
            return None
        battery = cached(self._proxy(path, BATTERY), "Percentage")
        return {
            "path": path, "adapter": cached(proxy, "Adapter"),
            "name": cached(proxy, "Alias") or cached(proxy, "Name") or cached(proxy, "Address", "Dispositivo"),
            "address": cached(proxy, "Address", ""),
            "icon": cached(proxy, "Icon", "bluetooth"),
            "paired": bool(cached(proxy, "Paired", False)),
            "connected": bool(cached(proxy, "Connected", False)),
            "trusted": bool(cached(proxy, "Trusted", False)),
            "blocked": bool(cached(proxy, "Blocked", False)),
            "battery": battery if isinstance(battery, int) and 0 <= battery <= 100 else None,
            "rssi": cached(proxy, "RSSI"),
        }

    def snapshot(self):
        adapters, devices = [], []
        if self.manager is not None and self._owner:
            for obj in self.manager.get_objects():
                path = obj.get_object_path()
                adapter = obj.get_interface(ADAPTER)
                if adapter is not None:
                    adapters.append({
                        "path": path,
                        "name": cached(adapter, "Alias") or cached(adapter, "Name") or path.rsplit("/", 1)[-1],
                        "address": cached(adapter, "Address", ""),
                        "powered": bool(cached(adapter, "Powered", False)),
                        "discovering": bool(cached(adapter, "Discovering", False)),
                    })
                device = self.get_device(path)
                if device is not None:
                    devices.append(device)
        adapters.sort(key=lambda item: (item["name"].casefold(), item["path"]))
        available = {adapter["path"] for adapter in adapters}
        if self.selected_adapter not in available:
            preferred = next((a for a in adapters if a["powered"]), None)
            self.selected_adapter = preferred["path"] if preferred else (adapters[0]["path"] if adapters else None)
        devices = [item for item in devices if item["adapter"] == self.selected_adapter]
        devices.sort(key=lambda item: (not item["connected"], not item["paired"], item["name"].casefold(), item["address"]))
        return {
            "ready": bool(self._owner), "adapters": adapters,
            "selected_adapter": self.selected_adapter, "devices": devices,
            "busy": {path: operation["label"] for path, operation in self._operations.items()},
            "scan_owned": self.selected_adapter in self._scan_leases,
            "pairing_path": self.pairing_path, "agent_ready": self.agent_ready,
        }

    def _schedule_state(self):
        if not self.closed and self._emit_id is None:
            self._emit_id = GLib.idle_add(self._emit_state)

    def _emit_state(self):
        self._emit_id = None
        if not self.closed:
            self.on_state(self.snapshot())
        return False

    def _status(self, message, is_error=False):
        if not self.closed:
            if is_error:
                print(message, flush=True)
            self.on_status(message, is_error)

    def refresh(self):
        if self.closed:
            return
        if self.manager is None:
            self.start()
        else:
            self._schedule_state()

    def set_adapter(self, path):
        if self.closed or self._proxy(path, ADAPTER) is None:
            return
        old = self.selected_adapter
        self.selected_adapter = path
        if old != path and old in self._scan_leases:
            self._stop_scan(old)
        self._schedule_state()

    def _is_current(self, generation, owner, path, obj):
        return (
            not self.closed and generation == self._generation
            and owner == self._owner and self.manager is not None
            and self.manager.get_object(path) == obj
        )

    def _refresh_properties(self, path, interface, done=None):
        proxy = self._proxy(path, interface)
        if proxy is None or self.closed:
            if done:
                done()
            return
        key = (path, interface)
        if key in self._refreshing:
            # Una operación con ACK debe hacer su propia lectura, no depender
            # de una lectura anterior a la orden que acaba de finalizar.
            if done is None:
                return
        self._refreshing.add(key)
        version = object()
        self._refresh_versions[key] = version
        generation, owner = self._generation, self._owner
        obj = self.manager.get_object(path)

        def typed_refresh(connection, result, *_args):
            error, reply = None, None
            try:
                reply = connection.call_finish(result)
            except Exception as failure:
                error = failure
            if not self._is_current(generation, owner, path, obj):
                return
            if self._refresh_versions.get(key) is not version:
                if done:
                    done()
                return
            self._refreshing.discard(key)
            self._refresh_versions.pop(key, None)
            if reply is not None:
                dictionary = reply.get_child_value(0)
                names = set()
                for index in range(dictionary.n_children()):
                    entry = dictionary.get_child_value(index)
                    name = entry.get_child_value(0).unpack()
                    value = entry.get_child_value(1).get_variant()
                    proxy.set_cached_property(name, value)
                    names.add(name)
                for name in proxy.get_cached_property_names() or []:
                    if name not in names:
                        proxy.set_cached_property(name, None)
            if error is not None:
                self._status("No se pudo confirmar el estado. " + error_text(error), True)
            self._schedule_state()
            if done:
                done()

        try:
            self.connection.call(
                owner, path, PROPERTIES, "GetAll", GLib.Variant("(s)", (interface,)),
                GLib.VariantType.new("(a{sv})"), Gio.DBusCallFlags.NONE, 5000, None,
                typed_refresh, None,
            )
        except Exception as error:
            self._refreshing.discard(key)
            self._refresh_versions.pop(key, None)
            self._status("No se pudo confirmar el estado. " + error_text(error), True)
            if done:
                done()

    def _request(self, path, interface, method, parameters, label, timeout=15000,
                 refresh_interface=None, success=None, finished=None):
        if self.closed or not self._owner or self.manager is None:
            self._status("El servicio Bluetooth no está disponible.", True)
            return False
        if path in self._operations:
            return False
        obj = self.manager.get_object(path)
        if obj is None:
            self._status("El dispositivo ya no está disponible.", True)
            return False
        generation, owner = self._generation, self._owner
        operation = {
            "label": label, "method": method, "cancel": Gio.Cancellable(),
            "cancel_requested": False,
        }
        self._operations[path] = operation
        self._status("")
        self._schedule_state()

        def finish_operation():
            if self._operations.get(path) is operation:
                self._operations.pop(path, None)
                if method == "Pair":
                    self.pairing_path = None
                    self._canceling_pairs.discard(path)
                    if self.agent is not None:
                        self.agent.cancel_pending(path)
                if finished:
                    finished()
                if path in self._stop_requested and path not in self._operations:
                    self._stop_scan(path)
                self._schedule_state()

        def completed(connection, result, *_args):
            error = None
            try:
                connection.call_finish(result)
            except Exception as failure:
                error = failure
            if not self._is_current(generation, owner, path, obj):
                return
            if self._operations.get(path) is not operation:
                return
            if error is not None:
                if not operation["cancel_requested"]:
                    self._status(label + " " + error_text(error), True)
                finish_operation()
                return
            if success:
                success()
            if refresh_interface:
                self._refresh_properties(path, refresh_interface, finish_operation)
            else:
                finish_operation()

        try:
            self.connection.call(
                owner, path, interface, method, parameters, None,
                Gio.DBusCallFlags.NONE, timeout, operation["cancel"], completed, None,
            )
        except Exception as error:
            self._status(label + " " + error_text(error), True)
            finish_operation()
            return False
        return True

    def _adapter_ready(self):
        proxy = self._proxy(self.selected_adapter, ADAPTER)
        if proxy is None:
            self._status("No hay un adaptador Bluetooth disponible.", True)
            return None
        return proxy

    def set_powered(self, powered):
        if self._adapter_ready() is None:
            return
        path = self.selected_adapter
        if not powered and path in self._scan_leases:
            self._stop_scan(path, lambda: self._set_powered(path, False))
        else:
            self._set_powered(path, bool(powered))

    def _set_powered(self, path, powered):
        self._request(
            path, PROPERTIES, "Set", GLib.Variant("(ssv)", (ADAPTER, "Powered", GLib.Variant("b", powered))),
            "Cambiando Bluetooth…", refresh_interface=ADAPTER,
            success=(lambda: self._forget_scan(path)) if not powered else None,
        )

    def start_scan(self):
        proxy = self._adapter_ready()
        if proxy is None:
            return
        path = self.selected_adapter
        if not cached(proxy, "Powered", False):
            self._status("Enciende Bluetooth antes de buscar dispositivos.", True)
            return
        if path in self._scan_leases:
            return

        def acquired():
            self._scan_leases.add(path)
            self._scan_timers[path] = GLib.timeout_add_seconds(30, self._scan_expired, path)

        def finished():
            if self.selected_adapter != path:
                self._stop_scan(path)

        self._request(path, ADAPTER, "StartDiscovery", None, "Buscando dispositivos…",
                      refresh_interface=ADAPTER, success=acquired, finished=finished)

    def _scan_expired(self, path):
        self._scan_timers.pop(path, None)
        self._stop_scan(path)
        return False

    def stop_scan(self):
        self._stop_scan(self.selected_adapter)

    def _stop_scan(self, path, after=None):
        if after:
            self._stop_after.setdefault(path, []).append(after)
        self._stop_requested.add(path)
        if path in self._operations:
            return
        callbacks = self._stop_after.pop(path, [])
        self._stop_requested.discard(path)

        def finished():
            for callback in callbacks:
                callback()

        if path not in self._scan_leases:
            finished()
            return
        self._request(path, ADAPTER, "StopDiscovery", None, "Deteniendo búsqueda…",
                      refresh_interface=ADAPTER, success=lambda: self._forget_scan(path),
                      finished=finished)

    def _forget_scan(self, path):
        self._scan_leases.discard(path)
        timer = self._scan_timers.pop(path, None)
        if timer is not None:
            GLib.source_remove(timer)

    def _device_ready(self, path):
        device = self.get_device(path)
        if device is None:
            self._status("El dispositivo ya no está disponible.", True)
            return None
        adapter = self._proxy(device["adapter"], ADAPTER)
        if adapter is None or not cached(adapter, "Powered", False):
            self._status("Enciende el adaptador de ese dispositivo.", True)
            return None
        if device["adapter"] in self._operations:
            self._status("Espera a que termine la operación del adaptador.", True)
            return None
        return device

    def connect_device(self, path):
        device = self._device_ready(path)
        if device is None:
            return
        if device["blocked"]:
            self._status("El dispositivo está bloqueado en el sistema.", True)
            return
        self._request(path, DEVICE, "Connect", None, "Conectando…", timeout=30000,
                      refresh_interface=DEVICE)

    def disconnect_device(self, path):
        if self._device_ready(path) is not None:
            self._request(path, DEVICE, "Disconnect", None, "Desconectando…",
                          refresh_interface=DEVICE)

    def pair_device(self, path):
        device = self._device_ready(path)
        if device is None or path in self._operations:
            return
        if device["paired"]:
            return
        if not self.agent_ready:
            self._status("El agente de emparejado todavía no está disponible.", True)
            return
        if self.pairing_path is not None:
            self._status("Termina o cancela el emparejado actual primero.", True)
            return
        if device["blocked"]:
            self._status("El dispositivo está bloqueado en el sistema.", True)
            return
        self.pairing_path = path
        if not self._request(path, DEVICE, "Pair", None, "Emparejando…", timeout=120000,
                             refresh_interface=DEVICE):
            self.pairing_path = None

    def cancel_pairing(self, path):
        operation = self._operations.get(path)
        if (self.closed or path != self.pairing_path or operation is None
                or operation["method"] != "Pair" or path in self._canceling_pairs):
            return
        self._canceling_pairs.add(path)
        operation["cancel_requested"] = True
        operation["label"] = "Cancelando emparejado…"
        if self.agent is not None:
            self.agent.cancel_pending(path)
        generation, owner = self._generation, self._owner
        self._schedule_state()

        def canceled(connection, result, *_args):
            error = None
            try:
                connection.call_finish(result)
            except Exception as failure:
                error = failure
            if self.closed or generation != self._generation or owner != self._owner:
                return
            self._canceling_pairs.discard(path)
            if self._operations.get(path) is not operation:
                return
            if error is not None:
                operation["cancel_requested"] = False
                operation["label"] = "Emparejando…"
                self._status("No se pudo cancelar el emparejado. " + error_text(error), True)
            else:
                operation["cancel"].cancel()
                self._operations.pop(path, None)
                self.pairing_path = None
                self._status("Emparejado cancelado.")
            self._schedule_state()

        try:
            self.connection.call(owner, path, DEVICE, "CancelPairing", None, None,
                                 Gio.DBusCallFlags.NONE, 5000, None, canceled, None)
        except Exception as error:
            self._canceling_pairs.discard(path)
            operation["cancel_requested"] = False
            operation["label"] = "Emparejando…"
            self._status("No se pudo cancelar el emparejado. " + error_text(error), True)
            self._schedule_state()

    def set_trusted(self, path, trusted):
        if self._device_ready(path) is not None:
            self._request(
                path, PROPERTIES, "Set", GLib.Variant("(ssv)", (DEVICE, "Trusted", GLib.Variant("b", bool(trusted)))),
                "Cambiando confianza…", refresh_interface=DEVICE,
            )

    def remove_device(self, path):
        device = self.get_device(path)
        if device is None or path in self._operations:
            return
        self._request(device["adapter"], ADAPTER, "RemoveDevice", GLib.Variant("(o)", (path,)),
                      "Olvidando dispositivo…")

    def _send_cleanup(self, path, interface, method):
        if self.connection is None or not self._owner:
            return

        def finished(connection, result, *_args):
            try:
                connection.call_finish(result)
            except Exception:
                pass

        try:
            self.connection.call(self._owner, path, interface, method, None, None,
                                 Gio.DBusCallFlags.NONE, 3000, None, finished, None)
        except Exception:
            # Al cerrar, BlueZ también libera las sesiones al perder el cliente.
            pass

    def _clear_session(self):
        for operation in self._operations.values():
            operation["cancel"].cancel()
        self._operations.clear()
        self._canceling_pairs.clear()
        self._refreshing.clear()
        self._refresh_versions.clear()
        for path in list(self._scan_timers):
            self._forget_scan(path)
        self._scan_leases.clear()
        self._stop_requested.clear()
        self._stop_after.clear()
        self.pairing_path = None
        self.agent_ready = False
        if self.agent is not None:
            self.agent.close()
            self.agent = None

    def close(self):
        if self.closed:
            return
        self.closed = True
        # StopDiscovery solo se envía para sesiones que abrió este panel.
        scanning = set(self._scan_leases)
        scanning.update(path for path, op in self._operations.items() if op["method"] == "StartDiscovery")
        for path in scanning:
            self._send_cleanup(path, ADAPTER, "StopDiscovery")
        if self.pairing_path is not None:
            self._send_cleanup(self.pairing_path, DEVICE, "CancelPairing")
        self._generation += 1
        self._clear_session()
        if self._startup_cancel is not None:
            self._startup_cancel.cancel()
        if self._startup_timer is not None:
            GLib.source_remove(self._startup_timer)
            self._startup_timer = None
        if self._emit_id is not None:
            GLib.source_remove(self._emit_id)
            self._emit_id = None
        if self.manager is not None:
            for signal_id in self._signal_ids:
                self.manager.disconnect(signal_id)
        self._signal_ids.clear()
