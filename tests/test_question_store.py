import pytest
from postgrest.exceptions import APIError

from app import question_store as qs


class FailingQuery:
	def __init__(self, error):
		self.error = error

	def execute(self):
		raise self.error


@pytest.mark.parametrize("code, expected", [
	("PT409", qs.Conflict), ("PT404", qs.NotFound), ("23505", qs.Conflict),
	("22023", qs.InvalidInput), ("XX000", qs.StoreUnavailable),
])
def test_database_errors_are_translated(code, expected):
	store = qs.QuestionStore("https://example.supabase.co", "sb_secret_test")
	with pytest.raises(expected):
		store._run(FailingQuery(APIError({"message": "boom", "code": code, "hint": None, "details": None})))


def test_network_errors_mean_unavailable():
	store = qs.QuestionStore("https://example.supabase.co", "sb_secret_test")
	with pytest.raises(qs.StoreUnavailable):
		store._run(FailingQuery(ConnectionError("down")))


def test_missing_settings_mean_unavailable(monkeypatch):
	monkeypatch.delenv("SUPABASE_URL", raising=False)
	monkeypatch.delenv("SUPABASE_SERVICE_KEY", raising=False)
	with pytest.raises(qs.StoreUnavailable, match="SUPABASE_URL"):
		qs.QuestionStore().client


def test_new_secret_key_format_is_accepted():
	assert qs.QuestionStore("https://example.supabase.co", "sb_secret_abc123").client is not None


def test_max_players():
	assert qs.max_players({"Open deur": 3, "Puzzel": 9, "Galerij": 3, "Collectief geheugen": 3}) == 3
	assert qs.max_players({"Open deur": 5, "Puzzel": 9, "Galerij": 5, "Collectief geheugen": 5}) == 3
	assert qs.max_players({}) == 0


@pytest.mark.parametrize("name", ["kerst-2026", "Fam_Staelens", "a"])
def test_valid_set_names(name):
	assert qs.validate_set_name(name) == name


@pytest.mark.parametrize("name", ["", "met spatie", "../etc", "x" * 65, None])
def test_invalid_set_names(name):
	with pytest.raises(qs.InvalidInput):
		qs.validate_set_name(name)
