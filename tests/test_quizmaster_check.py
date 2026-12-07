import copy
import json

import pytest

from quizmaster import check as qc
from tests.conftest import full_set


QUESTIONS_369 = [
	("Wat is de hoofdstad van Italie?", "Rome"), ("Hoeveel poten heeft een spin?", "Acht"),
	("Welke kleur krijg je door blauw en geel te mengen?", "Groen"), ("Wie schreef Harry Potter?", "J.K. Rowling"),
	("Hoe heet het jong van een koe?", "Kalf"), ("In welk land staat de Taj Mahal?", "India"),
	("Hoeveel minuten duurt een voetbalmatch zonder verlengingen?", "90"), ("Welk gas ademen planten uit?", "Zuurstof"),
	("Op welk continent ligt Egypte?", "Afrika"), ("Welk instrument heeft 88 toetsen?", "Piano"),
	("Wat is het grootste zoogdier ter wereld?", "Blauwe vinvis"), ("Welke rivier stroomt door Antwerpen?", "Schelde"),
	("Hoeveel spelers staan er per ploeg op een hockeyveld?", "Elf"), ("Wie schilderde de Mona Lisa?", "Leonardo da Vinci"),
	("Wat is de chemische formule van water?", "H2O"),
]
FINALE = ["Noem de vijf Vlaamse provincies", "Welke oceanen kent u", "Welke vijf zintuigen", "Welke vijf smaken",
		  "Benoem je vingers", "Welke vijf continenten", "Wat zijn de seizoenen plus feestdagen", "Kleuren van de regenboog",
		  "Muzieknoten van de toonladder", "Dagen van de werkweek"]


def good_draft(players=3):
	"""A playable set with distinct questions and the quiz master's notes."""
	rounds = full_set(players)
	for q, (question, answer) in zip(rounds["3-6-9"], QUESTIONS_369):
		q.update(question=question, answer=answer)
	words = ["appel", "boom", "citroen", "dak", "ezel", "fiets", "gitaar", "huis", "iglo", "jas", "kat", "lamp",
			 "maan", "neus", "oog", "pen", "quiz", "roos", "sok", "tafel", "uil", "vis", "wolk", "xylofoon",
			 "yoghurt", "zon", "anker", "bril", "clown", "deur", "emmer", "fluit", "gans", "hoed", "inkt", "jurk"]
	for n, q in enumerate(rounds["Puzzel"]):
		q.update(keywords=words[n * 4:n * 4 + 4], answer=f"Oplossing {chr(65 + n)}")
	for n, q in enumerate(rounds["Open deur"]):
		q.update(question=f"Wat weet je over {['pinguins', 'vulkanen', 'de Eiffeltoren'][n]}?", answers=[f"feit {n}{i}" for i in "abcd"],
				 video=f"https://youtu.be/video{n}xxxx")
	for n, q in enumerate(rounds["Collectief geheugen"]):
		q.update(answers=[f"woord {n}{i}" for i in "abcde"], video=f"https://www.youtube.com/watch?v=coll{n}xxxxx")
	for n, q in enumerate(rounds["Galerij"]):
		q.update(images=[f"https://upload.wikimedia.org/g{n}/{i}.jpg" for i in range(10)],
				 answers=[f"beeld {n}{i}" for i in range(10)])
	for n, (q, question) in enumerate(zip(rounds["Finale"], FINALE)):
		q.update(question=question, answers=[f"{question.split()[-1]} {i}" for i in range(5)])
	for questions in rounds.values():
		for q in questions:
			q.update(_difficulty="gemiddeld", _sources=["https://nl.wikipedia.org/wiki/Quiz"])
	for r in qc.MEDIA_ROUNDS:
		for q in rounds[r]:
			q["_media"] = "YouTube, insluiten toegestaan"
	return {"format": qc.BACKUP_FORMAT, "name": "test-set", "rounds": rounds}


def run(draft, **kwargs):
	report, backup = qc.check(draft, **kwargs)
	return report, backup


def test_good_draft_passes_and_strips_notes():
	report, backup = run(good_draft())
	assert report.errors == []
	for questions in backup["rounds"].values():
		for q in questions:
			assert not any(k.startswith("_") for k in q)
	assert list(backup["rounds"]) == qc.ROUNDS


def test_too_few_questions_for_players():
	report, _ = run(good_draft(), players=4)
	assert any("te weinig vragen voor 4 spelers" in e for e in report.errors)


def test_schema_errors_come_from_the_game():
	draft = good_draft()
	draft["rounds"]["Puzzel"][0]["keywords"].pop()
	report, _ = run(draft)
	assert any("precies 4 trefwoorden" in e for e in report.errors)


@pytest.mark.parametrize("text", ["Question 11?", "Answer 1", "Anwser 3", "TODO", "???", "Vraag 3"])
def test_placeholders_are_errors(text):
	draft = good_draft()
	draft["rounds"]["3-6-9"][4]["question"] = text
	report, _ = run(draft)
	assert any("placeholder" in e for e in report.errors)


def test_answer_counts_per_round():
	draft = good_draft()
	draft["rounds"]["Finale"][0]["answers"].pop()
	draft["rounds"]["Open deur"][0]["answers"].append("extra")
	report, _ = run(draft)
	assert any("Finale #1" in e and "heeft er 5" in e for e in report.errors)
	assert any("Open deur #1" in e and "heeft er 4" in e for e in report.errors)


def test_puzzle_board_rules():
	draft = good_draft()
	puzzles = draft["rounds"]["Puzzel"]
	puzzles[1]["keywords"][0] = puzzles[0]["keywords"][0]
	puzzles[2]["keywords"][0] = "Oplossing C helpt"
	report, _ = run(draft)
	assert any("twee keer op hetzelfde bord" in e for e in report.errors)
	assert any("verraadt het antwoord" in e for e in report.errors)


def test_media_rules():
	draft = good_draft()
	draft["rounds"]["Collectief geheugen"][0]["video"] = "https://vimeo.com/123"
	draft["rounds"]["Collectief geheugen"][1]["video"] = "https://youtu.be/abcdefghijk?t=48"
	draft["rounds"]["Galerij"][0]["images"][3] = "https://encrypted-tbn0.gstatic.com/images?q=tbn:x"
	report, _ = run(draft)
	assert any("geen YouTube-link" in e for e in report.errors)
	assert any("startmoment" in w for w in report.warnings)
	assert any("encrypted-tbn0" in w for w in report.warnings)


def test_missing_thumbnail_is_filled_from_youtube():
	draft = good_draft()
	draft["rounds"]["Open deur"][0]["image"] = ""
	report, backup = run(draft)
	assert report.errors == []
	assert backup["rounds"]["Open deur"][0]["image"] == "https://img.youtube.com/vi/video0xxxx/hqdefault.jpg"


def test_notes_are_required_once_a_draft_has_them():
	draft = good_draft()
	del draft["rounds"]["3-6-9"][0]["_sources"]
	draft["rounds"]["3-6-9"][1]["_difficulty"] = "heel moeilijk"
	del draft["rounds"]["Galerij"][0]["_media"]
	report, _ = run(draft)
	assert any("3-6-9 #1: geen _sources" in e for e in report.errors)
	assert any("heel moeilijk" in e for e in report.errors)
	assert any("Galerij #1: geen _media" in e for e in report.errors)


def test_unequal_difficulty_for_per_player_rounds():
	draft = good_draft()
	draft["rounds"]["Open deur"][0]["_difficulty"] = "moeilijk"
	report, _ = run(draft)
	assert any(w.startswith("Open deur") and "moeilijkheid verschilt" in w for w in report.warnings)
	draft["rounds"]["Open deur"][0]["_for"] = "Opa"
	draft["rounds"]["Open deur"][1]["_for"] = "Yelle"
	draft["rounds"]["Open deur"][2]["_for"] = "Tom"
	report, _ = run(draft)
	assert not any("moeilijkheid verschilt" in w for w in report.warnings)
	assert any("Moeilijkheid Open deur" in i for i in report.info)


def test_duplicates_inside_the_set_and_against_other_sets():
	draft = good_draft()
	draft["rounds"]["3-6-9"][5]["question"] = draft["rounds"]["3-6-9"][4]["question"] + " "
	other = [("vorig-jaar", {"Finale": [{"question": "Wat zijn de 5 Vlaamse provincies?",
										 "answers": ["provincies 0", "provincies 1", "provincies 2", "x", "y"]}]})]
	report, _ = run(draft, others=other)
	assert any("3-6-9 #5" in e and "lijkt op 3-6-9 #6" in e for e in report.errors)
	assert any("Finale #1" in w and "vorig-jaar" in w for w in report.warnings)


def test_cli_writes_import_file_only_without_errors(tmp_path, capsys):
	draft_path, out = tmp_path / "draft.json", tmp_path / "import.json"
	draft_path.write_text(json.dumps(good_draft()), encoding="utf-8")
	assert qc.main([str(draft_path), "--out", str(out)]) == 0
	imported = json.loads(out.read_text(encoding="utf-8"))
	assert imported["format"] == "dsmtw-question-set/1"

	bad = good_draft()
	bad["rounds"]["Finale"][0]["question"] = "Question 1?"
	draft_path.write_text(json.dumps(bad), encoding="utf-8")
	out.unlink()
	assert qc.main([str(draft_path), "--out", str(out)]) == 1
	assert not out.exists()


def test_cli_compares_against_backup_files(tmp_path, capsys):
	draft = good_draft()
	backup = {"format": "dsmtw-backup/1", "sets": [{"name": "oud", "rounds": copy.deepcopy(draft["rounds"])}]}
	(tmp_path / "d.json").write_text(json.dumps(draft), encoding="utf-8")
	(tmp_path / "b.json").write_text(json.dumps(backup), encoding="utf-8")
	assert qc.main([str(tmp_path / "d.json"), "--against", str(tmp_path / "b.json")]) == 0
	assert "lijkt op een vraag in set 'oud'" in capsys.readouterr().out


class FakeResponse:
	def __init__(self, status, body=b"", content_type="text/html"):
		self.status, self.code, self._body = status, status, body
		self.headers = {"Content-Type": content_type}

	def read(self):
		return self._body


def test_link_check(monkeypatch):
	def fake_open(url, method="GET", timeout=15):
		if "oembed" in url:
			if "video0" in url:
				return FakeResponse(401)
			return FakeResponse(200, json.dumps({"title": "Clip", "author_name": "Kanaal"}).encode())
		if "/g0/3.jpg" in url:
			return FakeResponse(200, content_type="text/html")
		if "/g1/" in url:
			raise qc.Unreachable("no network")
		return FakeResponse(200, content_type="image/jpeg")

	monkeypatch.setattr(qc, "_open", fake_open)
	draft = good_draft()
	report = qc.Report()
	unreachable = qc.check_links(draft["rounds"], report)
	assert any("Open deur #1" in e and "insluiten niet toe" in e for e in report.errors)
	assert any("afbeelding 4" in e and "geen afbeelding" in e for e in report.errors)
	assert len(unreachable) == 10
	assert any("niet gecontroleerd" in w for w in report.warnings)


@pytest.mark.parametrize("question,warned", [
	("Noem 5 paardenrassen.", True), ("noem vijf Pixar-films", True), ("Geef 5 landen in Europa", True),
	("Noem de 5 Vlaamse provincies.", False), ("Welke 5 oceanen zijn er?", False),
	("Buiten de rekstok: welke 5 toestellen zijn er nog bij het turnen voor mannen?", False),
])
def test_open_finale_questions_are_flagged(question, warned):
	draft = good_draft()
	draft["rounds"]["Finale"][0]["question"] = question
	report, _ = run(draft)
	assert any("open lijst" in w for w in map(str, report.warnings)) == warned
