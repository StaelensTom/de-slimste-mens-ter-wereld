# Puzzel

**In the game:** each player gets a board of **12 keywords**: the next 3 puzzles of the list, shuffled. They look for the 3 connections (30 seconds each). So puzzles 1-3 are board 1, 4-6 board 2, 7-9 board 3: with 3 players you need exactly 9.

**Format:** `{"keywords": [4 items], "answer": "..."}`

## How to write them
- Design per **board**, not per puzzle. A good board has 3 answers from different worlds and 2-4 keywords that seem to fit another answer on the same board (decoys). Example: answers "Planeten", "Chocoladerepen", "Sterrenbeelden" with keywords "Mars", "Venus", "Leeuw" create doubt.
- Each keyword belongs to exactly one answer, and once the answer is known nobody can argue about it.
- Keywords are short (max about 3 words, they must fit a tile) and never contain the answer itself.
- The answer is a single word or short term that a player would say aloud ("Lego", "Kerstmarkt", "Urbanus"). Vague connections like "Dingen die je in een bos vindt" don't work.
- Order within a puzzle: no meaning (they are shuffled), but avoid 4 keywords that all give it away at once.
- The 3 boards must be about equally hard: the checker compares the average `_difficulty` per board.

## Pitfalls
- The same keyword twice on a board (the checker flags it).
- Answers that are categories of each other ("Fruit" and "Appels").
- Inside jokes are great for a family quiz, but keep them understandable for everyone playing.
