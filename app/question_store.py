"""
Question storage: Supabase is the single source of truth.

Questions live in the `question_sets` and `questions` tables, uploaded media
in the `question-media` Storage bucket. Every read and write goes through
`QuestionStore`; there is no file fallback, so what the editor saves is
exactly what the game plays.
"""
import os
import re
import uuid
from functools import cached_property

from dotenv import load_dotenv

load_dotenv()

# The rounds of the game, in playing order
ROUNDS = ["3-6-9", "Open deur", "Puzzel", "Galerij", "Collectief geheugen", "Finale"]

# Rounds that need at least one question per player
PLAYER_LIMITING_ROUNDS = ["Open deur", "Puzzel", "Galerij", "Collectief geheugen"]
DEFAULT_MAX_PLAYERS = 10

TEMPLATE_SET = "default"
PROTECTED_SETS = {TEMPLATE_SET}

SET_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

MEDIA_BUCKET = "question-media"
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class StoreError(Exception):
	"""A problem the user should see, with the HTTP status to answer with."""

	status = 500

	def __init__(self, message, status=None):
		super().__init__(message)
		if status is not None:
			self.status = status


class StoreUnavailable(StoreError):
	status = 503


class NotFound(StoreError):
	status = 404


class Conflict(StoreError):
	status = 409


class InvalidInput(StoreError):
	status = 400


def max_players(round_counts):
	"""Most players a set supports: each player needs a question in the limiting rounds."""
	counts = [round_counts[r] for r in PLAYER_LIMITING_ROUNDS if round_counts.get(r)]
	return min(counts) if counts else DEFAULT_MAX_PLAYERS


def validate_set_name(name):
	name = (name or "").strip()
	if not SET_NAME_PATTERN.match(name):
		raise InvalidInput("Gebruik 1 tot 64 letters, cijfers, - of _ voor de naam")
	return name


def validate_round(round_type):
	if round_type not in ROUNDS:
		raise NotFound(f"Onbekende ronde: {round_type}")
	return round_type


class QuestionStore:
	def __init__(self, url=None, key=None):
		self._url = url or os.environ.get("SUPABASE_URL")
		self._key = key or os.environ.get("SUPABASE_SERVICE_KEY")

	@cached_property
	def client(self):
		if not self._url or not self._key:
			raise StoreUnavailable("SUPABASE_URL en SUPABASE_SERVICE_KEY zijn niet ingesteld")
		from supabase import create_client
		return create_client(self._url, self._key)

	def _run(self, query):
		"""Execute a query and translate Supabase errors into StoreErrors."""
		from postgrest.exceptions import APIError
		try:
			return query.execute()
		except StoreError:
			raise
		except APIError as e:
			code = getattr(e, "code", None) or ""
			message = getattr(e, "message", None) or str(e)
			if code == "PT409":
				raise Conflict(message)
			if code == "PT404":
				raise NotFound(message)
			if code in ("23505",):
				raise Conflict("Er bestaat al een vragenset met die naam")
			if code in ("22023", "23514"):
				raise InvalidInput(message)
			raise StoreUnavailable(f"Databasefout: {message}")
		except Exception as e:
			raise StoreUnavailable(f"Kan de database niet bereiken: {e}")

	# Question sets

	def list_sets(self):
		"""All sets with their round sizes and max players, sorted by name."""
		rows = self._run(self.client.rpc("question_set_summaries", {})).data or []
		return [{
			"name": row["name"],
			"is_template": bool(row.get("is_template")),
			"updated_at": row.get("updated_at"),
			"round_counts": row.get("round_counts") or {},
			"max_players": max_players(row.get("round_counts") or {}),
		} for row in rows]

	def _set_id(self, name):
		rows = self._run(self.client.table("question_sets")
			.select("id").eq("name", name).limit(1)).data
		if not rows:
			raise NotFound(f"Vragenset '{name}' bestaat niet")
		return rows[0]["id"]

	def create_set(self, name, source=TEMPLATE_SET):
		name = validate_set_name(name)
		self._run(self.client.rpc("create_question_set", {"p_name": name, "p_source": source}))
		return name

	def delete_set(self, name):
		if name in PROTECTED_SETS:
			raise InvalidInput("Deze vragenset kan niet verwijderd worden", status=403)
		set_id = self._set_id(name)
		self._run(self.client.table("question_sets").delete().eq("id", set_id))
		self._delete_media_folder(name)

	# Questions

	def get_set(self, name):
		"""All rounds of a set: {round: [question, ...]}, every round present."""
		set_id = self._set_id(name)
		rows = self._run(self.client.table("questions")
			.select("round_type, position, data")
			.eq("question_set_id", set_id)
			.order("round_type").order("position")).data
		rounds = {r: [] for r in ROUNDS}
		for row in rows:
			rounds.setdefault(row["round_type"], []).append(row["data"])
		return rounds

	def get_round(self, name, round_type):
		"""Questions of one round and the round's version, for save conflicts."""
		validate_round(round_type)
		set_id = self._set_id(name)
		rows = self._run(self.client.table("questions")
			.select("data, updated_at")
			.eq("question_set_id", set_id)
			.eq("round_type", round_type)
			.order("position")).data
		version = max((r["updated_at"] for r in rows), default=None)
		return [r["data"] for r in rows], version

	def save_round(self, name, round_type, questions, expected_version=None, check_version=True):
		"""Replace a round atomically. Raises Conflict if someone saved it in the meantime."""
		validate_round(round_type)
		from app.question_schema import normalize_round, QuestionFormatError
		try:
			questions = normalize_round(round_type, questions)
		except QuestionFormatError as e:
			raise InvalidInput(str(e), status=422)
		result = self._run(self.client.rpc("save_round", {
			"p_set": name,
			"p_round": round_type,
			"p_questions": questions,
			"p_expected_version": expected_version,
			"p_check_version": check_version,
		}))
		return result.data

	# Backups

	def export_set(self, name):
		return {"format": "dsmtw-question-set/1", "name": name, "rounds": self.get_set(name)}

	def import_set(self, name, rounds):
		"""Create a new set from a backup. Every round is checked before anything is written."""
		from app.question_schema import normalize_round, QuestionFormatError
		name = validate_set_name(name)
		if not isinstance(rounds, dict):
			raise InvalidInput("Ongeldig backupbestand: 'rounds' ontbreekt")
		clean = {}
		for round_type, questions in rounds.items():
			validate_round(round_type)
			try:
				clean[round_type] = normalize_round(round_type, questions)
			except QuestionFormatError as e:
				raise InvalidInput(f"{round_type}, {e}", status=422)

		self.create_set(name)
		try:
			for round_type in ROUNDS:
				self.save_round(name, round_type, clean.get(round_type, []), check_version=False)
		except StoreError:
			# Don't leave a half-imported set behind
			self.delete_set(name)
			raise
		return name

	# Media

	def upload_image(self, name, filename, data, content_type=None):
		"""Store an image in the set's Storage folder and return its public URL."""
		self._set_id(name)
		ext = os.path.splitext(filename or "")[1].lower()
		if ext not in IMAGE_EXTENSIONS:
			raise InvalidInput("Ongeldig bestandstype. Gebruik PNG, JPG, GIF of WEBP")
		if len(data) > MAX_UPLOAD_BYTES:
			raise InvalidInput("Bestand is te groot (max 20 MB)")
		path = f"{name}/{uuid.uuid4().hex}{ext}"
		bucket = self.client.storage.from_(MEDIA_BUCKET)
		try:
			bucket.upload(path, data, {"content-type": content_type or "application/octet-stream"})
		except Exception as e:
			raise StoreUnavailable(f"Upload mislukt: {e}")
		return bucket.get_public_url(path).rstrip("?")

	def _delete_media_folder(self, name):
		bucket = self.client.storage.from_(MEDIA_BUCKET)
		try:
			files = bucket.list(name) or []
			paths = [f"{name}/{f['name']}" for f in files if f.get("name")]
			if paths:
				bucket.remove(paths)
		except Exception as e:
			# The set itself is gone; leftover files only cost storage
			print(f"Could not delete media of '{name}': {e}")

	def health_check(self):
		try:
			self._run(self.client.table("question_sets").select("id").limit(1))
			return True
		except StoreError:
			return False


store = QuestionStore()
