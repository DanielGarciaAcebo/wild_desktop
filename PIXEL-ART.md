# Wild Desktop · Pixel art

Tema de escritorio para EndeavourOS con Hyprland. La rama `main` conserva el
escritorio neón. En `pixel-art` el ámbar marca la selección y la ventana activa,
el verde mar los controles encendidos y el coral los avisos.

El fondo y su rotación se configuran exactamente igual que en `main`. El tema no incluye imágenes ni requiere cambiar la carpeta de fondos.

## Probarlo y volver atrás

Estos pasos presuponen que tu repositorio ya está en `~/.config` y que las
aplicaciones están instaladas. Guarda tus cambios antes de cambiar de rama.

1. En `~/.config`, revisa `git status --short`. Si está limpio, ejecuta
   `git fetch origin` para descargar las ramas. La primera vez usa
   `git switch --no-overwrite-ignore --track origin/pixel-art`. En adelante
   basta con `git switch --no-overwrite-ignore pixel-art`.
2. Ejecuta `hyprctl reload` y después `hyprctl configerrors`. Para que también
   se reinicien Waybar y Mako, guarda tu trabajo, cierra la sesión de Hyprland
   y vuelve a entrar.
3. Para recuperar el neón, usa `git switch --no-overwrite-ignore main` y vuelve
   a entrar en la sesión. Los cambios guardados en la otra rama siguen allí.

## Personalizarlo

| Quiero cambiar… | Dónde empezar |
| --- | --- |
| Borde de la ventana activa | En `hypr/hyprland.lua`, cambia `active_border`. El valor `rgba(f5bb69ff)` añade dos cifras de opacidad al color ámbar. |
| Teclas de los escritorios | En `waybar/style.css`, busca `#workspaces button.active`. El relieve se dibuja con dos sombras interiores sin desenfoque. |
| Atardecer del lanzador | En `wofi/style.css`, cada capa de `#outer-box` es un rectángulo. Su tamaño y posición determinan cada escalón del sol. |
| Audio, Bluetooth y archivos | Edita los colores al principio del `style.css` de cada panel Wild y vuelve a abrirlo. La gráfica de audio sigue dibujándose con Cairo. |
| Terminal, información y avisos | `alacritty/alacritty.toml`, `fastfetch/config.jsonc` y `mako/config`, respectivamente. |
