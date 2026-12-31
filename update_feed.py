#!/usr/bin/env python3
"""Generate a podcast RSS feed from audio files in a public Google Drive folder."""

from __future__ import annotations

import argparse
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
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        print(f"Could not update podcast feed: {error}", file=sys.stderr)
        return 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix(f"{args.output.suffix}.tmp")
    temporary.write_bytes(feed)
    temporary.replace(args.output)
    print(f"Wrote {len(files)} M4A episode(s) to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
