import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from update_feed import DriveFile, build_feed, build_index, parse_shared_folder_html


class FeedTests(unittest.TestCase):
    def test_parse_public_folder_metadata(self) -> None:
        folder_id = "folder-id"
        html = (
            r'["audio-id",["folder-id"],"Un\u0020episodio.m4a","audio\/mp4",'
            r'0,null,0,0,0,1798715138646,1798715048482,null,null,26972831,'
        )
        html = (
            html.replace("[", r"\x5b").replace("]", r"\x5d").replace('"', r"\x22")
        )

        files = parse_shared_folder_html(html, folder_id)

        self.assertEqual(1, len(files))
        self.assertEqual("Un episodio.m4a", files[0].name)
        self.assertEqual(26972831, files[0].size)
        self.assertEqual(
            "2026-12-31T11:04:08.482000+00:00", files[0].created_at.isoformat()
        )

    def test_build_feed_uses_drive_dates_and_stable_ids(self) -> None:
        files = [
            DriveFile(
                id="newer",
                name="Episodio 2.m4a",
                mime_type="audio/mp4",
                created_at=datetime(2026, 2, 2, 12, tzinfo=timezone.utc),
                modified_at=datetime(2026, 2, 3, 12, tzinfo=timezone.utc),
                size=200,
            ),
            DriveFile(
                id="older",
                name="Episodio 1.M4A",
                mime_type="audio/x-m4a",
                created_at=datetime(2026, 2, 1, 12, tzinfo=timezone.utc),
                modified_at=datetime(2026, 2, 1, 12, tzinfo=timezone.utc),
                size=100,
            ),
        ]

        feed = build_feed(
            files,
            title="Prueba",
            description="Descripción",
            author="Autor",
            language="es",
            feed_url="https://example.test/feed.xml",
            podcast_url="https://example.test",
            artwork_url="https://example.test/podcast.jpg",
            episode_artwork_url="https://example.test/episode.jpg",
            descriptions_dir=Path("__missing_descriptions__"),
            assets_dir=Path("__missing_assets__"),
        )
        root = ET.fromstring(feed)
        items = root.findall("./channel/item")

        self.assertEqual(["Episodio 2", "Episodio 1"], [item.findtext("title") for item in items])
        self.assertEqual("gdrive:newer", items[0].findtext("guid"))
        self.assertEqual("200", items[0].find("enclosure").get("length"))
        self.assertEqual("2", items[0].find("{http://www.itunes.com/dtds/podcast-1.0.dtd}episode").text)
        self.assertIn("Mon, 02 Feb 2026 12:00:00 GMT", items[0].findtext("pubDate"))
        self.assertEqual(
            "https://example.test/podcast.jpg",
            root.findtext("./channel/image/url"),
        )
        self.assertEqual(
            "https://example.test/podcast.jpg",
            root.find("./channel/{http://www.itunes.com/dtds/podcast-1.0.dtd}image").get("href"),
        )
        self.assertEqual(
            "https://example.test/episode.jpg",
            items[0].find("{http://www.itunes.com/dtds/podcast-1.0.dtd}image").get("href"),
        )

    def test_episode_artwork_defaults_to_podcast_artwork(self) -> None:
        feed = build_feed(
            [
                DriveFile(
                    id="episode",
                    name="Episodio.m4a",
                    mime_type="audio/mp4",
                    created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                    modified_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                    size=100,
                )
            ],
            title="Prueba",
            description="Descripción",
            author="Autor",
            language="es",
            feed_url="https://example.test/feed.xml",
            podcast_url="https://example.test",
            artwork_url="https://example.test/artwork.jpg",
            descriptions_dir=Path("__missing_descriptions__"),
            assets_dir=Path("__missing_assets__"),
        )

        root = ET.fromstring(feed)
        image = root.find(
            "./channel/item/{http://www.itunes.com/dtds/podcast-1.0.dtd}image"
        )
        self.assertEqual("https://example.test/artwork.jpg", image.get("href"))

    def test_episode_metadata_files_are_used_by_episode_number(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            descriptions = root / "descriptions"
            assets = root / "assets"
            descriptions.mkdir()
            assets.mkdir()
            (descriptions / "episodio1.txt").write_text(
                "Descripción personalizada",
                encoding="utf-8",
            )
            (assets / "episodio1.png").write_bytes(b"png")

            feed = build_feed(
                [
                    DriveFile(
                        id="episode",
                        name="Episodio.m4a",
                        mime_type="audio/mp4",
                        created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                        modified_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                        size=100,
                    )
                ],
                title="Prueba",
                description="Descripción",
                author="Autor",
                language="es",
                feed_url="https://example.test/show/feed.xml",
                podcast_url="https://example.test",
                descriptions_dir=descriptions,
                assets_dir=assets,
                episode_artwork_url="https://example.test/fallback.jpg",
            )

            rss = ET.fromstring(feed)
            item = rss.find("./channel/item")
            self.assertEqual("Descripción personalizada", item.findtext("description"))
            self.assertEqual(
                "https://example.test/show/assets/episodio1.png",
                item.find(
                    "{http://www.itunes.com/dtds/podcast-1.0.dtd}image"
                ).get("href"),
            )

    def test_empty_folder_produces_valid_feed(self) -> None:
        feed = build_feed(
            [],
            title="Prueba",
            description="Descripción",
            author="Autor",
            language="es",
            feed_url="https://example.test/feed.xml",
            podcast_url="https://example.test",
        )

        root = ET.fromstring(feed)
        self.assertEqual([], root.findall("./channel/item"))

    def test_index_links_every_episode_and_feed(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            descriptions = root / "descriptions"
            assets = root / "assets"
            descriptions.mkdir()
            assets.mkdir()

            page = build_index(
                [
                    DriveFile(
                        id="episode",
                        name="Historia_de_la_ciudad.m4a",
                        mime_type="audio/mp4",
                        created_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                        modified_at=datetime(2026, 2, 1, tzinfo=timezone.utc),
                        size=100,
                    )
                ],
                title="Podcast Urbanismo",
                description="Historia urbana",
                feed_url="https://example.test/feed.xml",
                artwork_url="https://example.test/logo.jpg",
                descriptions_dir=descriptions,
                assets_dir=assets,
            )

            self.assertIn('<html lang="es">', page)
            self.assertIn("Historia de la ciudad", page)
            self.assertIn("https://example.test/feed.xml", page)
            self.assertIn("download?id=episode", page)


if __name__ == "__main__":
    unittest.main()
