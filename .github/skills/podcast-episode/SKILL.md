---
name: podcast-episode
description: Generate a faithful Spanish summary and matching logo from a local M4A episode of Podcast Urbanismo. Use when an episode number and audio file are supplied.
---

1. Confirm that the requested episode number matches its chronological position.
2. Run:

   ```console
   python generate_episode.py "PATH/TO/AUDIO.m4a" EPISODE_NUMBER
   ```

3. Read `.episode-work/episodioEPISODE_NUMBER/transcripcion.txt` completely.
   Summarize the ideas and examples actually present in the audio. Keep the
   editorial scope, Spanish tone and length of the existing
   `descriptions/episodioN.txt` files. Do not infer facts from the title alone.
4. Write the summary to
   `descriptions/episodioEPISODE_NUMBER.txt`.
5. Use `.episode-work/episodioEPISODE_NUMBER/logo-prompt.txt` as the base prompt.
   Expand it with symbols, architecture and historical settings from the
   transcript. Generate a 1024x1024 PNG with no text, watermark, people or
   photorealism, and save it as `assets/episodioEPISODE_NUMBER.png`.
6. Verify that the summary is non-empty and the artwork is a valid square PNG.
   Run the focused repository tests with:

   ```console
   python -m unittest discover -s tests -v
   ```

Preserve unrelated worktree changes. Do not commit the preparation directory.
