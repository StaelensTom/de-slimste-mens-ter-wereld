"""Socket.IO events: the host and player screens talk to the game here.

Every event changes the one game in app.config["game"] and then sends the new
state to all screens. Events can arrive at the same time (two screens, a double
click), so every change happens while holding game_lock.
"""
import functools
import logging
import threading

from flask import current_app
from flask_socketio import emit

from .. import socketio

log = logging.getLogger(__name__)

game_lock = threading.RLock()


def current_game():
	return current_app.config.get("game")


def broadcast_state(game):
	socketio.emit("state", game.as_dict())


def game_event(name):
	"""Handle a host event: run it on the current game under the lock, then broadcast the state.

	The handler gets the game as its first argument and is skipped when no game is set up.
	"""
	def decorator(handler):
		@socketio.on(name)
		@functools.wraps(handler)
		def wrapper(*args):
			with game_lock:
				game = current_game()
				if game is None:
					return
				handler(game, *args)
				broadcast_state(current_game())
		return wrapper
	return decorator


@socketio.on("connect")
def io_connect():
	# Only the screen that (re)connected needs the state
	with game_lock:
		game = current_game()
		if game is not None:
			emit("state", game.as_dict())


#
# Intros and video
#

@socketio.on("play_main_intro")
def io_play_main_intro():
	"""Play the main 'De Slimste Mens Ter Wereld' intro without starting the game"""
	socketio.emit("play_main_intro_client")


@socketio.on("play_round_intro")
def io_play_round_intro():
	"""Play the current round's intro without advancing"""
	game = current_game()
	if game is not None:
		socketio.emit("play_round_intro_client", game.current_round_text)


@socketio.on("host_skip_video")
def io_host_skip_video():
	"""Host closes the video on every screen"""
	socketio.emit("close_video_all")


#
# Game flow
#

@game_event("start_game")
def io_start_game(game):
	game.start_game()


@game_event("advance_round")
def io_advance_round(game):
	game.advance_round()


@game_event("advance_subround")
def io_advance_subround(game):
	game.advance_subround()


@game_event("release_advance")
def io_release_advance(game):
	if game.release_advance() == "video" and game.current_question:
		video = game.current_question.get("video")
		if video:
			socketio.emit("video", video)


@game_event("answer_correct")
def io_answer_correct(game, answer_index=None):
	points_awarded = game.answer_correct(answer_index)
	socketio.emit("points_awarded", points_awarded)


@game_event("answer_pass")
def io_answer_pass(game):
	game.answer_pass()


@game_event("open_deur_choose")
def io_open_deur_choose(game, questioneer_index):
	video = game.open_deur_choose(questioneer_index)
	if video:
		socketio.emit("video", video)


@game_event("restart_game")
def io_restart_game(game):
	"""Restart with the same players and question set (reloaded, so edits count).

	Scores, clock and rounds start over. If the set can't be loaded, the current
	game goes on and only the presenter who pressed the button hears why.
	"""
	from app.question_store import StoreError
	from app.main import routes

	player_names = [player.name for player in game.players]
	question_set = current_app.config.get("question_set")
	try:
		routes.start_game(question_set, player_names)
	except StoreError as e:
		log.error("Restart failed, keeping the current game: %s", e)
		emit("restart_failed", str(e) or "De vragenset kon niet geladen worden")
		return

	# Stop the old clock (and with it a Finale clock watcher) and any video on the screens
	if game.clock_stop(pass_turn=False):
		socketio.emit("clock_stop")
	socketio.emit("close_video_all")
	log.info("Game restarted with players %s", player_names)


#
# Clock
#

def start_clock(game):
	if not game.clock_start():
		return
	socketio.emit("clock_start")
	# In the Finale, running out of seconds ends the game, even if nobody presses anything
	if game.current_round_text == "Finale":
		socketio.start_background_task(watch_finale_clock, current_app._get_current_object(),
									   game, game.timer_start)


def stop_clock(game):
	if game.clock_stop():
		socketio.emit("clock_stop")


@game_event("clock_start")
def io_clock_start(game):
	start_clock(game)


@game_event("clock_stop")
def io_clock_stop(game):
	stop_clock(game)


@game_event("clock_toggle")
def io_clock_toggle(game):
	if game.timer_running:
		stop_clock(game)
	else:
		start_clock(game)


def watch_finale_clock(app, game, timer_start):
	"""Runs while one Finale clock runs; ends the game when the active finalist hits zero.

	Stops as soon as that clock is stopped or restarted, or another game began.
	"""
	while True:
		with game_lock:
			if app.config.get("game") is not game or not game.timer_running \
				or game.timer_start != timer_start:
				return
			seconds_left = game.clock_seconds_left()
			if seconds_left <= 0:
				game.timeout()
				socketio.emit("clock_stop")
				broadcast_state(game)
				return
		socketio.sleep(min(1.0, seconds_left))
