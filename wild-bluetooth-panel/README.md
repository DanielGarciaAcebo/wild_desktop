# Wild Bluetooth Panel

Panel de Bluetooth en Python y GTK3 para el escritorio Hyprland de WildFly. Utiliza BlueZ mediante D-Bus para mostrar y controlar los dispositivos sin bloquear la interfaz.

Carpeta del proyecto: `~/.config/wild-bluetooth-panel/`.

La interfaz actual tiene estilo violeta, tamaño inicial de **1100 × 1000**, ninguna cabecera visible y un control de confianza compacto. El indicador de confianza mide 14 × 14 píxeles contando el borde.

## Auriculares pixelados

<img src="auriculares.png" width="480" alt="Mora, Lavanda, Malva y Berenjena. Arriba, auriculares conectados con almohadillas en verde salvia. Abajo, desconectados.">

De izquierda a derecha: Mora, Lavanda, Malva y Berenjena. Las almohadillas
se iluminan en verde salvia al conectar los auriculares (fila superior).
El panel dibuja el icono desde la cuadrícula `HEADPHONES` de [main.py](main.py).
Cada carácter ocupa 3 × 3 píxeles y el punto es transparente. La imagen de
arriba es solo una vista previa: edita la cuadrícula para cambiar el dibujo.

## Archivos

| Archivo | Responsabilidad |
| --- | --- |
| `main.py` | Ventana, filas de dispositivos, filtros, botones y diálogos. |
| `bluetooth_backend.py` | Consultas y operaciones asíncronas con BlueZ; estado de adaptadores y dispositivos. |
| `bluetooth_agent.py` | Agente de emparejado: PIN, códigos, confirmaciones y autorizaciones. |
| `style.css` | Colores, tipografía, espaciado y tamaño de los controles. |
| `README.md` | Uso, configuración y diagnóstico del panel. |

Los cuatro archivos de la aplicación deben estar juntos. El CSS se busca junto a `main.py`, independientemente de la carpeta desde la que se ejecute el comando.

## Requisitos

- Python 3 y PyGObject, que proporciona el módulo `gi`.
- GTK **3.0** y Gdk **3.0**, con sus datos de introspección.
- BlueZ disponible en el bus D-Bus del sistema y un adaptador Bluetooth reconocido.
- Una sesión gráfica con acceso a D-Bus de sesión para la instancia única.
- Hyprland y Waybar para las integraciones descritas abajo.

La rama `pixel-art` usa [Tiny5](../README.md#fuente-y-requisitos) y los colores de `../wild-themes`. Pulsa **Super + Mayús + R** para cambiar la paleta.

## Arranque

1. Crea la carpeta:

   ```bash
   mkdir -p ~/.config/wild-bluetooth-panel
   ```

2. Guarda los cuatro archivos de la aplicación dentro de esa carpeta, conservando sus nombres.

3. Ejecuta el panel como tu usuario habitual:

   ```bash
   python3 ~/.config/wild-bluetooth-panel/main.py
   ```

Si ya está abierto en la misma sesión, ejecutar el comando de nuevo lo cierra. También se puede cerrar con **Esc** cuando la ventana principal tiene el foco. No hay botón «Cerrar» en la interfaz actual.

Cerrar el panel conserva las conexiones existentes y el estado de encendido del adaptador. El panel libera su propia búsqueda y cancela su emparejado pendiente.

## Uso

1. Selecciona el adaptador, si hay más de uno.
2. Activa el interruptor de Bluetooth.
3. Pon el dispositivo en modo de emparejado y pulsa **Buscar dispositivos**.
4. Pulsa **Emparejar** y responde al PIN o a la confirmación si aparece.
5. Si el dispositivo queda desconectado, pulsa **Conectar**.
6. Marca **Confiar en este dispositivo** cuando quieras autorizar futuras conexiones de ese dispositivo.

### Qué hace cada acción

| Acción | Resultado |
| --- | --- |
| Buscar dispositivos | Inicia una búsqueda en el adaptador seleccionado. Solicita detenerla a los 30 segundos. |
| Detener búsqueda | Libera la búsqueda iniciada por este panel. |
| Emparejar | Solicita a BlueZ que empareje el dispositivo. El panel no marca «Confiar» ni lanza otra orden de conexión automáticamente. |
| Cancelar emparejado | Cancela el emparejado que está realizando el panel. |
| Conectar / Desconectar | Cambia la conexión del dispositivo de esa fila. |
| Confiar en este dispositivo | Cambia la propiedad `Trusted` de BlueZ. No garantiza por sí sola la reconexión automática. |
| Olvidar | Pide confirmación y elimina el dispositivo del adaptador; para volver a usarlo puede ser necesario emparejarlo otra vez. |

La lista se puede filtrar por nombre o dirección y por estado: **Todos**, **Conectados**, **Emparejados** o **Sin emparejar**. Muestra únicamente los dispositivos del adaptador seleccionado.

La batería y la señal aparecen cuando BlueZ ofrece esos datos. La señal puede ser el último valor recibido; no indica una distancia exacta. Si otra aplicación mantiene una búsqueda, el adaptador puede seguir buscando después de detener la búsqueda de este panel.

Sólo se admite un emparejado a la vez desde el panel. Durante el emparejado se bloquea el selector de adaptador para mantener accesible la cancelación.

### Varios dispositivos conectados a la vez

El código no impone un único dispositivo conectado: cada fila tiene su propia orden de conexión y conectar una no ordena desconectar las demás.

Empareja los dispositivos uno a uno y pulsa **Conectar** en cada fila. Después puedes usar el filtro **Conectados** para verlos juntos. La cantidad y las combinaciones que funcionen dependen del adaptador, sus controladores y los perfiles de los dispositivos.

Para reproducir el mismo sonido por dos auriculares o altavoces, además de conectarlos hay que enviar el audio a ambas salidas. PipeWire permite crear una salida combinada; esta configuración corresponde al panel de audio. Marcar **Confiar** no duplica el sonido.

### Reproducir el mismo audio por varios Bluetooth

La versión multisalida de Wild Audio Panel ya admite las salidas Bluetooth publicadas por el servidor de audio. Para formar un grupo:

1. Conecta todos los auriculares o altavoces desde el panel Bluetooth. Empareja primero los que aún no estén emparejados.
2. Abre Wild Audio Panel y entra en la pestaña **Salida**.
3. En **Reproducir en**, marca todos los dispositivos por los que quieres escuchar.
4. Deja marcada **Mover aplicaciones abiertas** para incluir también el audio que ya está sonando, por ejemplo Spotify o el navegador.
5. Pulsa **Aplicar salidas**. La indicación debe pasar a **Salida actual: N dispositivos**.

El panel crea o reutiliza una salida combinada mediante `module-combine-sink`. En PipeWire activa `latency_compensate=true`. Cerrar los paneles no elimina ese grupo; el grupo pertenece al servidor de audio y no es una configuración permanente que el panel restaure tras reiniciar el servidor o el equipo.

La compensación no garantiza sincronía perfecta entre dispositivos Bluetooth diferentes. La capacidad real depende del adaptador, los perfiles y los dispositivos; no hay una cantidad universal garantizada. La lógica se ha comprobado con dos y tres salidas Bluetooth simuladas, sin comprobar la reproducción física.

Si están conectados pero no aparecen en **Salida**, consulta las salidas que ha publicado el servidor:

```bash
pactl list short sinks
```

Si un dispositivo se desconecta, la selección del grupo puede mostrarlo como no disponible. Vuelve a conectarlo y comprueba la selección; si ha cambiado su salida de audio, vuelve a marcarla y aplica el grupo de nuevo.

## Integración con Waybar

En esta configuración, el módulo Bluetooth está en:

```text
~/.config/waybar/modules/bluetooth.jsonc
```

Edita su propiedad `on-click` para que ejecute:

```jsonc
"on-click": "python3 \"$HOME/.config/wild-bluetooth-panel/main.py\"",
```

Conserva la coma si hay otra propiedad a continuación; quítala si es la última. Mantén el resto de la configuración del módulo.

Recarga Waybar:

```bash
pkill -SIGUSR2 waybar
```

`SIGUSR2` recarga Waybar con su comportamiento predeterminado. Un clic abre el panel y el siguiente lo cierra.

## Ventana flotante en Hyprland

Para la configuración Lua utilizada en este equipo, añade esta regla al archivo de reglas que ya carga Hyprland:

```lua
hl.window_rule({
    name = "wild-bluetooth-panel",
    match = {
        title = "^Wild Bluetooth Panel$",
    },
    float = true,
    center = true,
    size = { 1100, 1000 },
})
```

Recarga y comprueba los errores de configuración:

```bash
hyprctl reload
hyprctl configerrors
```

Cierra y vuelve a abrir el panel para aplicar la regla de tamaño al crear la ventana.

Aunque la cabecera visual está eliminada, conserva `title="Wild Bluetooth Panel"` en `BluetoothWindow`: ese título interno permite que la regla identifique la ventana.

## Personalización

### Tamaño de la ventana

En `main.py`, dentro de `BluetoothWindow`:

```python
self.set_default_size(1100, 1000)
```

Si utilizas la regla de Hyprland, cambia también su propiedad `size`; el compositor puede imponer ese tamaño al abrir la ventana.

### Colores y controles

Edita `style.css`. Las clases principales son `.panel`, `.card`, `.device-row`, `.device-name` y `.trust-toggle`.

El checkbox de confianza utiliza estas medidas:

- Indicador: `min-width: 12px` y `min-height: 12px`, más un borde de 1 píxel por lado.
- Texto: `font-size: 11px`.
- Separación del texto: `margin-left: 6px`.
- Rellenos y márgenes del control reiniciados a cero para evitar que el tema lo agrande.

Conserva la clase `trust-toggle` en el checkbox de `main.py` para que se aplique ese estilo. Después de editar Python o CSS, cierra y vuelve a abrir el panel.

## Ver errores

Cierra primero el panel si ya está abierto y ejecútalo desde una terminal:

```bash
python3 -u "$HOME/.config/wild-bluetooth-panel/main.py" 2>&1 | tee /tmp/wild-bluetooth-panel.log
```

Deja esa terminal abierta y reproduce el fallo. La salida se muestra en pantalla y se guarda en `/tmp/wild-bluetooth-panel.log`; cada ejecución de este comando reemplaza ese registro.

Para informar de un fallo, conserva el `Traceback` completo si aparece y anota la acción que lo provoca.

### Conflicto entre Gdk 4 y GTK3

Si aparece `Gdk version '3.0', but '4.0' is already loaded`, verifica que al principio de `main.py` estén ambas declaraciones **antes** del import:

```python
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

from gi.repository import Gdk, Gio, Gtk, Pango
```

### Falta un módulo o el CSS

- `No module named 'gi'`: el intérprete utilizado no tiene disponible PyGObject.
- `No module named 'bluetooth_backend'` o `bluetooth_agent`: comprueba que los archivos estén junto a `main.py`, con sus nombres exactos.
- Error al cargar `style.css`: comprueba que exista junto a `main.py`; si el mensaje señala una línea del CSS, revisa esa línea.

### No aparece el adaptador o no se puede encender

Consulta el servicio y los bloqueos:

```bash
systemctl status bluetooth.service --no-pager
rfkill list bluetooth
```

Si necesitas ver el registro del servicio:

```bash
journalctl -u bluetooth.service -b --no-pager -n 80
```

El panel muestra los errores que recibe, pero no arranca el servicio ni desbloquea `rfkill` automáticamente. Si un dispositivo no aparece durante la búsqueda, comprueba que esté cerca y en modo de emparejado.

### Está conectado, pero no sale audio

Este panel gestiona la conexión Bluetooth. La salida de sonido, el volumen y los perfiles de audio se controlan desde el sistema de sonido o desde Wild Audio Panel.

## Cómo está organizado el código

`BluetoothBackend` recibe las señales de BlueZ y entrega a la interfaz una instantánea del estado mediante `on_state`. `main.py` actualiza las filas existentes en vez de reconstruir la lista completa en cada cambio.

Las operaciones D-Bus son asíncronas. Los controles se deshabilitan mientras su operación está pendiente y el estado mostrado se confirma con BlueZ. `PairingAgent` gestiona las respuestas del usuario durante el emparejado sin bloquear el bucle de GTK ni sustituir al agente predeterminado del escritorio.

## Comprobaciones realizadas

Se han comprobado las importaciones GTK3/Gdk3, la carga del CSS, la ventana de 1100 × 1000, los filtros, los diálogos y la apertura/cierre mediante instancia única. El control de confianza se ha revisado también con un tema de controles sobredimensionados.

Las operaciones y señales se han probado con Gio y D-Bus reales contra un servicio BlueZ simulado. Estas pruebas no sustituyen la comprobación de conexiones con adaptadores y dispositivos físicos en el equipo del usuario.

## Referencias

- [Importaciones y versiones en PyGObject](https://pygobject.gnome.org/guide/imports.html).
- [API de dispositivos de BlueZ](https://bluez.readthedocs.io/en/latest/device-api/).
- [Reglas de ventanas de Hyprland](https://wiki.hypr.land/configuring/core/rules/window-rules/).
- [Manual de configuración de Waybar](https://github.com/Alexays/Waybar/blob/master/man/waybar.5.scd.in).
- [Salidas combinadas en PipeWire](https://docs.pipewire.org/page_module_combine_stream.html).
- [Opciones de module-combine-sink en PipeWire](https://docs.pipewire.org/page_pulse_module_combine_sink.html).
