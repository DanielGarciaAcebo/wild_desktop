"""Agente de emparejado BlueZ. Pide respuestas a la interfaz sin bloquear GTK.

El agente pertenece solo a esta aplicación. No sustituye al agente global ni
marca dispositivos como fiables al aceptar un código de emparejado.
"""

from gi.repository import Gio, GLib


AGENT_PATH = "/org/wildfly/BluetoothPanel/Agent"
AGENT_INTERFACE = "org.bluez.Agent1"
MANAGER_INTERFACE = "org.bluez.AgentManager1"
PROMPT_TIMEOUT_SECONDS = 90

AGENT_XML = """
<node>
  <interface name="org.bluez.Agent1">
    <method name="Release"/>
    <method name="RequestPinCode">
      <arg type="o" direction="in" name="device"/>
      <arg type="s" direction="out" name="pincode"/>
    </method>
    <method name="DisplayPinCode">
      <arg type="o" direction="in" name="device"/>
      <arg type="s" direction="in" name="pincode"/>
    </method>
    <method name="RequestPasskey">
      <arg type="o" direction="in" name="device"/>
      <arg type="u" direction="out" name="passkey"/>
    </method>
    <method name="DisplayPasskey">
      <arg type="o" direction="in" name="device"/>
      <arg type="u" direction="in" name="passkey"/>
      <arg type="q" direction="in" name="entered"/>
    </method>
    <method name="RequestConfirmation">
      <arg type="o" direction="in" name="device"/>
      <arg type="u" direction="in" name="passkey"/>
    </method>
    <method name="RequestAuthorization">
      <arg type="o" direction="in" name="device"/>
    </method>
    <method name="AuthorizeService">
      <arg type="o" direction="in" name="device"/>
      <arg type="s" direction="in" name="uuid"/>
    </method>
    <method name="Cancel"/>
  </interface>
</node>
"""


def response_variant(kind, value):
    """Validar antes de devolver la respuesta tipada que BlueZ espera."""
    if kind == "pin":
        if (not isinstance(value, str) or "\x00" in value
                or not 1 <= len(value.encode("utf-8")) <= 16):
            raise ValueError("El PIN debe tener entre 1 y 16 bytes de texto.")
        return GLib.Variant("(s)", (value,))
    if kind == "passkey":
        if isinstance(value, str):
            if not value.isascii() or not value.isdigit() or not 1 <= len(value) <= 6:
                raise ValueError("El código debe tener entre uno y seis dígitos.")
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 999999:
            raise ValueError("El código debe estar entre 000000 y 999999.")
        return GLib.Variant("(u)", (value,))
    if kind in ("confirm", "authorize") and value is True:
        return GLib.Variant("()", ())
    raise ValueError("Solicitud rechazada.")


class PairingAgent:
    """Todas las llamadas y respuestas se atienden en el contexto de GLib."""

    def __init__(self, connection, get_owner, get_device, on_prompt, on_cancel):
        self.connection = connection
        self.get_owner = get_owner
        self.get_device = get_device
        self.on_prompt = on_prompt
        self.on_cancel = on_cancel
        self.closed = False
        self._object_id = None
        self._node_info = None
        self._registered_owner = None
        self._registering_owner = None
        self._register_callbacks = []
        self._sequence = 0
        self._pending = None
        self._display = None

    @property
    def registered(self):
        return bool(not self.closed and self._registered_owner
                    and self._registered_owner == self.get_owner())

    def export(self):
        if self.closed:
            raise RuntimeError("El agente de emparejado está cerrado.")
        if self._object_id is None:
            self._node_info = Gio.DBusNodeInfo.new_for_xml(AGENT_XML)
            self._object_id = self.connection.register_object(
                AGENT_PATH, self._node_info.interfaces[0],
                self._method_call, None, None,
            )
            if not self._object_id:
                self._object_id = None
                raise RuntimeError("No se pudo publicar el agente de emparejado.")
        return self._object_id

    def register(self, callback):
        """Exportar y registrar KeyboardDisplay; callback recibe error o None."""
        if self.closed:
            callback(RuntimeError("El agente de emparejado está cerrado."))
            return
        owner = self.get_owner()
        if not owner:
            callback(RuntimeError("El servicio Bluetooth no está disponible."))
            return
        if self.registered:
            callback(None)
            return
        self._register_callbacks.append(callback)
        if self._registering_owner is not None:
            return
        try:
            self.export()
            self._registering_owner = owner
            self.connection.call(
                owner, "/org/bluez", MANAGER_INTERFACE, "RegisterAgent",
                GLib.Variant("(os)", (AGENT_PATH, "KeyboardDisplay")),
                GLib.VariantType.new("()"), Gio.DBusCallFlags.NO_AUTO_START,
                10000, None, self._registration_done, owner,
            )
        except Exception as error:
            self._registering_owner = None
            self._registration_result(error)

    def _registration_done(self, connection, result, owner):
        error = None
        try:
            connection.call_finish(result)
        except Exception as failure:
            error = failure
        self._registering_owner = None
        if error is None:
            if self.closed or self.get_owner() != owner:
                self._unregister(owner)
                error = RuntimeError("El servicio Bluetooth ha cambiado.")
            else:
                self._registered_owner = owner
        self._registration_result(error)

    def _registration_result(self, error):
        callbacks, self._register_callbacks = self._register_callbacks, []
        for callback in callbacks:
            if not self.closed:
                callback(error)

    def _unregister(self, owner):
        if not owner:
            return
        try:
            self.connection.call(
                owner, "/org/bluez", MANAGER_INTERFACE, "UnregisterAgent",
                GLib.Variant("(o)", (AGENT_PATH,)), GLib.VariantType.new("()"),
                Gio.DBusCallFlags.NO_AUTO_START, 5000, None,
                self._ignore_reply, None,
            )
        except Exception:
            # BlueZ también elimina el registro al desaparecer la conexión.
            pass

    @staticmethod
    def _ignore_reply(connection, result, _data):
        try:
            connection.call_finish(result)
        except Exception:
            pass

    @staticmethod
    def _error(invocation, message, name="org.bluez.Error.Rejected"):
        invocation.return_dbus_error(name, message)

    def _method_call(self, _connection, sender, _path, interface,
                     method, parameters, invocation):
        if self.closed or not sender or sender != self.get_owner():
            self._error(invocation, "La solicitud no pertenece al servicio Bluetooth actual.")
            return
        if interface != AGENT_INTERFACE:
            self._error(invocation, "Interfaz desconocida.",
                        "org.freedesktop.DBus.Error.UnknownInterface")
            return
        if method in ("Cancel", "Release"):
            self.cancel_pending()
            if method == "Release":
                self._registered_owner = None
            invocation.return_value(GLib.Variant("()", ()))
            return
        supported = {
            "RequestPinCode": "pin", "RequestPasskey": "passkey",
            "RequestConfirmation": "confirm", "RequestAuthorization": "authorize",
            "AuthorizeService": "authorize", "DisplayPinCode": "display",
            "DisplayPasskey": "display",
        }
        kind = supported.get(method)
        if kind is None:
            self._error(invocation, "Método desconocido.",
                        "org.freedesktop.DBus.Error.UnknownMethod")
            return
        values = parameters.unpack()
        device = self.get_device(values[0])
        if device is None:
            self._error(invocation, "El dispositivo ya no está disponible.")
            return
        if self._pending is not None:
            self._error(invocation, "Ya hay una solicitud de emparejado pendiente.")
            return
        request = {
            "kind": kind, "device": values[0],
            "name": device.get("name") or device.get("address") or "Dispositivo",
            "address": device.get("address", ""),
            "code": None, "entered": 0, "service": None,
        }
        if method in ("RequestConfirmation", "DisplayPasskey"):
            request["code"] = f"{values[1]:06d}"
        elif method == "DisplayPinCode":
            request["code"] = values[1]
        if method == "DisplayPasskey":
            request["entered"] = values[2]
        elif method == "AuthorizeService":
            request["service"] = values[1]
        if kind == "display":
            self._show_display(request, invocation)
        else:
            self._ask(request, invocation, sender)

    def _next_id(self):
        self._sequence += 1
        return self._sequence

    def _ask(self, request, invocation, owner):
        self._clear_display()
        request["id"] = self._next_id()
        record = {
            "request": request, "invocation": invocation, "owner": owner,
            "timer": GLib.timeout_add_seconds(
                PROMPT_TIMEOUT_SECONDS, self._expire, request["id"],
            ),
        }
        self._pending = record
        try:
            self.on_prompt(dict(request), lambda value: self._respond(request["id"], value))
        except Exception as error:
            print(f"No se pudo mostrar el emparejado: {error}")
            if self._pending is record:
                self._reject_pending("No se pudo mostrar la solicitud de emparejado.")

    def _show_display(self, request, invocation):
        if self._display is not None and self._display["request"]["device"] == request["device"]:
            request["id"] = self._display["request"]["id"]
            self._remove_timer(self._display)
        else:
            self._clear_display()
            request["id"] = self._next_id()
        self._display = {
            "request": request,
            "timer": GLib.timeout_add_seconds(
                PROMPT_TIMEOUT_SECONDS, self._expire, request["id"],
            ),
        }
        try:
            self.on_prompt(dict(request), lambda _value: None)
        except Exception as error:
            self._clear_display()
            self._error(invocation, f"No se pudo mostrar el código: {error}")
            return
        # DisplayPasskey/DisplayPinCode se confirman al mostrar, no al teclear.
        invocation.return_value(GLib.Variant("()", ()))

    @staticmethod
    def _remove_timer(record):
        timer = record.get("timer")
        if timer is not None:
            record["timer"] = None
            GLib.source_remove(timer)

    def _notify_cancel(self, request_id):
        try:
            self.on_cancel(request_id)
        except Exception as error:
            print(f"No se pudo cerrar el aviso de emparejado: {error}")

    def _clear_display(self):
        if self._display is not None:
            record, self._display = self._display, None
            self._remove_timer(record)
            self._notify_cancel(record["request"]["id"])

    def _take_pending(self):
        record, self._pending = self._pending, None
        if record is not None:
            self._remove_timer(record)
            self._notify_cancel(record["request"]["id"])
        return record

    def _reject_pending(self, message, name="org.bluez.Error.Canceled"):
        record = self._take_pending()
        if record is not None:
            self._error(record["invocation"], message, name)

    def _respond(self, request_id, value):
        if self._pending is None or self._pending["request"]["id"] != request_id:
            return
        if self.closed or self._pending["owner"] != self.get_owner():
            self._reject_pending("La solicitud de emparejado ha caducado.")
            return
        if self.get_device(self._pending["request"]["device"]) is None:
            self._reject_pending("El dispositivo ya no está disponible.")
            return
        record = self._take_pending()
        try:
            response = response_variant(record["request"]["kind"], value)
        except (ValueError, TypeError) as error:
            self._error(record["invocation"], str(error))
        else:
            record["invocation"].return_value(response)

    def _expire(self, request_id):
        if self._pending is not None and self._pending["request"]["id"] == request_id:
            self._pending["timer"] = None
            self._reject_pending("El tiempo para responder ha terminado.")
        if self._display is not None and self._display["request"]["id"] == request_id:
            self._display["timer"] = None
            self._clear_display()
        return False

    def cancel_pending(self, device=None):
        if self._pending is not None and (
                device is None or self._pending["request"]["device"] == device):
            self._reject_pending("El emparejado se ha cancelado.")
        if self._display is not None and (
                device is None or self._display["request"]["device"] == device):
            self._clear_display()

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.cancel_pending()
        owner = self._registered_owner or self._registering_owner
        self._registered_owner = None
        self._register_callbacks.clear()
        self._unregister(owner)
        if self._object_id is not None:
            self.connection.unregister_object(self._object_id)
            self._object_id = None
