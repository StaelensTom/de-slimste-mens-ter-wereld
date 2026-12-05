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


#
# Helpers
#

import pytest

from erik import dsmtw


class FakeClock:
	def __init__(self):
		self.now = 1000.0

	def __call__(self):
		return self.now


@pytest.fixture
def clock(monkeypatch):
	fake = FakeClock()
	monkeypatch.setattr(dsmtw.time, "monotonic", fake)
	return fake


def new_game(players=("Ann", "Bob", "Cas")):
	game = DeSlimsteMens(list(players), full_set(len(players)))
	game.start_game()
	return game


def go_to_round(game, round_text):
	while game.current_round_text != round_text:
		assert game.advance_round()
	return game


def points(game):
	return [p.points for p in game.players]


#
# Clock
#

def test_clock_takes_used_seconds_from_active_player(clock):
	game = go_to_round(new_game(), "Open deur")
	player = game.active_player
	assert game.clock_start()
	clock.now += 7
	assert game.clock_seconds_left() == player.points - 7
	game.clock_stop(pass_turn=False)
	assert player.points == 53


def test_stopping_a_clock_that_is_not_running_changes_nothing(clock):
	game = go_to_round(new_game(), "Open deur")
	game.clock_start()
	clock.now += 5
	game.clock_stop(pass_turn=False)
	before = points(game)
	clock.now += 30
	assert game.clock_stop() is False
	assert points(game) == before


def test_starting_a_running_clock_keeps_the_first_start(clock):
	game = go_to_round(new_game(), "Open deur")
	game.clock_start()
	clock.now += 5
	assert game.clock_start() is False
	clock.now += 5
	game.clock_stop(pass_turn=False)
	assert game.active_player.points == 50


def test_pass_with_running_clock_charges_only_the_player_who_passed(clock):
	game = go_to_round(new_game(), "Open deur")
	game.open_deur_choose(0)
	first = game.active_player
	game.clock_start()
	clock.now += 10
	game.answer_pass()
	assert first.points == 50
	assert game.active_player is not first
	assert game.timer_running is False
	assert game.active_player.points == 60


def test_state_has_no_full_question_list_and_is_json(clock):
	import json
	state = new_game().as_dict()
	assert "questions" not in state and "timer_start" not in state
	assert state["clock_seconds_left"] == 60
	json.dumps(state)


#
# 3-6-9
#

def test_369_double_correct_awards_seconds_once():
	game = new_game()
	for _ in range(2):
		game.answer_correct(None)
		game.release_advance()
	assert game.answer_correct(None) == 10
	assert game.answer_correct(None) is None
	assert game.players[0].points == 70


def test_369_turn_goes_round_and_back_to_first_player():
	game = new_game()
	game.answer_pass()
	assert game.active_player_index == 1
	game.answer_pass()
	game.answer_pass()
	assert game.to_advance == "subround"
	assert game.active_player_index == 0
	game.answer_pass()  # extra click while waiting is ignored
	assert game.turn_history == [0, 1, 2]
	game.release_advance()
	assert game.current_subround == 1 and game.turn_history == []


def test_369_ends_after_fifteen_questions():
	game = new_game()
	for _ in range(15):
		game.answer_correct(None)
		game.release_advance()
	assert game.current_round_text == "Open deur"


#
# Round flow
#

def test_advance_round_stops_at_finale():
	game = go_to_round(new_game(), "Finale")
	assert game.advance_round() is False
	assert game.current_round_text == "Finale"


def test_manual_round_advance_clears_pending_advance(clock):
	game = new_game()
	game.answer_correct(None)
	assert game.to_advance == "subround"
	game.advance_round()
	assert game.to_advance is None
	assert game.release_advance() is False
	assert game.current_subround == 0


def test_manual_round_advance_stops_the_clock(clock):
	game = go_to_round(new_game(), "Open deur")
	game.clock_start()
	clock.now += 4
	player = game.active_player
	game.advance_round()
	assert game.timer_running is False
	assert player.points == 56


def test_list_rounds_start_with_fewest_seconds():
	game = go_to_round(new_game(), "Open deur")
	game.players[2].points = 30
	game.advance_round()  # Puzzel
	assert game.active_player_index == 2


#
# Open deur
#

def test_open_deur_choice_is_validated():
	game = go_to_round(new_game(), "Open deur")
	assert game.current_question is None
	assert game.answer_correct(0) is None  # nothing asked yet
	assert game.open_deur_choose(99) is None
	assert game.open_deur_choose("0") is None
	assert game.open_deur_choose(1) == "https://youtu.be/abcdefghijk"
	assert game.answer_time
	assert game.open_deur_choose(2) is None  # still answering question 1
	assert game.question_history == [1]


def test_open_deur_all_answers_found_waits_for_host():
	game = go_to_round(new_game(), "Open deur")
	game.open_deur_choose(0)
	player = game.active_player
	assert [game.answer_correct(i) for i in range(4)] == [20, 20, 20, 20]
	assert player.points == 140
	assert game.to_advance == "subround"
	assert game.answer_correct(0) is None
	game.release_advance()
	assert game.current_subround == 1
	assert game.answer_time is False and game.current_question is None


def test_open_deur_bad_or_duplicate_answers_are_ignored():
	game = go_to_round(new_game(), "Open deur")
	game.open_deur_choose(0)
	assert game.answer_correct(None) is None
	assert game.answer_correct(17) is None
	assert game.answer_correct(True) is None
	assert game.answer_correct(2) == 20
	assert game.answer_correct(2) is None
	assert game.answers_found == [2]


def test_open_deur_everyone_passes_then_next_subround():
	game = go_to_round(new_game(), "Open deur")
	game.open_deur_choose(0)
	for _ in range(3):
		game.answer_pass()
	assert game.to_advance == "subround"


def test_player_rounds_have_one_subround_per_player():
	game = go_to_round(new_game(), "Open deur")
	starters = []
	for _ in range(3):
		starters.append(game.active_player_index)
		game.to_advance = "subround"
		game.release_advance()
	assert sorted(starters) == [0, 1, 2]
	assert game.current_round_text == "Puzzel"


#
# Puzzel
#

def test_puzzle_combines_three_questions():
	game = go_to_round(new_game(), "Puzzel")
	q = game.current_question
	assert len(q["keywords"]) == 12 and len(q["answers"]) == 3
	assert sorted(q["answer_indices"]) == [0] * 4 + [1] * 4 + [2] * 4
	assert game.answer_correct(1) == 30


#
# Galerij
#

def test_galerij_primary_player_goes_through_images(clock):
	game = go_to_round(new_game(), "Galerij")
	primary = game.active_player
	game.clock_start()
	assert game.current_question["image"].endswith("/0.png")
	assert game.answer_correct() == 10  # host's general "Correct" counts for the shown image
	assert game.answers_found == [0]
	game.answer_pass()
	assert game.galerij_index == 2
	for _ in range(7):
		game.answer_pass()
	clock.now += 20
	game.answer_pass()  # last image: primary is done, complementing starts
	assert primary.points == 70 - 20
	assert game.timer_running is False
	assert game.current_question["image"] is None
	assert len(game.turn_history) == 2
	assert game.answer_correct() is None  # complementing needs a specific answer
	assert game.answer_correct(5) == 10


def test_galerij_overview_then_next_subround():
	game = go_to_round(new_game(), "Galerij")
	for _ in range(10):
		game.answer_pass()
	game.answer_pass()
	game.answer_pass()
	assert game.to_advance == "subround"
	game.release_advance()
	assert game.overview is True and game.galerij_index == 0
	assert game.answer_correct(3) is None  # nothing to score in the overview
	for _ in range(10):
		game.answer_pass()
	assert game.overview is False and game.current_subround == 1


def test_galerij_everything_found_skips_complementing():
	game = go_to_round(new_game(), "Galerij")
	for _ in range(10):
		game.answer_correct()
	assert game.to_advance == "subround"
	assert game.turn_history == [game.active_player_index]


#
# Collectief geheugen
#

def test_collectief_geheugen_scores_go_up_and_duplicates_do_not_count():
	game = go_to_round(new_game(), "Collectief geheugen")
	assert game.to_advance == "video"
	assert game.release_advance() == "video"
	assert game.answer_correct(3) == 10
	assert game.answer_correct(3) is None
	assert game.answer_correct(0) == 20
	assert game.awarded_seconds == [10, 20]
	assert game.answers_found == [3, 0]


#
# Finale
#

def finale_game(scores=(100, 80, 120)):
	game = new_game()
	for player, score in zip(game.players, scores):
		player.points = score
	return go_to_round(game, "Finale")


def test_finalists_are_the_best_two_and_lowest_starts():
	game = finale_game()
	assert sorted(game.finalist_player_indices) == [0, 2]
	assert game.active_player_index == 0


def test_finale_correct_answer_takes_seconds_from_other_finalist():
	game = finale_game()
	assert game.answer_correct(0) == 20
	assert game.players[2].points == 100
	assert game.players[0].points == 100


def test_finale_pass_goes_to_other_finalist_then_next_question():
	game = finale_game()
	game.answer_pass()
	assert game.active_player_index == 2
	game.answer_pass()
	assert game.to_advance == "subround"
	game.release_advance()
	assert game.current_subround == 1


def test_finale_tie_never_gives_the_same_player_two_turns():
	game = finale_game()
	game.answer_pass()
	game.answer_pass()
	game.players[0].points = game.players[2].points = 50
	game.release_advance()
	first = game.active_player_index
	assert first == game.last_player_index
	game.answer_pass()
	assert game.active_player_index != first
	assert sorted(game.turn_history) == [0, 2]


def test_finale_other_finalist_reaching_zero_ends_game(clock):
	game = finale_game()
	game.players[2].points = 30
	game.clock_start()
	game.answer_correct(0)
	game.answer_correct(1)
	assert game.players[2].points == 0
	assert game.running is False and game.timer_running is False
	assert game.answer_correct(2) is None


def test_finale_timeout_ends_game(clock):
	game = finale_game()
	game.clock_start()
	clock.now += 100
	assert game.timeout()
	assert game.active_player.points == 0
	assert game.running is False
	assert game.timeout() is False


def test_finale_reuses_questions_instead_of_crashing():
	game = finale_game()
	for _ in range(12):
		game.to_advance = "subround"
		game.release_advance()
	assert game.current_question is not None
	assert game.running


@pytest.mark.parametrize("players", [("Ann", "Bob"), ("Ann", "Bob", "Cas", "Dirk")])
def test_whole_game_can_be_played_with_correct_answers(players, clock):
	import json
	game = new_game(players)
	for _ in range(500):
		if not game.running:
			break
		json.dumps(game.as_dict())
		if game.to_advance:
			game.release_advance()
			continue
		if game.current_round_text == "Open deur" and not game.answer_time:
			game.open_deur_choose(next(i for i in range(len(players)) if i not in game.question_history))
			continue
		if game.current_round_text == "Galerij" and game.overview:
			game.answer_pass()
			continue
		game.clock_start()
		clock.now += 3
		answers = (game.current_question or {}).get("answers") or [None]
		game.answer_correct(next((i for i in range(len(answers)) if i not in game.answers_found), None))
	assert game.current_round_text == "Finale"
	assert game.running is False
	assert sorted(p.points for p in game.players if p.finalist)[0] == 0
