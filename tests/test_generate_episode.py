import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from generate_episode import artwork_prompt, episode_title, prepare_episode


class GenerateEpisodeTests(unittest.TestCase):
    def test_episode_title_replaces_filename_separators(self) -> None:
        title = episode_title(Path("La_lógica_oculta_de_la_ciudad_islámica.m4a"))

        self.assertEqual("La lógica oculta de la ciudad islámica", title)

    def test_artwork_prompt_preserves_episode_title_and_constraints(self) -> None:
        prompt = artwork_prompt("La lógica oculta")

        self.assertIn("La lógica oculta", prompt)
        self.assertIn("no text", prompt)
        self.assertIn("1024x1024", prompt)

    def test_prepare_episode_writes_transcript_and_prompt(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "La_ciudad.m4a"
            audio.write_bytes(b"audio")
            segments = [
                SimpleNamespace(start=1.25, end=3.5, text=" Una ciudad islámica. ")
            ]

            with patch(
                "generate_episode.transcribe",
                return_value=(
                    "[1.2-3.5] Una ciudad islámica.\n",
                    3.5,
                ),
            ):
                transcript, prompt = prepare_episode(
                    audio,
                    4,
                    work_dir=root / "work",
                )

            self.assertEqual(
                "[1.2-3.5] Una ciudad islámica.\n",
                transcript.read_text(encoding="utf-8"),
            )
            self.assertIn("La ciudad", prompt.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
