# Wild Files

Gestor de archivos local en **Python y GTK3**, con el estilo violeta de Wild Audio Panel y Wild Bluetooth Panel. El fondo es translúcido; el texto y los iconos mantienen su opacidad para facilitar la lectura.

Carpeta del proyecto: `~/.config/wild-files-manager/`.

## Archivos y requisitos

| Archivo | Función |
| --- | --- |
| `main.py` | Ventana, navegación, lista, selección, atajos y diálogos. |
| `file_backend.py` | Listado y operaciones de archivos fuera del hilo de la interfaz. |
| `storage_places.py` | Resolución de HDD y SDD_free y montaje asíncrono al pulsar sus accesos. |
| `bookmarks.py` | Guardado de los accesos personales entre ejecuciones. |
| `file_dnd.py` | Arrastrar y soltar archivos y carpetas. |
| `pixel_folders.py` | Iconos de carpeta en bloques de 2 × 2 px con los colores del tema. |
| `style.css` | Colores, tipografía, transparencia y espaciado. |
| `README.md` | Uso, integración y límites de esta versión. |

Necesita Python 3, PyGObject, GTK 3, GdkPixbuf y Gio. En la rama `pixel-art`,
la lista, los accesos, la ruta y la búsqueda usan **Tiny5 a 16 px**. Si no
la ves, [comprueba la instalación de la fuente](../README.md#fuente-y-requisitos)
y cierra el gestor con **Ctrl + Q** antes de abrirlo de nuevo.

El dibujo de las carpetas está en `FOLDER` dentro de `pixel_folders.py`.
Cada carácter representa un bloque: `.` es transparente y los demás
corresponden a los colores de `ROLES`. El icono se reutiliza en todas las
filas y cambia al elegir otro tono con **Super + Mayús + R**.
Los archivos conservan sus iconos según el tipo.

## Ejecutar

Con la rama `pixel-art` en `~/.config`, conserva `wild-themes` junto a
`wild-files-manager`. Pulsa **Super + E** o ejecuta:

```bash
python3 ~/.config/wild-files-manager/main.py
```

Puedes pasar una carpeta al iniciarlo:

```bash
python3 ~/.config/wild-files-manager/main.py "$HOME/Descargas"
```

Usa una ruta que exista en tu equipo. Una segunda ejecución presenta la ventana existente; no la cierra.

## Navegar y trabajar con archivos

- La barra lateral muestra Inicio, Descargas y Documentos configurados en el sistema, HDD, SDD_free y Sistema. Se han retirado Escritorio, Imágenes, Música y Vídeos de los accesos; sus carpetas siguen disponibles al navegar.
- La barra de ruta permite escribir una ubicación directamente.
- El icono de terminal junto a la ruta abre Alacritty en la carpeta que estás viendo. Usa la ubicación ya cargada, aunque hayas escrito otra ruta sin pulsar Intro. Si el programa no está disponible o la carpeta ha desaparecido, muestra un error.
- Al subir o volver a la carpeta padre se selecciona y se muestra la carpeta que acabas de dejar, si está visible.
- Un clic selecciona. Doble clic o Intro entra en la carpeta o abre el archivo con su aplicación predeterminada. Arrastrar una selección de varios elementos conserva el grupo.
- Pulsa Nombre, Tipo, Tamaño o Modificado para ordenar. Repite para invertir el orden. Las carpetas se mantienen arriba y los nombres con números se ordenan de forma natural: `foto2` antes que `foto10`.
- La búsqueda filtra los nombres de la carpeta actual. Se limpia al entrar en otra carpeta y se conserva al recargar con F5. Desde el buscador, pulsa ↓ para seleccionar el primer resultado y luego Intro para abrirlo.
- El icono de carpeta nueva está integrado en el extremo derecho del buscador. Abre el mismo diálogo que `Ctrl + Shift + N`.
- La lista admite selección múltiple para copiar, cortar o enviar varios elementos a la papelera.

Se ha retirado la fila de botones de operaciones. Puedes usar los atajos de teclado o el menú del botón derecho.

Las operaciones disponibles son crear carpetas, renombrar, copiar, cortar, pegar y enviar a la papelera. Los destinos existentes no se sobrescriben: si hay una colisión de nombres, el gestor muestra un error.

### Accesos a HDD y SDD_free

Los dos accesos permanecen visibles. Al pulsarlos, el gestor busca el nombre del disco entre los montajes y volúmenes que publica Gio. Si encuentra el disco ya montado, abre su ubicación. Si está disponible pero sin montar, solicita el montaje de forma asíncrona; el sistema puede pedir autorización en su diálogo habitual. Abrir Wild Files no monta discos automáticamente.

Los accesos conservan también las rutas alternativas `~/HDD` y `~/SDD_free`, confirmadas para este equipo. Se comprueban de forma asíncrona cuando no se encuentra un volumen por nombre. Si no se encuentra, el disco no admite montaje o hay varios candidatos con ese nombre, se muestra un error. No se crean carpetas para simular discos.

Cambiar de ubicación o cerrar el gestor cancela la solicitud pendiente y descarta sus respuestas tardías. Si el sistema ya terminó el montaje, el disco puede quedar montado, pero esa respuesta no cambia la carpeta que estás viendo.

### Añadir tus propios accesos

Pulsa **+** junto a «Lugares» para añadir una carpeta. El diálogo propone la carpeta actual y permite elegir otra y ponerle un nombre. También puedes usar `Ctrl + D` desde la lista de archivos. La ruta se comprueba antes de guardarla.

Los accesos aparecen en la barra lateral y se conservan al cerrar el programa. Con el botón derecho sobre un acceso personal puedes renombrarlo o quitarlo. Quitar el acceso sólo modifica la lista; no elimina la carpeta ni sus archivos. La barra lateral tiene desplazamiento cuando los accesos no caben.

Se guardan en `$XDG_CONFIG_HOME/wild-file-manager/bookmarks.json` si esa variable contiene una ruta absoluta; normalmente se utiliza `~/.config/wild-file-manager/bookmarks.json`. El programa escribe los cambios de forma atómica. Si el archivo está dañado, muestra un error y lo conserva para que puedas recuperarlo.

### Arrastrar archivos

Selecciona uno o varios elementos y arrástralos sobre una carpeta de la lista o sobre un acceso lateral. Dentro de Wild Files se **mueven**; mantén **Ctrl** para copiarlos. También puedes recibir archivos de otro gestor en el espacio vacío de la lista: el destino será la carpeta abierta. Los arrastres externos utilizan la acción de copiar o mover negociada con el otro programa.

Puedes soltar sobre HDD, SDD_free o un acceso personal. Los dos discos se resuelven con el mismo mecanismo que al pulsarlos, incluidas las rutas `~/HDD` y `~/SDD_free`. Si necesitan montaje, la transferencia espera a que termine. Cambiar de ubicación durante esa espera cancela el arrastre pendiente.

La operación se ejecuta en segundo plano y el arrastre no se confirma como terminado hasta recibir el resultado. No se sobrescriben nombres existentes. Si algo falla, el mensaje permanece visible; no se pide al otro programa que vuelva a borrar unos archivos ya movidos.

### Atajos

| Atajo | Acción |
| --- | --- |
| `Ctrl + L` | Editar la ruta. |
| `Ctrl + F` | Buscar en la carpeta actual. |
| `Ctrl + H` | Mostrar u ocultar archivos ocultos. |
| `Alt + Izquierda` / `Alt + Derecha` | Atrás / adelante. |
| `Alt + Arriba` o `Retroceso` en la lista | Subir al directorio padre. |
| `Esc` | Cancelar la edición de la ruta, limpiar el filtro o quitar la selección según el foco. |
| `Ctrl + A` | Seleccionar todos los elementos visibles. |
| `F5` | Recargar. |
| `Ctrl + Shift + N` | Crear carpeta. |
| `Ctrl + D` | Añadir un acceso a una carpeta. |
| `F2` | Renombrar el elemento seleccionado. |
| `Ctrl + C` / `Ctrl + X` / `Ctrl + V` | Copiar / cortar / pegar. |
| `Supr` | Enviar la selección a la papelera, con confirmación. |
| `Ctrl + W` o `Ctrl + Q` | Cerrar cuando no haya una operación de archivos pendiente. |

Cuando escribes en una entrada de texto, copiar, cortar y pegar conservan su función de edición de texto.

### Alcance de esta primera versión

- El portapapeles de archivos es interno a Wild Files. Copia o corta en una carpeta del gestor, navega a otra y pega allí.
- Cortar y pegar y el arrastre permiten mover entre discos. Dentro del mismo sistema de archivos se utiliza un renombrado sin sobrescritura; entre discos se hace una copia completa, se comprueban contenido y metadatos y después se retira el origen.
- Si falla la copia entre discos, el origen se conserva. Si el origen cambia o falla una fase posterior, se detiene la operación y se indican las rutas de los datos conservados. Puede quedar una copia provisional o una copia completa con elementos pendientes en el origen; los mensajes distinguen esos casos.
- El movimiento entre discos rechaza archivos con enlaces duros y carpetas que contienen otros montajes. También se rechaza si no pueden conservarse sus atributos extendidos. Estas situaciones producen un error visible, sin sobrescribir el destino.
- La copia de carpetas es recursiva. Los enlaces simbólicos se copian como enlaces y no se recorren como si fueran carpetas.
- Si una copia falla, se conserva el origen y se indica si puede haber quedado una copia incompleta en el destino. Las operaciones con varios elementos pueden completar sólo una parte; el mensaje indica cuántos se han procesado.
- No se permite copiar o mover una carpeta dentro de sí misma.
- La acción Papelera utiliza la papelera del sistema. Si no está disponible, se informa del error; no se sustituye por un borrado permanente.
- El cierre se bloquea mientras hay una operación de archivos en curso para que pueda terminar.

## Ajustar la transparencia

Busca esta declaración de `.file-panel` en `style.css`:

```css
background: alpha(@base, 0.81);
```

El último valor controla la opacidad del fondo:

| Valor | Resultado |
| --- | --- |
| `0.55` | Más transparente. |
| `0.81` | Ajuste inicial, 81 % de opacidad. |
| `0.85` | Fondo más sólido. |

Después de editarlo, cierra y vuelve a abrir el gestor. La transparencia se aplica al fondo mediante CSS y un visual RGBA; no se reduce la opacidad de toda la ventana.

El desenfoque del fondo lo realiza Hyprland. En el ZIP de configuración usado como referencia estaba activado globalmente.

## Integración con Hyprland

Estos ejemplos usan la configuración **Lua** del equipo.

### Abrir con Super + E mediante `programs`

En la configuración Lua preparada para este equipo, `~/.config/hypr/hyprland.lua` contiene una tabla `local programs`. Sustituye únicamente su línea `fileManager = "nemo",` por:

```lua
    fileManager = 'python3 "$HOME/.config/wild-files-manager/main.py"',
```

El valor es un comando completo: Python ejecuta el archivo de la aplicación. Se conserva la coma porque es una entrada de la tabla Lua.

`~/.config/hypr/config.d/binds.lua` ya contiene este atajo dentro de `return function(programs)`; basta con conservarlo:

```lua
hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(programs.fileManager))
```

La configuración principal pasa la tabla al archivo de atajos con `require("./config.d/binds.lua")(programs)`. No hace falta crear otro archivo `programs.lua`.

Si prefieres poner el comando directamente en el atajo, sustituye la línea anterior por esta. Elige sólo una de las dos formas; no dejes dos asignaciones para `SUPER + E`:

```lua
hl.bind(
    "SUPER + E",
    hl.dsp.exec_cmd('python3 "$HOME/.config/wild-files-manager/main.py"')
)
```

### Ventana flotante y desenfoque

Si quieres que se abra flotante y centrada, añade esta regla al archivo Lua de reglas que ya carga Hyprland:

```lua
hl.window_rule({
    name = "wild-file-manager",
    match = {
        title = "^Wild Files$",
    },
    float = true,
    center = true,
    size = { 1100, 1000 },
    no_blur = false,
})
```

`name` identifica la regla y no tiene que coincidir con el programa. `match.title` sí debe coincidir con el título interno de la ventana: **Wild Files**, con ese espacio y esas mayúsculas. Por eso `title = "^wild-file-manager$"` no identifica esta ventana. El título se conserva aunque no haya una cabecera decorativa visible.

`no_blur = false` permite el desenfoque de esa ventana; el desenfoque global también debe estar habilitado.

Aplica los cambios y comprueba los errores:

```bash
hyprctl reload
hyprctl configerrors
```

Cierra el gestor con `Ctrl + W` y vuelve a abrirlo con `Super + E` para aplicar la regla de tamaño. Ejecutar el comando con una instancia abierta sólo presenta esa ventana. No hace falta cerrar la sesión de Hyprland. Si cambias el tamaño inicial, ajusta tanto `set_default_size(...)` en Python como `size` en la regla de Hyprland.

## Diagnóstico

Para ver los errores de arranque, cierra primero la instancia abierta y ejecuta:

```bash
python3 -u "$HOME/.config/wild-files-manager/main.py" 2>&1 | tee /tmp/wild-files.log
```

El registro se reemplaza cada vez que ejecutas ese comando. Las operaciones de archivos también muestran sus errores en la interfaz.

| Problema | Comprobación |
| --- | --- |
| `No module named 'gi'` | El intérprete utilizado debe tener PyGObject disponible. |
| Conflicto entre GTK3 y Gdk4 | Conserva `gi.require_version("Gtk", "3.0")` y `gi.require_version("Gdk", "3.0")` antes de importar `gi.repository`. |
| No encuentra `file_backend`, `storage_places`, `bookmarks`, `file_dnd`, `pixel_folders` o `style.css` | Guarda los archivos junto a `main.py`, con sus nombres exactos. |
| No permite entrar en una carpeta | Comprueba la ruta y los permisos de tu usuario. |
| No permite pegar | Comprueba que hayas copiado o cortado dentro del gestor y que no exista un destino con el mismo nombre. |
| Un movimiento a otro disco falla | Lee el motivo y las rutas de recuperación del mensaje. Comprueba permisos, espacio y las limitaciones de enlaces duros, submontajes o atributos extendidos. |
| El fondo se ve sólido | Comprueba el alfa del CSS y las reglas de Hyprland que puedan forzar la ventana a ser opaca. |

## Validación

Para probar la navegación sin abrir ventanas, desde `~/.config`:

```bash
python3 -B -m unittest discover -s wild-files-manager/tests -v
```

Estas pruebas utilizan directorios temporales, modelos de GTK3 y eventos sintéticos de GDK. Para comprobar el ratón en tu sesión, filtra una carpeta, ábrela con doble clic, sube con Retroceso y comprueba que sigue seleccionada. Después selecciona dos elementos con Ctrl y arrástralos juntos.

Se han superado 27 pruebas de operaciones de archivos, nueve de persistencia de accesos y siete recorridos de integración con GTK3/Gio reales. Los cinco recorridos nuevos utilizan eventos reales de ratón mediante XTEST: icono de nueva carpeta, gestión de accesos, arrastre múltiple a una carpeta, copia con Ctrl al lateral, error de colisión visible, arrastre externo y movimiento entre sistemas de archivos.

Las pruebas usan carpetas temporales, configuración privada y una papelera aislada. Se ha movido realmente entre el sistema de archivos de trabajo y `/dev/shm`, sin utilizar datos del usuario.

La actualización de la barra lateral supera otras ocho pruebas: resolución por nombre, nombres ambiguos, montaje sólo al pulsar, errores, comprobación asíncrona de la ruta alternativa y cancelación al navegar o cerrar. Los volúmenes se simularon; se usaron `Gtk.MountOperation` y `Gio.Cancellable` reales sin montar ningún disco físico.

La versión anterior se comprobó a 1100 × 1000 con un visual RGBA de 32 bits. El entorno de pruebas no tiene Hyprland: la transparencia del búfer está comprobada, pero el desenfoque debe verificarse en el escritorio real.

## Referencias

- [Visual RGBA en GTK3](https://docs.gtk.org/gtk3/method.Widget.set_visual.html).
- [Atajos Lua de Hyprland](https://wiki.hypr.land/configuring/core/binds/).
- [Reglas de ventanas de Hyprland](https://wiki.hypr.land/configuring/core/rules/window-rules/).
