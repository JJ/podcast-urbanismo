#!/usr/bin/env python3
"""Generate a podcast RSS feed from audio files in a public Google Drive folder."""

from __future__ import annotations

import argparse
from html import escape
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET


DEFAULT_FOLDER_ID = "1Fclae2eMeW22OQT0vWDcX0P1NyZeOwAp"
DEFAULT_FEED_URL = "https://jj.github.io/podcast-urbanismo/feed.xml"
DEFAULT_ARTWORK_URL = "https://jj.github.io/podcast-urbanismo/logo.jpg"
DRIVE_FOLDER_URL = "https://drive.google.com/drive/folders/{folder_id}?usp=sharing"
ITUNES_NAMESPACE = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM_NAMESPACE = "http://www.w3.org/2005/Atom"

ET.register_namespace("itunes", ITUNES_NAMESPACE)
ET.register_namespace("atom", ATOM_NAMESPACE)


@dataclass(frozen=True)
class DriveFile:
    id: str
    name: str
    mime_type: str
    created_at: datetime
    modified_at: datetime
    size: int
    description: str | None = None

def decode_drive_json(html: str) -> str:
    return re.sub(
        r"\\x([0-9a-fA-F]{2})",
        lambda match: chr(int(match.group(1), 16)),
        html,
    )


def parse_shared_folder_html(html: str, folder_id: str) -> list[DriveFile]:
    decoded = decode_drive_json(html)
    json_string = r'"((?:\\.|[^"\\])*)"'
    pattern = re.compile(
        r'\["(?P<id>[A-Za-z0-9_-]+)",\["'
        + re.escape(folder_id)
        + r'"\],'
        + rf'(?P<name>{json_string}),(?P<mime>{json_string}),'
        + r'0,null,0,0,0,(?P<modified>\d{13}),(?P<created>\d{13}),'
        + r'null,null,(?P<size>\d+),'
    )
    files: dict[str, DriveFile] = {}
    for match in pattern.finditer(decoded):
        name = json.loads(match.group("name"))
        mime_type = json.loads(match.group("mime"))
        if not name.lower().endswith(".m4a"):
            continue
        file_id = match.group("id")
        files[file_id] = DriveFile(
            id=file_id,
            name=name,
            mime_type=mime_type,
            created_at=datetime.fromtimestamp(
                int(match.group("created")) / 1000, timezone.utc
            ),
            modified_at=datetime.fromtimestamp(
                int(match.group("modified")) / 1000, timezone.utc
            ),
            size=int(match.group("size")),
        )
    return list(files.values())


def fetch_drive_files(folder_id: str) -> list[DriveFile]:
    request = Request(
        DRIVE_FOLDER_URL.format(folder_id=folder_id),
        headers={"User-Agent": "podcast-urbanismo-feed-generator/1.0"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            html = response.read().decode("utf-8")
    except HTTPError as error:
        raise RuntimeError(f"Google Drive returned HTTP {error.code}") from error
    except URLError as error:
        raise RuntimeError(f"Could not contact Google Drive: {error.reason}") from error

    files = parse_shared_folder_html(html, folder_id)
    if files or ".m4a" not in html.lower():
        return files
    raise RuntimeError(
        "Google Drive returned M4A files, but their metadata could not be parsed; "
        "the public folder page format may have changed"
    )


def enclosure_url(file_id: str) -> str:
    return (
        "https://drive.usercontent.google.com/download?"
        f"id={quote(file_id, safe='')}&export=download"
    )


def add_text(parent: ET.Element, tag: str, text: str) -> ET.Element:
    element = ET.SubElement(parent, tag)
    element.text = text
    return element


def display_episode_title(name: str) -> str:
    return re.sub(r"[\s_]+", " ", name[:-4]).strip()


def episode_metadata(
    episode_number: int,
    *,
    fallback_description: str,
    fallback_artwork_url: str | None,
    feed_url: str,
    descriptions_dir: Path,
    assets_dir: Path,
) -> tuple[str, str | None]:
    description_path = descriptions_dir / f"episodio{episode_number}.txt"
    if description_path.is_file():
        description = description_path.read_text(encoding="utf-8").strip()
        if not description:
            raise ValueError(f"{description_path} is empty")
    else:
        description = fallback_description

    artwork_path = assets_dir / f"episodio{episode_number}.png"
    artwork_url = (
        urljoin(feed_url, f"assets/episodio{episode_number}.png")
        if artwork_path.is_file()
        else fallback_artwork_url
    )
    return description, artwork_url


def spanish_date(value: datetime) -> str:
    months = (
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    )
    return f"{value.day} de {months[value.month - 1]} de {value.year}"


def build_index(
    files: list[DriveFile],
    *,
    title: str,
    description: str,
    feed_url: str,
    artwork_url: str,
    episode_artwork_url: str | None = None,
    descriptions_dir: Path = Path("descriptions"),
    assets_dir: Path = Path("assets"),
) -> str:
    ordered = sorted(
        files, key=lambda item: (item.created_at, item.id), reverse=True
    )
    episode_numbers = {
        item.id: episode_number
        for episode_number, item in enumerate(
            sorted(files, key=lambda item: (item.created_at, item.id)),
            start=1,
        )
    }
    cards: list[str] = []
    for item in ordered:
        episode_number = episode_numbers[item.id]
        episode_description, item_artwork_url = episode_metadata(
            episode_number,
            fallback_description=item.description or item.name[:-4],
            fallback_artwork_url=episode_artwork_url or artwork_url,
            feed_url=feed_url,
            descriptions_dir=descriptions_dir,
            assets_dir=assets_dir,
        )
        title_text = display_episode_title(item.name)
        image = (
            f'<img class="episode-art" src="{escape(item_artwork_url)}" '
            f'alt="Portada de {escape(title_text)}" width="256" height="256">'
            if item_artwork_url
            else ""
        )
        audio_url = enclosure_url(item.id)
        cards.append(
            f"""
        <article class="episode" id="episodio-{episode_number}">
          {image}
          <div class="episode-copy">
            <p class="eyebrow">Episodio {episode_number} · {spanish_date(item.created_at)}</p>
            <h2>{escape(title_text)}</h2>
            <p>{escape(episode_description)}</p>
            <audio controls preload="none" src="{escape(audio_url)}">Tu navegador no admite reproducción de audio.</audio>
            <div class="episode-links">
              <a href="{escape(audio_url)}" download>Descargar episodio</a>
              <a href="https://drive.google.com/file/d/{quote(item.id, safe='')}/view">Abrir en Google Drive</a>
            </div>
          </div>
        </article>"""
        )

    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{escape(description)}">
  <meta name="theme-color" content="#153f4a">
  <title>{escape(title)}</title>
  <link rel="icon" href="assets/favicon.ico" sizes="any">
  <link rel="icon" type="image/png" href="assets/favicon.png">
  <link rel="alternate" type="application/rss+xml" title="{escape(title)}" href="{escape(feed_url)}">
  <style>
    :root {{
      color-scheme: dark;
      --ink: #102f36;
      --slate: #233c55;
      --teal: #2e7071;
      --sky: #64898b;
      --sand: #edc777;
      --terracotta: #b76a43;
      --burgundy: #6c3e37;
      --paper: #fff5dc;
      --muted: #d4d8cf;
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      background:
        radial-gradient(circle at 15% 8%, rgba(237, 199, 119, .18), transparent 27rem),
        linear-gradient(145deg, var(--ink), var(--slate) 62%, var(--burgundy));
      color: var(--paper);
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      line-height: 1.6;
      min-height: 100vh;
    }}
    a {{ color: var(--sand); }}
    a:hover {{ color: #fff0b7; }}
    .wrap {{ width: min(1120px, calc(100% - 2rem)); margin: 0 auto; }}
    header {{ padding: clamp(3rem, 9vw, 6.5rem) 0 3rem; }}
    .hero {{
      display: grid;
      grid-template-columns: minmax(180px, 320px) 1fr;
      gap: clamp(2rem, 6vw, 5rem);
      align-items: center;
    }}
    .podcast-art {{
      width: 100%;
      aspect-ratio: 1;
      object-fit: cover;
      border: 5px solid var(--sand);
      border-radius: 24%;
      box-shadow: 0 1.5rem 4rem rgba(0, 0, 0, .35);
    }}
    h1, h2 {{ line-height: 1.08; margin: 0; }}
    h1 {{ font-size: clamp(2.6rem, 8vw, 6rem); letter-spacing: -.05em; }}
    h2 {{ font-size: clamp(1.5rem, 4vw, 2.25rem); }}
    .lead {{ max-width: 48rem; font-size: clamp(1.05rem, 2vw, 1.35rem); color: var(--muted); }}
    .actions, .episode-links {{ display: flex; flex-wrap: wrap; gap: .8rem; margin-top: 1.5rem; }}
    .button {{
      display: inline-block;
      padding: .75rem 1.1rem;
      border: 2px solid var(--sand);
      border-radius: 999px;
      background: var(--sand);
      color: var(--ink);
      font-weight: 750;
      text-decoration: none;
    }}
    .button.secondary {{ background: transparent; color: var(--sand); }}
    main {{ padding-bottom: 5rem; }}
    .subscribe {{
      margin: 2rem 0 4rem;
      padding: clamp(1.5rem, 5vw, 3rem);
      border: 1px solid rgba(237, 199, 119, .45);
      border-radius: 1.5rem;
      background: rgba(16, 47, 54, .68);
      box-shadow: 0 1rem 3rem rgba(0, 0, 0, .18);
    }}
    .subscribe-grid {{ display: grid; grid-template-columns: 1fr 1.3fr; gap: 2rem; }}
    .feed-url {{ display: block; width: 100%; margin: .5rem 0 1rem; padding: .8rem; background: #fff5dc; color: #233c55; border-radius: .6rem; overflow-wrap: anywhere; }}
    ol {{ padding-left: 1.25rem; }}
    .episodes-title {{ margin-bottom: 1.5rem; }}
    .episodes {{ display: grid; gap: 1.5rem; }}
    .episode {{
      display: grid;
      grid-template-columns: 256px 1fr;
      overflow: hidden;
      border: 1px solid rgba(237, 199, 119, .3);
      border-radius: 1.25rem;
      background: rgba(255, 245, 220, .98);
      color: #233c55;
      box-shadow: 0 1.2rem 3rem rgba(0, 0, 0, .2);
    }}
    .episode-art {{ width: 100%; height: 100%; object-fit: cover; }}
    .episode-copy {{ padding: clamp(1.25rem, 4vw, 2.5rem); align-self: center; }}
    .eyebrow {{ color: #985338; font-weight: 750; text-transform: uppercase; letter-spacing: .08em; font-size: .78rem; }}
    .episode p {{ white-space: pre-line; }}
    .episode a {{ color: #18565b; font-weight: 700; }}
    audio {{ display: block; width: 100%; margin-top: 1.2rem; accent-color: var(--terracotta); }}
    footer {{ padding: 2rem 0 4rem; text-align: center; color: var(--muted); }}
    @media (max-width: 760px) {{
      .hero, .subscribe-grid, .episode {{ grid-template-columns: 1fr; }}
      .podcast-art {{ width: min(100%, 320px); justify-self: center; }}
      .hero {{ text-align: center; }}
      .actions {{ justify-content: center; }}
      .episode-art {{ width: 100%; height: auto; aspect-ratio: 1; }}
    }}
  </style>
</head>
<body>
  <header class="wrap">
    <div class="hero">
      <img class="podcast-art" src="{escape(artwork_url)}" alt="Logo de {escape(title)}" width="256" height="256">
      <div>
        <p class="eyebrow">Podcast · Historia · Ciudad</p>
        <h1>{escape(title)}</h1>
        <p class="lead">{escape(description)}</p>
        <div class="actions">
          <a class="button" href="#episodios">Escuchar episodios</a>
          <a class="button secondary" href="{escape(feed_url)}">Abrir feed RSS</a>
        </div>
      </div>
    </div>
  </header>
  <main class="wrap">
    <section class="subscribe" aria-labelledby="suscripcion">
      <div class="subscribe-grid">
        <div>
          <p class="eyebrow">Recibe cada estreno</p>
          <h2 id="suscripcion">Suscríbete al podcast</h2>
          <p>Copia esta dirección y añádela como podcast privado o mediante URL en tu aplicación favorita:</p>
          <code class="feed-url">{escape(feed_url)}</code>
          <a href="{escape(feed_url)}">Enlace directo al feed</a>
        </div>
        <ol>
          <li>Abre la opción «Añadir por URL», «Añadir feed» o «Buscar podcast» de tu reproductor.</li>
          <li>Pega la dirección anterior. También puedes pulsar el enlace del feed y elegir tu aplicación.</li>
          <li>Confirma la suscripción para recibir los nuevos episodios automáticamente.</li>
        </ol>
      </div>
    </section>
    <section id="episodios" aria-labelledby="titulo-episodios">
      <p class="eyebrow">Archivo sonoro</p>
      <h2 class="episodes-title" id="titulo-episodios">Todos los episodios</h2>
      <div class="episodes">{''.join(cards)}
      </div>
    </section>
  </main>
  <footer class="wrap">
    <p>{escape(title)} · Escucha los episodios en orden cronológico o suscríbete mediante RSS.</p>
  </footer>
</body>
</html>
"""


def build_feed(
    files: list[DriveFile],
    *,
    title: str,
    description: str,
    author: str,
    language: str,
    feed_url: str,
    podcast_url: str,
    artwork_url: str | None = None,
    episode_artwork_url: str | None = None,
    descriptions_dir: Path = Path("descriptions"),
    assets_dir: Path = Path("assets"),
) -> bytes:
    ordered = sorted(files, key=lambda item: (item.created_at, item.id))
    latest = max(
        (item.modified_at for item in ordered),
        default=datetime.fromtimestamp(0, timezone.utc),
    )

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    add_text(channel, "title", title)
    add_text(channel, "link", podcast_url)
    add_text(channel, "description", description)
    add_text(channel, "language", language)
    add_text(channel, "pubDate", format_datetime(latest, usegmt=True))
    add_text(channel, "lastBuildDate", format_datetime(latest, usegmt=True))
    add_text(channel, "generator", "podcast-urbanismo/update_feed.py")
    if artwork_url:
        image = ET.SubElement(channel, "image")
        add_text(image, "url", artwork_url)
        add_text(image, "title", title)
        add_text(image, "link", podcast_url)
        ET.SubElement(
            channel, f"{{{ITUNES_NAMESPACE}}}image", {"href": artwork_url}
        )
    add_text(channel, f"{{{ITUNES_NAMESPACE}}}author", author)
    add_text(channel, f"{{{ITUNES_NAMESPACE}}}summary", description)
    add_text(channel, f"{{{ITUNES_NAMESPACE}}}explicit", "false")
    add_text(channel, f"{{{ITUNES_NAMESPACE}}}type", "episodic")
    owner = ET.SubElement(channel, f"{{{ITUNES_NAMESPACE}}}owner")
    add_text(owner, f"{{{ITUNES_NAMESPACE}}}name", author)

    self_link = ET.SubElement(channel, f"{{{ATOM_NAMESPACE}}}link")
    self_link.set("href", feed_url)
    self_link.set("rel", "self")
    self_link.set("type", "application/rss+xml")

    for episode_number, item in reversed(list(enumerate(ordered, start=1))):
        episode = ET.SubElement(channel, "item")
        episode_title = item.name[:-4]
        episode_description, item_artwork_url = episode_metadata(
            episode_number,
            fallback_description=item.description or episode_title,
            fallback_artwork_url=episode_artwork_url or artwork_url,
            feed_url=feed_url,
            descriptions_dir=descriptions_dir,
            assets_dir=assets_dir,
        )
        add_text(episode, "title", episode_title)
        add_text(episode, "description", episode_description)
        add_text(
            episode,
            f"{{{ITUNES_NAMESPACE}}}summary",
            episode_description,
        )
        add_text(episode, "pubDate", format_datetime(item.created_at, usegmt=True))
        add_text(episode, "link", f"https://drive.google.com/file/d/{quote(item.id, safe='')}/view")

        guid = add_text(episode, "guid", f"gdrive:{item.id}")
        guid.set("isPermaLink", "false")
        enclosure = ET.SubElement(episode, "enclosure")
        enclosure.set("url", enclosure_url(item.id))
        enclosure.set("type", item.mime_type)
        if item.size:
            enclosure.set("length", str(item.size))

        add_text(episode, f"{{{ITUNES_NAMESPACE}}}author", author)
        add_text(episode, f"{{{ITUNES_NAMESPACE}}}episode", str(episode_number))
        add_text(episode, f"{{{ITUNES_NAMESPACE}}}episodeType", "full")
        if item_artwork_url:
            ET.SubElement(
                episode,
                f"{{{ITUNES_NAMESPACE}}}image",
                {"href": item_artwork_url},
            )

    ET.indent(rss, space="  ")
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--folder-id",
        default=os.environ.get("DRIVE_FOLDER_ID", DEFAULT_FOLDER_ID),
        help="Google Drive folder ID (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("feed.xml"),
        help="RSS output path (default: %(default)s)",
    )
    parser.add_argument(
        "--index-output",
        type=Path,
        default=Path("index.html"),
        help="HTML index output path (default: %(default)s)",
    )
    parser.add_argument(
        "--feed-url",
        default=os.environ.get("FEED_URL", DEFAULT_FEED_URL),
        help="Public URL of feed.xml",
    )
    parser.add_argument(
        "--podcast-url",
        default=os.environ.get("PODCAST_URL", f"https://drive.google.com/drive/folders/{DEFAULT_FOLDER_ID}"),
        help="Public podcast/channel home page",
    )
    parser.add_argument("--title", default=os.environ.get("FEED_TITLE", "Podcast Urbanismo"))
    parser.add_argument(
        "--description",
        default=os.environ.get(
            "FEED_DESCRIPTION",
            "Podcast con resúmenes generados por IA de urbanismo",
        ),
    )
    parser.add_argument("--author", default=os.environ.get("FEED_AUTHOR", "Podcast Urbanismo"))
    parser.add_argument("--language", default=os.environ.get("FEED_LANGUAGE", "es"))
    parser.add_argument(
        "--artwork-url",
        default=os.environ.get("PODCAST_ARTWORK_URL", DEFAULT_ARTWORK_URL),
        help="Public HTTPS URL for podcast artwork",
    )
    parser.add_argument(
        "--episode-artwork-url",
        default=os.environ.get("EPISODE_ARTWORK_URL"),
        help="Public HTTPS URL for every episode; defaults to --artwork-url",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    try:
        files = fetch_drive_files(args.folder_id)
        feed = build_feed(
            files,
            title=args.title,
            description=args.description,
            author=args.author,
            language=args.language,
            feed_url=args.feed_url,
            podcast_url=args.podcast_url,
            artwork_url=args.artwork_url,
            episode_artwork_url=args.episode_artwork_url,
        )
        index = build_index(
            files,
            title=args.title,
            description=args.description,
            feed_url=args.feed_url,
            artwork_url=args.artwork_url,
            episode_artwork_url=args.episode_artwork_url,
        )
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(f"Could not update podcast feed: {error}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(f"{args.output.suffix}.tmp")
    temporary.write_bytes(feed)
    temporary.replace(args.output)
    index_temporary = args.index_output.with_suffix(f"{args.index_output.suffix}.tmp")
    index_temporary.write_text(index, encoding="utf-8")
    index_temporary.replace(args.index_output)
    print(f"Wrote {len(files)} M4A episode(s) to {args.output}")
    print(f"Wrote episode index to {args.index_output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
