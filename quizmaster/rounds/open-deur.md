# Open deur

**In the game:** one question per player. The player with the fewest seconds picks one of the "doors" (the first N questions, N = number of players). The video plays, then the question appears, and the player names as many of the **4 answers** as they can (20 seconds each). The others can add what is still missing.

**Format:** `{"question": "...", "answers": [4 items], "image": "<link>", "video": "<YouTube link>"}`

- `image` is what is shown on the door before it is opened. Leave it empty for a YouTube video: the checker fills in the video's thumbnail.
- `video` is played when the door is chosen. The game always plays from the start: a `t=`/`start=` in the link is ignored.

## How to write them
- The question is open: "Wat weet je over ...?" or "Wat zijn de kenmerken van ...?". The 4 answers are short keywords (1-4 words) that a well-informed player would say, not obscure trivia.
- The video should be about the topic (a short explainer, a trailer, a news clip) and ideally give a hint for 1 or 2 answers, never all 4. 30 seconds to 2 minutes; longer videos can be skipped by the host.
- The three questions of a set must be about equally hard (the player chooses the door), unless each is made `_for` a specific player.
- Good topics: an animal, a country or city, a famous person, a film, a sport, a holiday tradition, a family member (use a home video only if the family provides it).

## Pitfalls
- Answers that overlap ("Londen" and "Engeland").
- A video that literally says all four answers.
- Videos where the owner turned off embedding: the checker's link check catches these.
