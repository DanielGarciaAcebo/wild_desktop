# Aplicaciones externas

Al elegir un tono, Wild prepara estos archivos en
`~/.config/wild-themes/current/`. **La activación es opcional**: el selector
no abre perfiles ni modifica temas de terceros. Cada cambio renueva los
archivos generados. Si importas una copia, vuelve a importarla para cambiar
de tono. Si usas un enlace, apunta a la ruta con `current/`, sin resolverla
con `realpath`.

## GTK 3 y GTK 4 · acentos

`gtk.css` define nombres de color para selección y acentos. No contiene
reglas globales de widgets, tipografía ni tamaños. Solo lo notarán los temas
que utilicen esos nombres. No sustituye a Orchis y no controla todas las
aplicaciones de libadwaita.

En esta rama GTK 3 ya incluye la siguiente línea en
`~/.config/gtk-3.0/gtk.css`. Si fusionas el tema con tu propia hoja, conserva
el import al principio. Cierra y abre la aplicación que quieras probar.

```css
@import "../wild-themes/current/gtk.css";
```

La misma línea sirve para GTK 4 **solo si** su `gtk.css` es un archivo
propio. En este repositorio `gtk-4.0/gtk.css` y `gtk-dark.css` son enlaces a
Orchis. Déjalos como están: editarlos cambiaría el tema original. Si usas
otro gestor de temas, integra el import en la hoja que gestiones tú.
Para desactivarlo, retira la línea.

## Qt con integración KDE

Si tienes el módulo de colores de KDE, usa su opción de importar esquemas
con `Wild.colors` y selecciona **Wild**. Otra opción es copiar el archivo a
`~/.local/share/color-schemes/` y elegirlo en el módulo. Para volver atrás
selecciona el esquema anterior. En Hyprland, las aplicaciones Qt que no usen
KColorScheme o que impongan su propia paleta pueden ignorarlo.

## Zen Browser

Abre `about:support` y entra en la carpeta de tu perfil. Copia `zen.css`
como `chrome/wild.css` dentro del perfil. Añade al comienzo de
`chrome/userChrome.css` esta línea sin borrar tus reglas:

```css
@import "wild.css";
```

Activa `toolkit.legacyUserProfileCustomizations.stylesheets` en
`about:config` y reinicia Zen. El CSS se limita a la interfaz. Las distintas
versiones y temas del navegador pueden redefinir algunas variables. Para
volver al aspecto anterior retira el import.
[Guía de userChrome de Zen](https://docs.zen-browser.app/guides/live-editing).

## Vesktop y Discord

Si ya usas un cliente con soporte de temas locales de Vencord, abre la
carpeta de temas desde sus ajustes, copia `wild.theme.css` y activa **Wild**
en modo oscuro. Si empleas QuickCSS, puedes pegar ahí su contenido en vez de
activar un tema. Desmarca el tema o quita ese bloque para revertirlo. Discord
sin soporte de CSS personalizado no importa este archivo. Algunas variables
dependen de la versión del cliente.

## Spotify con Spicetify

Con Spicetify ya configurado, apunta el nombre de tu tema y esquema
anteriores. Crea la carpeta `~/.config/spicetify/Themes/Wild/` y copia
dentro **solo** `color.ini` y `user.css` de la carpeta de exportación.
Si prefieres que no haga falta volver a copiarlos, crea en esa carpeta
enlaces a los dos archivos de `current/` con sus mismos nombres.

```bash
spicetify config current_theme Wild color_scheme Wild
spicetify apply
```

Con los enlaces, sigue siendo necesario ejecutar `spicetify apply` al
cambiar de tono; puede reiniciar el cliente. Para volver atrás selecciona
el tema y esquema anteriores y aplícalos.
[Documentación de temas de Spicetify](https://spicetify.app/docs/customization/themes).

## JetBrains

En **Settings → Editor → Color Scheme**, usa el engranaje, **Import Scheme**
y selecciona `Wild.icls`. Cada esquema se llama `Wild` seguido del código
del fondo, así puedes importar las cuatro variantes una vez y elegir entre
ellas en el IDE. Cambia el editor y conserva el tema de las ventanas del IDE.
Para volver atrás, selecciona el esquema anterior.
[Guía de esquemas de JetBrains](https://www.jetbrains.com/help/idea/configuring-colors-and-fonts.html).
