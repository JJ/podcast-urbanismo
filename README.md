# Podcast de Urbanismo

Podcast con resúmenes generados por IA de la asignatura de Urbanismo de 3º del
grado de Historia del Arte en la UGR.

## Feed del podcast

El feed se publica mediante GitHub Pages en
<https://jj.github.io/podcast-urbanismo/feed.xml>. Añade esta URL al cliente de
podcasts para recibir los nuevos episodios.

`update_feed.py` consulta la carpeta pública de Google Drive
<https://drive.google.com/drive/folders/1Fclae2eMeW22OQT0vWDcX0P1NyZeOwAp>
y genera un canal RSS con todos los archivos `.m4a`. El título se obtiene del
nombre sin extensión, la fecha de publicación de la fecha de creación de Drive y
el identificador estable, el MIME type y el tamaño del resto de sus metadatos.
Los episodios se muestran del más reciente al más antiguo y llevan un número
secuencial para conservar su orden cronológico.

El workflow **Update podcast feed** revisa la carpeta a las 14:00 y 21:00 UTC y confirma
`feed.xml` únicamente cuando encuentra episodios nuevos o cambios en los
metadatos. La carpeta debe seguir compartida como «Cualquier persona con el
enlace puede ver»; no se necesita una API key de Google.

El script se puede ejecutar localmente sin dependencias de terceros:

```console
python update_feed.py
```

La carpeta, el título, la descripción, el autor, el idioma y la URL pública del
feed pueden cambiarse con opciones del script o con las variables
`DRIVE_FOLDER_ID`, `FEED_TITLE`, `FEED_DESCRIPTION`, `FEED_AUTHOR`,
`FEED_LANGUAGE` y `FEED_URL`.

`index.html` es la portada pública del podcast y se genera junto con el feed.
Incluye todos los episodios, reproductores de audio, enlaces de descarga y las
instrucciones de suscripción mediante RSS.

Para cambiar el logo que muestran los clientes, crea las variables de
repositorio `PODCAST_ARTWORK_URL` y, opcionalmente, `EPISODE_ARTWORK_URL` con
URLs HTTPS públicas. La primera define la imagen del podcast; la segunda
define la imagen mostrada para todos los episodios. Si no se define
`EPISODE_ARTWORK_URL`, los episodios usan la imagen del podcast. También se
pueden pasar con `--artwork-url` y `--episode-artwork-url`. La imagen
recomendada es JPG o PNG cuadrada, de al menos 1400 × 1400 píxeles.

Cada episodio puede incluir metadatos propios en dos directorios:

- `descriptions/episodioN.txt`: descripción textual del episodio N.
- `assets/episodioN.png`: logo del episodio N, publicado por GitHub Pages.

`N` corresponde al orden cronológico estable derivado de la fecha de creación
en Drive. Los archivos locales tienen prioridad sobre los metadatos de Drive y
las variables de imagen. Si no existen, la descripción usa el nombre del audio
y la imagen usa la configuración global del podcast.

Para preparar la transcripción y el punto de partida visual de un episodio:

```console
python -m pip install faster-whisper
python generate_episode.py "audio.m4a" N
```

La transcripción y el prompt temporal se guardan en
`.episode-work/episodioN/`, excluido de Git. La skill
`.github/skills/podcast-episode/SKILL.md` documenta el flujo completo para
redactar el resumen, generar la portada y validar ambos archivos.
