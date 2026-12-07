# Quiz master tools

Tools and playbooks for writing new question sets with Claude (the quiz-master skill) or by hand. Nothing here writes to the database: the result is a backup file that you import in the editor (**Beheer vragenlijsten > backup terugzetten**).

## Workflow
1. Write a **draft**: a set backup (`{"format": "dsmtw-question-set/1", "name": "kerst-2026", "rounds": {...}}`) where each question also carries notes for the quiz master (fields starting with `_`, see below). Each round has a playbook in [`rounds/`](rounds/).
2. Check it:
   ```bash
   python -m quizmaster.check draft.json --against-db --check-links --out kerst-2026.json
   ```
   - `--players N` (default 3) checks there are enough questions for N players.
   - `--against FILE` compares with a downloaded backup (editor: "alles downloaden"); `--against-db` reads all sets in Supabase (needs `SUPABASE_URL` and `SUPABASE_SERVICE_KEY`, read only).
   - `--check-links` checks every video, image and source link (needs internet). Where the internet is blocked, the links are reported as "niet gecontroleerd"; check them in a browser, or use `--list-links` to get the list.
   - `--out FILE` writes the importable file without the `_` notes, only when there are no errors.
3. Import the `--out` file as a new set in the editor, and open it once in the editor to see the images and videos.

## Notes per question (draft only)
| Field | Required | Meaning |
|---|---|---|
| `_difficulty` | yes | `makkelijk`, `gemiddeld` or `moeilijk` |
| `_sources` | yes | links where the answer was checked |
| `_media` | media rounds | where each image/video comes from and why it may be used |
| `_for` | no | the player the question is made for (then difficulty may differ per player) |
| `_notes` | no | anything the quiz master should know (accepted alternatives, the date a fact was checked) |

## What the checker catches
- Everything the game itself refuses (it reuses `app/question_schema.py`) and too few questions for the number of players (`erik/dsmtw.py`).
- Placeholders ("Question 11?", "Answer 1"), empty texts, the wrong number of answers (Open deur 4, Collectief geheugen 5, Finale 5), duplicate answers, answers given away in the question, finale questions phrased as an open list ("Noem 5 ...").
- Puzzel boards (3 puzzles per player) with a keyword twice or a keyword that gives away its answer.
- Videos the game can't play, start times the game ignores, image hosts that block or expire links.
- Missing difficulty, sources or media notes; rounds where players get unequally hard questions.
- Questions that are (almost) the same as another question in the set or in earlier sets.
- With `--check-links`: YouTube videos that are gone, private, or not allowed to be embedded; image links that don't return an image.

## Media rules
Videos and images are shown from their original location, so they must stay online and be allowed to be shown in another site.

**Videos:** YouTube only, and only videos whose owner allows embedding (the link check asks YouTube's oEmbed: 401 means embedding is off). Prefer official channels (broadcasters such as VRT, Ketnet, NOS, official trailers, artists' own channels): those videos stay online. YouTube Shorts work. The game always starts at 0:00.

**Images**, in this order:
1. **Wikimedia Commons**: free licences, hotlinking allowed. Use the file's `upload.wikimedia.org` URL (a thumbnail of about 1280 px wide is fine) and put the file page, author and licence in `_media` (e.g. "Commons: File:X.jpg, CC BY-SA 4.0, door Y").
2. An image you upload yourself in the editor (stored in Supabase): the most reliable option, also for family photos.
3. The YouTube thumbnail of an official, embeddable video (`https://img.youtube.com/vi/<id>/hqdefault.jpg`), for film, series and game characters that are not on Commons.
4. An official website or press page of the subject, with a plain image URL (no `?token=`, `&s=`, `itok=` signatures).

Never use Google image thumbnails (`encrypted-tbn0.gstatic.com`), stock photo sites (iStock, Shutterstock, Freepik), Pinterest, Reddit previews or social media CDNs: they block hotlinking, expire, or aren't licensed for reuse.
