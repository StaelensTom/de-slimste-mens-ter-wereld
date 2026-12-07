"""Check a generated question set before it is imported into the game.

Usage:
	python -m quizmaster.check draft.json [--players 3] [--against backup.json ...]
		[--against-db] [--check-links] [--list-links] [--out import.json]

The draft is a set backup ({"format": "dsmtw-question-set/1", "name", "rounds"}),
the same file the editor's restore button imports. Questions in a draft may carry
extra fields that start with "_" (notes for the quiz master, never imported):

	_difficulty  "makkelijk", "gemiddeld" or "moeilijk"
	_sources     list of URLs where the answer was checked
	_media       where the media comes from and why it may be reused
	_for         the player a question is meant for (optional)
	_notes       anything else for the quiz master (optional)

The game's own validation (app.question_schema) and playability rules
(erik.dsmtw) are reused, so a set that passes here imports and plays.
--out writes the importable file without the "_" fields, only when there are
no errors. Exit code: 0 when there are no errors, 1 otherwise.
"""
import argparse
import copy
import difflib
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from app.question_schema import ROUND_FIELDS, QuestionFormatError, normalize_round
from erik.dsmtw import ROUNDS, PUZZLES_PER_PLAYER, question_set_problems

BACKUP_FORMAT = "dsmtw-question-set/1"
DIFFICULTIES = ("makkelijk", "gemiddeld", "moeilijk")
META_FIELDS = {"_difficulty", "_sources", "_media", "_for", "_notes"}

# How many answers each round has on the show
ANSWER_COUNTS = {"Open deur": 4, "Collectief geheugen": 5, "Finale": 5}
MEDIA_ROUNDS = {"Open deur", "Galerij", "Collectief geheugen"}
VIDEO_ROUNDS = {"Open deur", "Collectief geheugen"}

# Same patterns as extractYouTubeId in app/static/js/misc/AuxiliaryMedia.js
YOUTUBE_PATTERNS = [
	re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([^&?/]+)"),
	re.compile(r"youtube\.com/shorts/([^&?/]+)"),
]
VIDEO_FILE = re.compile(r"\.(mp4|webm|ogg)(\?.*)?$", re.I)

PLACEHOLDER = re.compile(
	r"^\s*((question|answer|anwser|vraag|antwoord|keyword|trefwoord)\s*\d*\s*\??|todo|tbd|xxx+|\?+|lorem ipsum.*)\s*$",
	re.I)

# Hosts whose links tend to expire or block hotlinking
FRAGILE_HOSTS = ("encrypted-tbn", "gstatic.com", "googleusercontent.com", "lookaside.",
				 "fbcdn.net", "cdninstagram.com", "preview.redd.it", "pinimg.com", "media.istockphoto.com",
				 "shutterstock.com", "freepik.com", "gettyimages")
SIGNED_PARAMS = re.compile(r"[?&](s|sig|signature|token|itok|expires|X-Amz-Signature)=", re.I)

# "Noem 5 ..." / "Noem vijf ..." / "Geef 5 ..." usually asks for 5 out of a longer, open list;
# a finale question must have exactly 5 valid answers ("Noem de 5 ..." / "Welke 5 ..." are fine)
OPEN_FINALE = re.compile(r"^\s*(noem|geef|zeg)\s+(5|vijf)\b", re.I)

MAX_QUESTION_CHARS = 220
MAX_ANSWER_CHARS = 45
MAX_KEYWORD_CHARS = 24


class Report:
	def __init__(self):
		self.errors, self.warnings, self.info = [], [], []

	def error(self, where, message):
		self.errors.append(f"{where}: {message}")

	def warn(self, where, message):
		if f"{where}: {message}" not in self.warnings:
			self.warnings.append(f"{where}: {message}")

	def print(self, out=None):
		out = out or sys.stdout
		for title, items in (("FOUTEN", self.errors), ("WAARSCHUWINGEN", self.warnings), ("INFO", self.info)):
			if items:
				print(f"\n{title} ({len(items)})", file=out)
				for item in items:
					print(f"  - {item}", file=out)
		verdict = "NIET OK" if self.errors else "OK"
		print(f"\n{verdict}: {len(self.errors)} fouten, {len(self.warnings)} waarschuwingen", file=out)


# Helpers

def norm(text):
	"""Lowercase, no accents, no punctuation: for comparing texts."""
	text = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()
	text = re.sub(r"\([^)]*\)", " ", text.lower())
	return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def youtube_id(url):
	for pattern in YOUTUBE_PATTERNS:
		match = pattern.search(url or "")
		if match:
			return match.group(1)
	return None


def strip_meta(question):
	return {k: v for k, v in question.items() if not k.startswith("_")}


def load_rounds(path):
	"""Rounds from a set backup, a full backup (all sets) or a bare {round: [...]} file."""
	with open(path, encoding="utf-8") as f:
		data = json.load(f)
	if isinstance(data, dict) and isinstance(data.get("sets"), list):
		return [(s.get("name", "?"), s.get("rounds") or {}) for s in data["sets"]]
	if isinstance(data, dict) and isinstance(data.get("rounds"), dict):
		return [(data.get("name", path), data["rounds"])]
	if isinstance(data, dict) and set(data) <= set(ROUNDS):
		return [(path, data)]
	raise ValueError(f"{path}: geen vragenset of backup")


def links(rounds):
	"""Every (where, kind, url) in the set."""
	for round_type, questions in rounds.items():
		for n, q in enumerate(questions, start=1):
			if not isinstance(q, dict):
				continue
			where = f"{round_type} #{n}"
			if q.get("video"):
				yield where, "video", q["video"]
			if q.get("image"):
				yield where, "image", q["image"]
			for i, url in enumerate(q.get("images") or [], start=1):
				yield f"{where} afbeelding {i}", "image", url
			for url in q.get("_sources") or []:
				yield where, "source", url


# Checks

def check_schema(rounds, report):
	"""The game's own validation. Returns the clean rounds (or None for rounds that fail)."""
	clean = {}
	for round_type, questions in rounds.items():
		if round_type not in ROUND_FIELDS:
			report.error(round_type, "onbekende ronde")
			continue
		if not isinstance(questions, list):
			report.error(round_type, "moet een lijst van vragen zijn")
			continue
		for n, q in enumerate(questions, start=1):
			if isinstance(q, dict):
				for key in q:
					if key.startswith("_") and key not in META_FIELDS:
						report.warn(f"{round_type} #{n}", f"onbekend notitieveld {key}")
		try:
			clean[round_type] = normalize_round(round_type, [strip_meta(q) if isinstance(q, dict) else q
															 for q in questions])
		except QuestionFormatError as e:
			report.error(round_type, str(e))
	return clean


def check_playable(clean, players, report):
	for problem in question_set_problems(clean, players):
		report.error("Set", f"te weinig vragen voor {players} spelers: {problem}")
	if len(clean.get("3-6-9") or []) > 15:
		report.warn("3-6-9", f"{len(clean['3-6-9'])} vragen, de game speelt er maar 15")
	puzzels = len(clean.get("Puzzel") or [])
	if puzzels % PUZZLES_PER_PLAYER:
		report.warn("Puzzel", f"{puzzels} puzzels: elke speler krijgt er 3 samen, de laatste {puzzels % 3} worden niet gespeeld")
	finale = len(clean.get("Finale") or [])
	if 0 < finale < 8:
		report.warn("Finale", f"maar {finale} vragen: een spannende finale gebruikt er vaak 8 tot 12, daarna begint de lijst opnieuw")


def check_texts(clean, report):
	for round_type, questions in clean.items():
		for n, q in enumerate(questions, start=1):
			where = f"{round_type} #{n}"
			texts = [("vraag", q["question"])] if "question" in q else []
			if "answer" in q:
				texts.append(("antwoord", q["answer"]))
			texts += [("antwoord", a) for a in q.get("answers") or []]
			texts += [("trefwoord", k) for k in q.get("keywords") or []]
			for label, text in texts:
				if not text:
					report.error(where, f"lege {label}")
				elif PLACEHOLDER.match(text):
					report.error(where, f"{label} '{text}' is nog een placeholder")

			if len(q.get("question") or "") > MAX_QUESTION_CHARS:
				report.warn(where, f"vraag is {len(q['question'])} tekens: te lang om voor te lezen, hou het onder {MAX_QUESTION_CHARS}")
			for a in (q.get("answers") or []) + ([q["answer"]] if "answer" in q else []):
				if len(a) > MAX_ANSWER_CHARS:
					report.warn(where, f"antwoord '{a[:30]}...' is lang voor het scherm (max {MAX_ANSWER_CHARS} tekens)")
			for k in q.get("keywords") or []:
				if len(k) > MAX_KEYWORD_CHARS:
					report.warn(where, f"trefwoord '{k}' past slecht in een puzzeltegel (max {MAX_KEYWORD_CHARS} tekens)")

			expected = ANSWER_COUNTS.get(round_type)
			if expected and len(q.get("answers") or []) != expected:
				report.error(where, f"{len(q.get('answers') or [])} antwoorden, deze ronde heeft er {expected}")

			answers = q.get("answers") or []
			seen = {}
			for a in answers:
				key = norm(a)
				if key and key in seen:
					report.error(where, f"antwoord '{a}' staat er twee keer in")
				seen[key] = a

			if round_type == "Finale" and q["question"] and OPEN_FINALE.match(q["question"]):
				report.warn(where, "'" + q["question"][:40] + "...' klinkt als 5 uit een open lijst: een finalevraag heeft "
							"precies 5 juiste antwoorden (bv. 'Welke 5 ...', 'de 5 grootste ...', of 'Buiten A en B: welke 5 ...')")

			if round_type == "Finale" and q["question"]:
				for a in answers:
					if norm(a) and len(norm(a)) > 3 and norm(a) in norm(q["question"]):
						report.warn(where, f"het antwoord '{a}' staat al in de vraag")


def check_puzzles(clean, report):
	puzzles = clean.get("Puzzel") or []
	for board_start in range(0, len(puzzles), PUZZLES_PER_PLAYER):
		board = puzzles[board_start:board_start + PUZZLES_PER_PLAYER]
		where = f"Puzzel bord {board_start // PUZZLES_PER_PLAYER + 1} (#{board_start + 1}-{board_start + len(board)})"
		keywords = [norm(k) for p in board for k in p["keywords"]]
		for k in {k for k in keywords if keywords.count(k) > 1 and k}:
			report.error(where, f"trefwoord '{k}' staat twee keer op hetzelfde bord")
		answers = [norm(p["answer"]) for p in board]
		if len(set(answers)) < len(answers):
			report.error(where, "twee puzzels op hetzelfde bord hebben hetzelfde antwoord")
		for p in board:
			for k in p["keywords"]:
				if norm(p["answer"]) and (norm(p["answer"]) == norm(k) or
										  (len(norm(p["answer"])) > 3 and norm(p["answer"]) in norm(k))):
					report.error(where, f"trefwoord '{k}' verraadt het antwoord '{p['answer']}'")
	all_answers = [norm(p["answer"]) for p in puzzles]
	for a in {a for a in all_answers if all_answers.count(a) > 1 and a}:
		report.warn("Puzzel", f"antwoord '{a}' komt in meer dan één puzzel voor")


def check_media(clean, report):
	for round_type, questions in clean.items():
		if round_type not in MEDIA_ROUNDS:
			continue
		for n, q in enumerate(questions, start=1):
			where = f"{round_type} #{n}"
			if round_type in VIDEO_ROUNDS:
				video = q.get("video") or ""
				if not video:
					report.error(where, "geen video")
				elif not youtube_id(video) and not VIDEO_FILE.search(video):
					report.error(where, f"'{video}' is geen YouTube-link of videobestand dat de game kan afspelen")
				elif re.search(r"[?&](t|start)=", video):
					report.warn(where, "de game negeert het startmoment (t=/start=) in de link: de video speelt vanaf het begin")
				if not q.get("image") and not youtube_id(video):
					report.error(where, "geen afbeelding (de game toont die voor de video speelt)")
			urls = [q["image"]] if q.get("image") else []
			urls += q.get("images") or []
			for url in urls:
				host = urllib.parse.urlparse(url).netloc.lower()
				if any(f in host for f in FRAGILE_HOSTS):
					report.warn(where, f"{host} blokkeert vaak hotlinks of verloopt: kies een vaste bron (Wikimedia Commons, upload in de editor)")
				elif SIGNED_PARAMS.search(url):
					report.warn(where, f"link met handtekening/token kan verlopen: {url[:80]}")
			if round_type == "Galerij":
				dupes = {u for u in q["images"] if q["images"].count(u) > 1}
				for u in dupes:
					report.error(where, f"dezelfde afbeelding staat er twee keer in: {u[:80]}")


def check_meta(rounds, report, require):
	"""Difficulty, sources and media notes of a draft, and a difficulty overview."""
	overview = {}
	for round_type, questions in rounds.items():
		if round_type not in ROUND_FIELDS or not isinstance(questions, list):
			continue
		for n, q in enumerate(questions, start=1):
			if not isinstance(q, dict):
				continue
			where = f"{round_type} #{n}"
			level = q.get("_difficulty")
			if level is None:
				if require:
					report.error(where, "geen _difficulty")
			elif level not in DIFFICULTIES:
				report.error(where, f"_difficulty '{level}' moet een van {', '.join(DIFFICULTIES)} zijn")
			else:
				overview.setdefault(round_type, {}).setdefault(level, 0)
				overview[round_type][level] += 1
			sources = q.get("_sources")
			if sources is None:
				if require:
					report.error(where, "geen _sources: elk antwoord moet nagekeken zijn in een bron")
			elif not isinstance(sources, list) or not sources or \
					not all(isinstance(s, str) and s.startswith(("http://", "https://")) for s in sources):
				report.error(where, "_sources moet een lijst van links zijn")
			if require and round_type in MEDIA_ROUNDS and not q.get("_media"):
				report.error(where, "geen _media: noteer waar de beelden/video vandaan komen en waarom ze herbruikt mogen worden")

	for round_type in ROUNDS:
		if round_type in overview:
			counts = overview[round_type]
			report.info.append(f"Moeilijkheid {round_type}: " +
							   ", ".join(f"{counts.get(level, 0)} {level}" for level in DIFFICULTIES))

	# Rounds where every player gets their own question should be equally hard
	for round_type in ("Open deur", "Galerij", "Collectief geheugen"):
		questions = [q for q in rounds.get(round_type) or [] if isinstance(q, dict)]
		levels = {q.get("_difficulty") for q in questions if q.get("_difficulty") in DIFFICULTIES and not q.get("_for")}
		if len(levels) > 1:
			report.warn(round_type, f"elke speler krijgt één vraag, maar de moeilijkheid verschilt ({', '.join(sorted(levels))}): "
									"maak ze even moeilijk of zet _for per speler")
	puzzles = [q for q in rounds.get("Puzzel") or [] if isinstance(q, dict)]
	board_levels = []
	for start in range(0, len(puzzles) - len(puzzles) % 3, 3):
		levels = [DIFFICULTIES.index(q["_difficulty"]) for q in puzzles[start:start + 3] if q.get("_difficulty") in DIFFICULTIES]
		if levels:
			board_levels.append(sum(levels) / len(levels))
	if board_levels and max(board_levels) - min(board_levels) >= 1:
		report.warn("Puzzel", "de borden zijn niet even moeilijk: wissel puzzels tussen borden")


def existing_questions(sources):
	"""(set name, round, question) for every question in the given sets."""
	for set_name, rounds in sources:
		for round_type, questions in rounds.items():
			for q in questions or []:
				if isinstance(q, dict):
					yield set_name, round_type, q


def is_duplicate(round_type, a, b):
	"""Would players recognise b when they get a? Kept strict: similar templates aren't duplicates."""
	ratio = difflib.SequenceMatcher(None, norm(a.get("question")), norm(b.get("question"))).ratio() \
		if a.get("question") and b.get("question") else 0
	if round_type == "3-6-9":
		same_answer = norm(a.get("answer")) == norm(b.get("answer"))
		return ratio >= 0.92 or (same_answer and ratio >= 0.6)
	if round_type == "Puzzel":
		return norm(a.get("answer")) == norm(b.get("answer")) or \
			len({norm(k) for k in a.get("keywords", [])} & {norm(k) for k in b.get("keywords", [])}) >= 3
	if round_type in VIDEO_ROUNDS and youtube_id(a.get("video")) and youtube_id(a.get("video")) == youtube_id(b.get("video")):
		return True
	if round_type == "Galerij" and set(a.get("images", [])) & set(b.get("images", [])):
		return True
	answers_a = {norm(x) for x in a.get("answers", [])} - {""}
	answers_b = {norm(x) for x in b.get("answers", [])} - {""}
	overlap = len(answers_a & answers_b) / max(1, min(len(answers_a), len(answers_b)))
	return overlap >= 0.6 or ratio >= 0.95


def check_duplicates(clean, others, report):
	# Inside the draft itself, across rounds too for 3-6-9 / Finale questions
	for round_type, questions in clean.items():
		for i, a in enumerate(questions):
			for j in range(i + 1, len(questions)):
				if is_duplicate(round_type, a, questions[j]):
					report.error(f"{round_type} #{i + 1}", f"lijkt op {round_type} #{j + 1} in dezelfde set")
	# Against sets that were already played or prepared
	others = list(others)
	for round_type, questions in clean.items():
		for n, q in enumerate(questions, start=1):
			for set_name, other_round, other in others:
				if other_round == round_type and is_duplicate(round_type, q, other):
					label = other.get("question") or other.get("answer") or ", ".join(other.get("answers", [])[:3])
					report.warn(f"{round_type} #{n}", f"lijkt op een vraag in set '{set_name}': {str(label)[:70]}")
					break


# Links (needs internet)

USER_AGENT = "dsmtw-quizmaster-check/1.0 (+https://github.com/StaelensTom/de-slimste-mens-ter-wereld)"


class Unreachable(Exception):
	"""The network itself failed, so the link could not be judged."""


def _open(url, method="GET", timeout=15):
	request = urllib.request.Request(url, method=method, headers={
		"User-Agent": USER_AGENT, "Range": "bytes=0-2047", "Accept": "*/*"})
	try:
		return urllib.request.urlopen(request, timeout=timeout)
	except urllib.error.HTTPError as e:
		return e
	except (urllib.error.URLError, TimeoutError, OSError) as e:
		raise Unreachable(str(getattr(e, "reason", e)))


def check_youtube(url):
	"""(ok, message) using YouTube's oEmbed: 401 means embedding is turned off."""
	video_id = youtube_id(url)
	watch = f"https://www.youtube.com/watch?v={video_id}"
	response = _open("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(watch, safe=""))
	status = getattr(response, "status", None) or response.code
	if status == 200:
		data = json.loads(response.read().decode("utf-8", "replace"))
		return True, f"'{data.get('title')}' van {data.get('author_name')}"
	if status == 401:
		return False, "de eigenaar staat insluiten niet toe: deze video speelt niet in de game"
	if status in (400, 403, 404):
		return False, "video bestaat niet (meer) of is privé"
	return False, f"YouTube antwoordt {status}"


def check_image(url):
	response = _open(url)
	status = getattr(response, "status", None) or response.code
	if status not in (200, 206):
		return False, f"HTTP {status}"
	kind = response.headers.get("Content-Type", "")
	if not kind.startswith("image/"):
		return False, f"geen afbeelding maar {kind or 'onbekend type'} (link naar een webpagina?)"
	return True, kind


def check_page(url):
	response = _open(url)
	status = getattr(response, "status", None) or response.code
	return (status < 400), f"HTTP {status}"


def check_links(rounds, report, include_sources=True):
	checked, unreachable = {}, []
	for where, kind, url in links(rounds):
		if kind == "source" and not include_sources:
			continue
		if url.startswith("/static/"):
			continue
		key = (kind, url)
		if key not in checked:
			try:
				if kind == "video" and youtube_id(url):
					checked[key] = check_youtube(url)
				elif kind == "video":
					checked[key] = check_page(url)
				elif kind == "image":
					checked[key] = check_image(url)
				else:
					checked[key] = check_page(url)
			except Unreachable as e:
				checked[key] = None
				unreachable.append(url)
				if len(unreachable) == 1:
					report.warn("Links", f"geen internet vanaf hier ({e}): controleer de links in een browser")
		result = checked[key]
		if result is None:
			continue
		ok, message = result
		if not ok:
			(report.error if kind != "source" else report.warn)(where, f"{kind} werkt niet: {message} ({url[:90]})")
		elif kind == "video":
			report.info.append(f"{where}: video {message}")
	if unreachable:
		report.warn("Links", f"{len(set(unreachable))} links niet gecontroleerd (geen verbinding)")
	return unreachable


# Main

def check(data, players=3, others=(), require_meta=None):
	"""Check a draft (a set backup dict). Returns (report, clean importable backup)."""
	report = Report()
	if not isinstance(data, dict) or not isinstance(data.get("rounds"), dict):
		report.error("Bestand", "verwacht {\"format\": \"dsmtw-question-set/1\", \"name\": ..., \"rounds\": {...}}")
		return report, None
	rounds = data["rounds"]
	if require_meta is None:
		require_meta = any(isinstance(q, dict) and any(k.startswith("_") for k in q)
						   for qs in rounds.values() if isinstance(qs, list) for q in qs)

	clean = check_schema(rounds, report)
	check_playable(clean, players, report)
	check_texts(clean, report)
	check_puzzles(clean, report)
	check_media(clean, report)
	check_meta(rounds, report, require_meta)
	check_duplicates(clean, existing_questions(others), report)

	backup = {"format": BACKUP_FORMAT, "name": data.get("name") or "nieuwe-set",
			  "rounds": {r: fill_thumbnails(r, clean.get(r, [])) for r in ROUNDS}}
	return report, backup


def fill_thumbnails(round_type, questions):
	"""Use the YouTube thumbnail when a video question has no image (like the editor does)."""
	questions = copy.deepcopy(questions)
	for q in questions:
		if "image" in q and not q["image"] and youtube_id(q.get("video")):
			q["image"] = f"https://img.youtube.com/vi/{youtube_id(q['video'])}/hqdefault.jpg"
	return questions


def database_sets():
	"""Every set in Supabase (read only). Needs SUPABASE_URL and SUPABASE_SERVICE_KEY."""
	from app.question_store import store
	return [(s["name"], store.get_set(s["name"])) for s in store.list_sets()]


def main(argv=None):
	parser = argparse.ArgumentParser(description="Controleer een vragenset voor De Slimste Mens Ter Wereld.")
	parser.add_argument("draft", help="vragenset (JSON, backupformaat van de editor)")
	parser.add_argument("--players", type=int, default=3, help="aantal spelers (standaard 3)")
	parser.add_argument("--against", action="append", default=[], metavar="FILE",
						help="backup(s) van bestaande sets om dubbele vragen te vinden")
	parser.add_argument("--against-db", action="store_true", help="vergelijk met alle sets in Supabase (alleen lezen)")
	parser.add_argument("--check-links", action="store_true", help="controleer of video's, afbeeldingen en bronnen werken (internet nodig)")
	parser.add_argument("--list-links", action="store_true", help="toon alle links om ze zelf te controleren")
	parser.add_argument("--out", metavar="FILE", help="schrijf het importbestand (zonder _-velden) als er geen fouten zijn")
	args = parser.parse_args(argv)

	with open(args.draft, encoding="utf-8") as f:
		data = json.load(f)
	others = []
	for path in args.against:
		others += load_rounds(path)
	if args.against_db:
		others += database_sets()
	if isinstance(data, dict):
		others = [(n, r) for n, r in others if n != data.get("name")]

	report, backup = check(data, args.players, others)
	if args.check_links and backup is not None:
		check_links(data["rounds"], report)
	if args.list_links and isinstance(data, dict) and isinstance(data.get("rounds"), dict):
		print("LINKS")
		for where, kind, url in links(data["rounds"]):
			print(f"  {kind:6} {where}: {url}")

	report.print()
	if args.out:
		if report.errors:
			print(f"{args.out} niet geschreven: los eerst de fouten op", file=sys.stderr)
		else:
			with open(args.out, "w", encoding="utf-8") as f:
				json.dump(backup, f, ensure_ascii=False, indent=2)
			print(f"Importbestand geschreven: {args.out} (Beheer vragenlijsten > backup terugzetten)")
	return 1 if report.errors else 0


if __name__ == "__main__":
	sys.exit(main())
