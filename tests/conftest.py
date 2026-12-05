import copy

import pytest

from app import create_app
from app import question_store as qs
from app.main import routes


def make_round(round_type, n):
	samples = {
		"3-6-9": {"question": "Vraag?", "answer": "Antwoord"},
		"Open deur": {"question": "Wat weet je?", "answers": ["a", "b", "c", "d"],
					  "image": "https://example.com/x.png", "video": "https://youtu.be/abcdefghijk"},
		"Puzzel": {"keywords": ["k1", "k2", "k3", "k4"], "answer": "antwoord"},
		"Galerij": {"images": [f"https://example.com/{i}.png" for i in range(10)],
					"answers": [f"a{i}" for i in range(10)]},
		"Collectief geheugen": {"answers": ["a", "b", "c", "d", "e"],
								"image": "https://example.com/x.png", "video": "https://youtu.be/abcdefghijk"},
		"Finale": {"question": "Noem er vijf", "answers": ["1", "2", "3", "4", "5"]},
	}
	return [copy.deepcopy(samples[round_type]) for _ in range(n)]


def full_set(players=3):
	sizes = {"3-6-9": 15, "Open deur": players, "Puzzel": 3 * players, "Galerij": players,
			 "Collectief geheugen": players, "Finale": 10}
	return {r: make_round(r, n) for r, n in sizes.items()}


class FakeStore(qs.QuestionStore):
	"""In-memory store with the same behaviour as the Supabase functions."""

	def __init__(self):
		self.sets = {"default": full_set()}
		self.versions = {}
		self.media = []

	def list_sets(self):
		return [{"name": n, "is_template": n == qs.TEMPLATE_SET, "updated_at": None,
				 "round_counts": {r: len(q) for r, q in rounds.items()},
				 "max_players": qs.max_players({r: len(q) for r, q in rounds.items()})}
				for n, rounds in sorted(self.sets.items())]

	def _set_id(self, name):
		if name not in self.sets:
			raise qs.NotFound(f"Vragenset '{name}' bestaat niet")
		return name

	def create_set(self, name, source=qs.TEMPLATE_SET):
		name = qs.validate_set_name(name)
		if name in self.sets:
			raise qs.Conflict("Er bestaat al een vragenset met die naam")
		self.sets[name] = copy.deepcopy(self.sets[source])
		return name

	def delete_set(self, name):
		if name in qs.PROTECTED_SETS:
			raise qs.InvalidInput("Deze vragenset kan niet verwijderd worden", status=403)
		self._set_id(name)
		del self.sets[name]

	def get_set(self, name):
		self._set_id(name)
		return {r: copy.deepcopy(self.sets[name].get(r, [])) for r in qs.ROUNDS}

	def get_round(self, name, round_type):
		qs.validate_round(round_type)
		self._set_id(name)
		return copy.deepcopy(self.sets[name].get(round_type, [])), self.versions.get((name, round_type))

	def save_round(self, name, round_type, questions, expected_version=None, check_version=True):
		from app.question_schema import normalize_round, QuestionFormatError
		qs.validate_round(round_type)
		try:
			questions = normalize_round(round_type, questions)
		except QuestionFormatError as e:
			raise qs.InvalidInput(str(e), status=422)
		self._set_id(name)
		key = (name, round_type)
		if check_version and self.versions.get(key) != expected_version:
			raise qs.Conflict("changed by someone else")
		self.sets[name][round_type] = questions
		self.versions[key] = f"v{len(self.versions) + 1}-{round_type}" if questions else None
		return self.versions[key]

	def upload_image(self, name, filename, data, content_type=None):
		self._set_id(name)
		self.media.append((name, filename, len(data)))
		return f"https://storage.example.com/{name}/{filename}"

	def health_check(self):
		return True


@pytest.fixture
def store(monkeypatch):
	fake = FakeStore()
	monkeypatch.setattr(routes, "store", fake)
	return fake


@pytest.fixture
def app(store, monkeypatch):
	monkeypatch.setenv("EDITOR_PASSWORD", "geheim")
	application = create_app()
	application.config["TESTING"] = True
	return application


@pytest.fixture
def client(app):
	return app.test_client()


@pytest.fixture
def editor(client):
	response = client.post("/login", data={"password": "geheim"})
	assert response.status_code == 302
	return client
