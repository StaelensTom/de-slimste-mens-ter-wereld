import pytest

from app.question_schema import normalize_round, QuestionFormatError
from tests.conftest import make_round


@pytest.mark.parametrize("round_type", ["3-6-9", "Open deur", "Puzzel", "Galerij", "Collectief geheugen", "Finale"])
def test_valid_rounds_pass(round_type):
	questions = make_round(round_type, 2)
	assert normalize_round(round_type, questions) == questions


def test_text_is_trimmed_and_missing_fields_filled():
	result = normalize_round("Finale", [{"question": "  Vraag  ", "answers": [" a "]}])
	assert result == [{"question": "Vraag", "answers": ["a"]}]
	assert normalize_round("Open deur", [{}])[0] == {"question": "", "answers": [], "image": "", "video": ""}


@pytest.mark.parametrize("round_type, question, message", [
	("Finale", {"question": 5, "answers": []}, "moet tekst zijn"),
	("Finale", {"question": "q", "answers": "a"}, "lijst van teksten"),
	("Finale", {"question": "q", "answers": [], "extra": 1}, "onbekend veld extra"),
	("Open deur", {"question": "q", "answers": [], "image": "foto.png", "video": ""}, "geen geldige link"),
	("Puzzel", {"keywords": ["a", "b", "c"], "answer": "x"}, "precies 4 trefwoorden"),
	("Galerij", {"images": ["https://x/1.png"], "answers": ["a"]}, "precies 10"),
])
def test_invalid_questions_are_rejected(round_type, question, message):
	with pytest.raises(QuestionFormatError, match=message):
		normalize_round(round_type, [question])


def test_static_and_https_links_allowed():
	q = {"question": "q", "answers": [], "image": "/static/media/default/open-deur-1.png", "video": "https://youtu.be/x"}
	assert normalize_round("Open deur", [q]) == [q]


def test_unknown_round_and_non_list():
	with pytest.raises(QuestionFormatError):
		normalize_round("Bogus", [])
	with pytest.raises(QuestionFormatError):
		normalize_round("Finale", {"question": "q"})
