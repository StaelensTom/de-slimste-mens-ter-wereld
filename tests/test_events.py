"""The live connection: Socket.IO events from the host and player screens."""
import pytest

from app import socketio
from app.main import events, routes
from erik import dsmtw
from tests.test_game import FakeClock


@pytest.fixture
def game(app):
	with app.app_context():
		return routes.start_game("default", ["Ann", "Bob", "Cas"])


@pytest.fixture
def host(app, game):
	return socketio.test_client(app)


def states(client):
	return [message["args"][0] for message in client.get_received() if message["name"] == "state"]


def names(client):
	return [message["name"] for message in client.get_received()]


def test_connecting_screen_gets_state_but_others_are_not_disturbed(app, host):
	assert len(states(host)) == 1
	player = socketio.test_client(app)
	assert len(states(player)) == 1
	assert states(host) == []


def test_no_game_means_no_state(app):
	client = socketio.test_client(app)
	assert client.get_received() == []
	client.emit("start_game")
	assert client.get_received() == []


def test_events_change_the_game_and_reach_every_screen(app, host, game):
	player = socketio.test_client(app)
	host.get_received(), player.get_received()
	host.emit("start_game")
	assert game.running
	assert states(player)[-1]["running"] is True
	host.emit("answer_pass")
	assert states(player)[-1]["active_player_index"] == 1


def test_answer_correct_reports_points(host, game):
	game.start_game()
	game.current_subround = 2
	host.get_received()
	host.emit("answer_correct", None)
	received = host.get_received()
	points = [m["args"][0] for m in received if m["name"] == "points_awarded"]
	assert points == [10]


def test_clock_events_are_only_sent_when_the_clock_changes(host, game):
	game.start_game()
	game.advance_round()
	host.get_received()
	host.emit("clock_start")
	host.emit("clock_start")
	assert names(host).count("clock_start") == 1
	host.emit("clock_stop")
	host.emit("clock_stop")
	assert names(host).count("clock_stop") == 1
	host.emit("clock_toggle")
	assert game.timer_running


def test_release_advance_plays_collectief_geheugen_video(host, game):
	game.start_game()
	while game.current_round_text != "Collectief geheugen":
		game.advance_round()
	host.get_received()
	host.emit("release_advance")
	videos = [m["args"][0] for m in host.get_received() if m["name"] == "video"]
	assert videos == ["https://youtu.be/abcdefghijk"]


def test_open_deur_choice_plays_video_once(host, game):
	game.start_game()
	game.advance_round()
	host.get_received()
	host.emit("open_deur_choose", 0)
	host.emit("open_deur_choose", 0)
	assert names(host).count("video") == 1


def test_bad_input_does_not_break_the_game(host, game):
	game.start_game()
	game.advance_round()
	host.emit("open_deur_choose", "x")
	host.emit("answer_correct", {"evil": True})
	host.emit("advance_round")
	assert game.current_round_text == "Puzzel"


def test_restart_keeps_players_and_starts_over(app, host, game):
	game.start_game()
	game.advance_round()
	host.emit("restart_game")
	new_game = app.config["game"]
	assert new_game is not game
	assert [p.name for p in new_game.players] == ["Ann", "Bob", "Cas"]
	assert new_game.current_round_text == "3-6-9" and not new_game.running


def finale(game):
	game.start_game()
	while game.current_round_text != "Finale":
		game.advance_round()
	return game


def test_finale_clock_running_out_ends_the_game(app, host, game, monkeypatch):
	clock = FakeClock()
	monkeypatch.setattr(dsmtw.time, "monotonic", clock)
	monkeypatch.setattr(events.socketio, "start_background_task", lambda *args: None)
	finale(game)
	game.active_player.points = 3
	host.emit("clock_start")
	assert game.timer_running

	def sleep(seconds):
		clock.now += seconds
	monkeypatch.setattr(events.socketio, "sleep", sleep)
	events.watch_finale_clock(app, game, game.timer_start)
	assert not game.running
	assert game.active_player.points == 0
	assert "clock_stop" in names(host)


def test_finale_watcher_stops_when_clock_is_stopped(app, host, game, monkeypatch):
	monkeypatch.setattr(events.socketio, "start_background_task", lambda *args: None)
	finale(game)
	host.emit("clock_start")
	started = game.timer_start
	host.emit("clock_stop")
	events.watch_finale_clock(app, game, started)  # returns at once
	assert game.running


def test_finale_watcher_ignores_a_restarted_clock(app, host, game, monkeypatch):
	monkeypatch.setattr(events.socketio, "start_background_task", lambda *args: None)
	finale(game)
	host.emit("clock_start")
	old_start = game.timer_start
	host.emit("clock_stop")
	host.emit("clock_start")
	events.watch_finale_clock(app, game, old_start)
	assert game.running and game.timer_running


def test_finale_clock_starts_a_watcher(host, game, monkeypatch):
	started = []
	monkeypatch.setattr(events.socketio, "start_background_task", lambda *args: started.append(args))
	finale(game)
	host.emit("clock_start")
	assert len(started) == 1 and started[0][0] is events.watch_finale_clock
