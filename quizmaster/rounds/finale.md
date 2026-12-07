# Finale

**In the game:** the two finalists face each other. Each question has **5 answers**; every correct answer takes 20 seconds from the other finalist. Questions are used in order until someone reaches 0 seconds; if the list runs out it starts over, so a set needs 10-13 questions.

**Format:** `{"question": "...", "answers": [5 items]}`

## The strict rule: exactly 5 valid answers
Every finale question has **exactly 5 correct answers, no more**. Never "name 5 out of a longer list": the quiz master must be able to say "fout" to anything that is not on the card, and both finalists chase the same 5 answers. If you can think of a sixth answer that a player could defend, the question is wrong.

Three ways to get a closed list:
1. **A fixed group of exactly 5**: "Welke 5 kleuren hebben de Olympische ringen?", "Welke 5 oceanen zijn er?", "Welke 5 dieren horen bij de Big Five?", "Met welke 5 toestellen turnen ze bij de ritmische gymnastiek?".
2. **A ranked top 5 from a source that gives the exact ranking**: "Wat zijn de 5 grootste planeten van ons zonnestelsel?", "Welke 5 clubs werden het vaakst Belgisch kampioen?". Check that there is no tie at place 5 and that the ranking criterion is said in the question (area or population, men or women, as of which date).
3. **A group of 6 to 8, minus the ones you name**: "Bij het turnen voor mannen zijn er 6 toestellen. Buiten de rekstok: welke 5 zijn de andere?", "Buiten Brazilië, Duitsland en Italië: welke 5 landen werden ooit wereldkampioen voetbal?". Name the excluded answers in the question, never ask "5 of the 6".

Good versus bad:

| Bad (open list) | Good (exactly 5) |
|---|---|
| Noem 5 wilde katachtigen. | Welke 5 katachtigen horen bij de grote katten (geslacht Panthera)? |
| Noem 5 films van Pixar. | Buiten Toy Story: welke 5 Pixar-films kregen een vervolg of voorloper in de bioscoop? |
| Noem 5 landen die wereldkampioen voetbal werden. | Buiten Brazilië, Duitsland en Italië: welke 5 landen werden ooit wereldkampioen? |
| Noem 5 van de 6 toestellen bij het turnen voor mannen. | Buiten de rekstok: welke 5 andere toestellen zijn er bij het turnen voor mannen? |
| Noem 5 vogels die niet kunnen vliegen. | Welke 5 loopvogels leven er vandaag nog? |
| Noem 5 Belgische clubs in eerste klasse. | Buiten Club Brugge en Anderlecht: welke 5 clubs werden sinds 2000 Belgisch kampioen? |

Phrase the question with "Welke 5 ...", "de 5 ...", or "Buiten A en B: welke 5 ...". A question that starts with "Noem 5 ..." or "Geef 5 ..." usually hides an open list; the checker warns about it.

In `_notes`, write why the list is closed (the source's count, the date a changing list was checked) and the near misses the quiz master should refuse ("Niet goed: cheeta (geen Panthera)"). Alternatives in brackets are other names for the same answer, never extra answers.

## How to write them
- Read-aloud length: one sentence, at most two. Don't put any of the 5 answers in the question (the excluded ones may be named).
- Answers are short; put other names for the same answer in brackets ("Pikhouweel (pickaxe)").
- Order the questions from easier to harder: the first few decide whether the finale is exciting.
- Topics should be fair to both finalists, who could be any two players: avoid questions only one generation knows.

## Pitfalls
- Lists that change (current league, latest winners, newest films): check them as of today and note the date.
- Lists that sources count differently (4 or 5 oceans, 6 or 7 continents): only use them when the question makes the count clear, and say so in `_notes`.
- Reusing lists from earlier sets (the duplicate check compares answers).
