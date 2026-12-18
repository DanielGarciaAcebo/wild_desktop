# Cómo se propaga el color

La paleta se edita una vez en [wild-themes/themes](wild-themes/themes).
Cada JSON tiene un nombre y nueve colores `#RRGGBB`.

| Clave | Uso |
| --- | --- |
| `borde`, `base`, `placa` | Contorno, fondo y superficies elevadas |
| `canto`, `malva` | Borde activo y selección |
| `texto`, `suave` | Texto principal y secundario |
| `salvia`, `rosa` | Conexiones y alertas |

1. [main.py](wild-themes/main.py) muestra las muestras en Wofi o procesa el
   nombre que le das. El atajo está en [binds.lua](hypr/config.d/binds.lua).
2. [theme_manager.py](wild-themes/theme_manager.py) valida los colores y prepara
   los archivos de `wild-themes/current/`. Los reemplaza individualmente sin
   exponer archivos a medio escribir. Guarda la elección en `theme.json` al
   final. Esa carpeta es local: cambiar de tono no crea cambios para Git.
3. [Waybar](waybar/style.css) importa `palette.css`. Sus tres bloques usan
   franjas cada vez más cortas, con 7 px menos por lado en cada escalón.
   [Wofi](wofi/style.css) utiliza los mismos tonos por posición con
   `wofi.colors`. La aplicación ocupa el 54 % de ancho y el 78 % de alto,
   con iconos de 24 px, letra de 13 px y buscador de 14 px.
4. [Hyprland](hypr/hyprland.lua) lee únicamente los códigos para los bordes.
   [Los paneles](wild-themes/panel_theme.py) detectan el cambio de CSS en
   un segundo. En audio también se actualizan las barras de Cairo, sin
   reiniciar la captura ni modificar el cálculo de señal.
5. [terminal.py](wild-themes/terminal.py) prepara los colores de Alacritty
   y Mako. [extras.py](wild-themes/extras.py) genera las exportaciones.
   Al ejecutar el selector fuera de `~/.config` se generan los archivos
   de esa copia sin mandar señales a tu escritorio.

## Añadir un quinto tono

Duplica `wild-themes/themes/mora.json` con un nombre de archivo en minúsculas,
por ejemplo `uva.json`. Cambia `name` a `Uva`, ajusta los colores y ejecuta
`python3 -B wild-themes/main.py Uva`. Para versionarlo, añade
`!/wild-themes/themes/uva.json` al final de tu `.gitignore`.
El selector descubre los JSON al abrirse; no tienes que modificar Python.

## Ajustes y diagnóstico

- El tamaño y las columnas están en [wofi/config](wofi/config); las fuentes,
  la flecha y el espacio entre filas, en [wofi/style.css](wofi/style.css).
- Para la barra, edita [config.jsonc](waybar/config.jsonc) y su CSS. Conserva
  el import inicial. Los atajos que ejecutan acciones siguen dentro de
  [waybar/modules](waybar/modules).
- Si falta un archivo de color, usa `python3 -B wild-themes/main.py --recargar`.
  Si se estropeó el identificador local, selecciona por nombre, por ejemplo
  `python3 -B wild-themes/main.py Mora`.
- Para probar sin avisar a las aplicaciones usa `--sin-recargar` en una copia
  aparte. En tu configuración real, los programas que observan sus archivos
  pueden ver los cambios aunque no se les envíe ninguna señal.
- Las pruebas usan directorios temporales: `python3 -B -m unittest discover -s wild-themes/tests -v`.
