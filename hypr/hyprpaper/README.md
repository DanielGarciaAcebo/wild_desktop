# Wild Pixel · Fondos

**Super + F1** elige otro fondo para los monitores activos. Cada cambio pasa
al siguiente efecto: cascada de bloques, rombo desde el centro y mosaico.
Las cortinas usan la paleta actual y se dibujan detrás de las ventanas.
La rotación también se ejecuta al iniciar la sesión y al volver de suspensión.

## Activar

Se mantiene Hyprpaper. El panel usa GTK 3, PyGObject, Cairo y la extensión
GtkLayerShell. Para probar si están disponibles, ejecuta en tu sesión:

```bash
python3 -c 'import gi, cairo; gi.require_version("Gtk", "3.0"); gi.require_version("GtkLayerShell", "0.1"); gi.require_foreign("cairo"); from gi.repository import Gtk, GtkLayerShell; print("Capa disponible:", GtkLayerShell.is_supported())'
```

Si faltan los paquetes, en EndeavourOS los puedes instalar con
`sudo pacman -S --needed gtk-layer-shell python-gobject python-cairo`.
Si la capa no está disponible, los fondos siguen cambiando sin animación.

El paquete de imágenes es independiente del repositorio. Con el ZIP en
Descargas, el disco HDD montado y la rama `pixel-art` actualizada:

```bash
mkdir -p "$HOME/HDD/walls" &&
unzip -n "$HOME/Descargas/Wild-Pixel-45.zip" -d "$HOME/HDD/walls" &&
hyprctl reload &&
hyprctl configerrors
```

Usa **Super + Mayús + F1** para seleccionar una colección. Se aplica una
imagen y se recuerda la carpeta para los cambios siguientes. Esc cancela.

- **Wild Pixel · Todas las colecciones**: los 45 fondos de `~/HDD/walls/Wild-Pixel`. Es el ajuste inicial.
- **Colección numerada**: solo los tres fondos de esa obra. Si añades imágenes
  al mismo directorio, también entran en la rotación.

Para ver la galería abre `~/HDD/walls/Wild-Pixel/indice.html` en el navegador.
La opción «Copiar comando» permite usar una imagen concreta sin cambiar
la colección guardada. No hace falta abrir la galería para usar los atajos.

## Probar y personalizar

```bash
fondo="$HOME/.config/hypr/hyprpaper/scripts/random_wall.sh"
"$fondo" --prueba        # Imprime qué elegiría, sin aplicarlo
"$fondo" --efecto cascada
"$fondo" --efecto rombo
"$fondo" --efecto mosaico
"$fondo" --efecto ninguno
"$fondo" --todos         # Mezcla de nuevo las 15 colecciones de Wild Pixel
hyprctl hyprpaper listactive
```

En [pixel_transition.py](scripts/pixel_transition.py), `SECONDS` son los
segundos que dura cada pasada. Con `ROWS = 36` cada bloque mide 30 píxeles
en un monitor 1920 × 1080; sube a 54 si prefieres bloques de 20 píxeles.
Los efectos generan una cuadrícula pequeña y amplían sus píxeles sin
suavizarlos. Al cubrir ambos monitores se cambia el fondo, se retira la
cortina y termina el proceso.

[wild_wall.py](scripts/wild_wall.py) consulta los monitores con Hyprland y
envía a cada uno su orden de [Hyprpaper](https://wiki.hypr.land/hypr-ecosystem/user/hyprpaper/).
Omite rutas con comas o saltos de línea y admite espacios. La última imagen,
el efecto y la carpeta se guardan en la caché del usuario. Si cambias de
disco, ajusta `WALLS` o define `WILD_WALL_DIR` en la sesión y adapta la ruta
de arranque en `hyprpaper.conf`.

Al arrancar, Hyprpaper carga Ciudad de Lágrimas hasta que el selector elige
una imagen de la colección activa. Al despertar, se usa la misma selección.
La carpeta superior no se recorre, incluso si falta el paquete. Las imágenes
anteriores se conservan en el disco y quedan fuera de la rotación.
