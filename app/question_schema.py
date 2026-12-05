"""
The format of a question in each round, checked before anything is saved.

Every question is a JSON object with exactly these fields. Text fields are
strings, list fields are lists of strings. Media fields hold a link: an
http(s) URL (Supabase Storage, YouTube, any image host) or a /static/ path.
"""
import re

TEXT, TEXT_LIST, MEDIA, MEDIA_LIST = "text", "text list", "media", "media list"

ROUND_FIELDS = {
	"3-6-9": {"question": TEXT, "answer": TEXT},
	"Open deur": {"question": TEXT, "answers": TEXT_LIST, "image": MEDIA, "video": MEDIA},
	"Puzzel": {"keywords": TEXT_LIST, "answer": TEXT},
	"Galerij": {"images": MEDIA_LIST, "answers": TEXT_LIST},
	"Collectief geheugen": {"answers": TEXT_LIST, "image": MEDIA, "video": MEDIA},
	"Finale": {"question": TEXT, "answers": TEXT_LIST},
}

MEDIA_PATTERN = re.compile(r"^(https?://\S+|/static/\S+)$")

MAX_QUESTIONS_PER_ROUND = 100
GALERIJ_SIZE = 10


class QuestionFormatError(ValueError):
	pass


def _check_media(value, where):
	if value and not MEDIA_PATTERN.match(value):
		raise QuestionFormatError(f"{where}: '{value}' is geen geldige link (begin met https://)")


def normalize_round(round_type, questions):
	"""Return the questions with whitespace trimmed, or raise QuestionFormatError."""
	fields = ROUND_FIELDS.get(round_type)
	if fields is None:
		raise QuestionFormatError(f"Onbekende ronde: {round_type}")
	if not isinstance(questions, list):
		raise QuestionFormatError("Vragen moeten een lijst zijn")
	if len(questions) > MAX_QUESTIONS_PER_ROUND:
		raise QuestionFormatError(f"Maximaal {MAX_QUESTIONS_PER_ROUND} vragen per ronde")

	result = []
	for number, question in enumerate(questions, start=1):
		where = f"Vraag {number}"
		if not isinstance(question, dict):
			raise QuestionFormatError(f"{where}: ongeldig formaat")
		unknown = set(question) - set(fields)
		if unknown:
			raise QuestionFormatError(f"{where}: onbekend veld {', '.join(sorted(unknown))}")

		clean = {}
		for field, kind in fields.items():
			value = question.get(field, [] if kind in (TEXT_LIST, MEDIA_LIST) else "")
			if kind in (TEXT, MEDIA):
				if value is None:
					value = ""
				if not isinstance(value, str):
					raise QuestionFormatError(f"{where}: '{field}' moet tekst zijn")
				value = value.strip()
				if kind == MEDIA:
					_check_media(value, where)
			else:
				if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
					raise QuestionFormatError(f"{where}: '{field}' moet een lijst van teksten zijn")
				value = [v.strip() for v in value]
				if kind == MEDIA_LIST:
					for v in value:
						_check_media(v, where)
			clean[field] = value

		if round_type == "Puzzel" and len(clean["keywords"]) != 4:
			raise QuestionFormatError(f"{where}: een puzzel heeft precies 4 trefwoorden")
		if round_type == "Galerij" and (len(clean["images"]), len(clean["answers"])) != (GALERIJ_SIZE, GALERIJ_SIZE):
			raise QuestionFormatError(f"{where}: een galerij heeft precies {GALERIJ_SIZE} afbeeldingen met elk een antwoord")
		result.append(clean)
	return result
