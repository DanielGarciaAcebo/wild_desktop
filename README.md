# Wild Desktop · EndeavourOS + Hyprland

Cuatro paletas para el mismo escritorio. **Super + Mayús + R** abre el selector de Wofi.
La última elección se conserva al cerrar sesión. La rama `main` guarda la versión neón.

| Atajo | Acción |
| --- | --- |
| Super + R | Abrir las aplicaciones en Wofi compacto |
| Super + Mayús + R | Elegir un tono con las flechas y Enter. Esc cancela |
| Super + Ctrl + R | Pasar al siguiente: Mora → Lavanda → Malva → Berenjena |
| Super + T | Abrir Alacritty |
| Super + E | Abrir el gestor de archivos Wild |
| Super + F1 | Cambiar el fondo en todos los monitores y alternar cascada, rombo y mosaico |
| Super + Mayús + F1 | Elegir la colección de fondos en Wofi |

| Tono | Fondo | Selección |
| --- | --- | --- |
| Mora | `#39284C` | `#CFADDF` |
| Lavanda | `#504560` | `#E5CEF2` |
| Malva | `#302A3D` | `#BCAACC` |
| Berenjena | `#261B30` | `#BF96B4` |

## Activar en el equipo original

Este repositorio es el contenido de **~/.config**. Los comandos presuponen que ya es
tu repositorio local y que usas Hyprland con configuración Lua. Para otro equipo,
revisa primero los monitores, los discos y las rutas de los programas del usuario.

1. Ejecuta `cd ~/.config` y `git status --short`. Si ves modificaciones, consérvalas
   antes de cambiar de rama. Por ejemplo, guarda solo los cambios locales de interfaz
   con `git stash push -m "Mi interfaz anterior" -- waybar wofi hypr`. Puedes
   revisar esa copia con `git stash show -p`. No apliques el stash entero sobre
   los estilos nuevos sin revisar las diferencias.
2. Descarga la rama:

```bash
cd ~/.config &&
git fetch origin &&
git switch --no-overwrite-ignore pixel-art &&
git merge --ff-only origin/pixel-art
```

3. Genera las hojas de estilo y recarga. Si vas a usar Tiny5 por primera vez,
   sigue antes el apartado de fuente.

```bash
cd ~/.config &&
python3 -B wild-themes/main.py --recargar &&
hyprctl configerrors
```

Al iniciar sesión, Hyprland prepara los archivos de color antes de lanzar Waybar
y Mako. La primera vez vuelve a abrir las aplicaciones y los paneles que ya estaban
en ejecución: el código nuevo no sustituye al proceso antiguo. Si algún programa
mantiene su configuración anterior, cierra sesión y vuelve a entrar.

## Fuente y requisitos

Se utiliza Python 3.11 o posterior, Wofi, Waybar, Hyprland con Lua, procps-ng
y, para los paneles, PyGObject, GTK 3 y Cairo. Las aplicaciones y sus
dependencias de audio y Bluetooth deben estar instaladas. Se conserva la fuente
Nerd para iconos. Si aún no tienes Tiny5, puedes copiar la versión incluida:

```bash
mkdir -p ~/.local/share/fonts &&
cp -n ~/.config/wild-themes/fonts/Tiny5-Regular.ttf ~/.local/share/fonts/ &&
fc-cache -f ~/.local/share/fonts
```

[Tiny5 de Gissio](https://github.com/Gissio/font_Tiny5) se distribuye con su
[licencia SIL OFL](wild-themes/fonts/OFL.txt). Sin Tiny5 se usa una fuente
alternativa. No hace falta copiar la fuente en cada cambio.

## Uso desde la terminal

```bash
cd ~/.config
python3 -B wild-themes/main.py --actual
python3 -B wild-themes/main.py Lavanda
python3 -B wild-themes/main.py --siguiente
python3 -B wild-themes/main.py --lista
```

Para comparar las paletas localmente, ejecuta `python3 -B wild-themes/main.py --ensure`
y abre `wild-themes/preview.html` desde el navegador. La vista previa no cambia la sesión.

- **Directo:** Waybar, Wofi al abrirlo, bordes de Hyprland, Mako y paneles Wild
  (audio, Bluetooth y archivos). Alacritty importa los colores y Fastfetch
  usa su paleta ANSI la próxima vez que se ejecute.
- **Según la aplicación:** los acentos GTK 3 se aplican en temas compatibles.
  Para GTK 4, Qt/KDE, Zen, Vesktop, Spotify y JetBrains hay
  [exportaciones y pasos de activación](wild-themes/EXTRAS.md). El selector
  no modifica perfiles ni reinicia clientes externos.

Consulta [cómo funciona y cómo personalizarlo](PIXEL-ART.md). Para volver al
escritorio neón, guarda tus cambios, ejecuta `git switch --no-overwrite-ignore main`
desde el repositorio y vuelve a entrar en tu sesión. La [rotación y las transiciones](hypr/hyprpaper/README.md)
usan tus imágenes locales. El tono elegido cambia los colores de la transición, no los PNG.
