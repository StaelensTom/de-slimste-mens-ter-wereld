from erik.dsmtw import DeSlimsteMens, question_set_problems
from tests.conftest import full_set


def test_complete_set_has_no_problems():
	assert question_set_problems(full_set(3), 3) == []


def test_problems_name_the_short_rounds():
	questions = full_set(2)
	questions["Puzzel"] = questions["Puzzel"][:5]
	questions["3-6-9"] = []
	problems = question_set_problems(questions, 2)
	assert any(p.startswith("Puzzel: 5 vragen, minstens 6") for p in problems)
	assert any(p.startswith("3-6-9: 0 vragen") for p in problems)


def test_game_starts_with_players_and_first_question():
	game = DeSlimsteMens(["Ann", "Bob"], full_set(2))
	assert [p.name for p in game.players] == ["Ann", "Bob"]
	assert all(p.points == 60 for p in game.players)
	assert game.current_round_text == "3-6-9"
	assert game.current_question == {"question": "Vraag?", "answer": "Antwoord"}
	game.start_game()
	assert game.as_dict()["running"] is True


def test_369_correct_answer_every_third_question_awards_ten_seconds():
	game = DeSlimsteMens(["Ann", "Bob"], full_set(2))
	game.start_game()
	assert game.answer_correct(None) is None
	game.release_advance()
	game.answer_correct(None)
	game.release_advance()
	assert game.answer_correct(None) == 10
	assert game.players[0].points == 70
