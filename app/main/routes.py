from flask import current_app, jsonify, render_template, request

from erik.dsmtw import DeSlimsteMens
from app.question_store import ROUNDS, StoreError, InvalidInput, store

from . import main


def _no_cache(response):
	response.headers["Cache-Control"] = "no-store"
	return response


@main.app_errorhandler(StoreError)
def handle_store_error(error):
	"""Answer every storage problem with a clear message instead of a crash or stale data."""
	print(f"Store error ({error.status}): {error}")
	if request.path.startswith("/api/") or request.is_json:
		return jsonify({"success": False, "error": str(error)}), error.status
	return render_template("error.html", message=str(error)), error.status


#
# Pages
#

@main.route("/")
def landing():
	game = current_app.config.get("game")
	question_sets, store_error = [], None
	if game is None:
		try:
			question_sets = store.list_sets()
		except StoreError as e:
			store_error = str(e)

	return render_template("landing.html",
						   question_set=current_app.config.get("question_set"),
						   question_sets=question_sets,
						   store_error=store_error,
						   warnings=game.warnings if game else [],
						   game_initialized=game is not None)


@main.route("/host")
def host():
	return render_template("game.html", host=True)


@main.route("/player")
def player():
	return render_template("game.html", host=False)


@main.route("/manage_questions")
def manage_questions():
	return render_template("manage_questions.html", rounds=ROUNDS)


#
# Game setup
#

def start_game(question_set, player_names):
	"""Load the set from the store and make it the current game."""
	questions = store.get_set(question_set)
	game = DeSlimsteMens(player_names, questions)
	current_app.config["question_set"] = question_set
	current_app.config["game"] = game
	return game


@main.route("/initialize_game", methods=["POST"])
def initialize_game():
	data = request.get_json(silent=True) or {}
	question_set = data.get("question_set")
	player_names = [n.strip() for n in data.get("player_names", []) if isinstance(n, str) and n.strip()]

	if not question_set or len(player_names) < 2:
		raise InvalidInput("Kies een vragenset en minstens 2 spelers")

	game = start_game(question_set, player_names)
	return jsonify({"success": True, "warnings": game.warnings})


@main.route("/reset_configuration", methods=["POST"])
def reset_configuration():
	current_app.config["game"] = None
	current_app.config["question_set"] = None
	return jsonify({"success": True})


#
# Question editor API
#

@main.route("/api/sets")
def api_list_sets():
	return _no_cache(jsonify({"success": True, "sets": store.list_sets()}))


@main.route("/api/sets", methods=["POST"])
def api_create_set():
	data = request.get_json(silent=True) or {}
	name = store.create_set(data.get("name"))
	return jsonify({"success": True, "name": name}), 201


@main.route("/api/sets/<string:name>", methods=["DELETE"])
def api_delete_set(name):
	store.delete_set(name)
	return jsonify({"success": True})


@main.route("/api/sets/<string:name>/rounds/<string:round_type>")
def api_get_round(name, round_type):
	questions, version = store.get_round(name, round_type)
	return _no_cache(jsonify({"success": True, "questions": questions, "version": version}))


@main.route("/api/sets/<string:name>/rounds/<string:round_type>", methods=["PUT"])
def api_save_round(name, round_type):
	data = request.get_json(silent=True) or {}
	if "questions" not in data:
		raise InvalidInput("Geen vragen meegestuurd")
	version = store.save_round(
		name, round_type, data["questions"],
		expected_version=data.get("version"),
		# Saving with force=true overwrites someone else's changes on purpose
		check_version=not data.get("force", False))
	return jsonify({"success": True, "version": version})


@main.route("/api/sets/<string:name>/media", methods=["POST"])
def api_upload_media(name):
	file = request.files.get("image")
	if file is None or not file.filename:
		raise InvalidInput("Geen bestand gekozen")
	url = store.upload_image(name, file.filename, file.read(), file.mimetype)
	return jsonify({"success": True, "url": url}), 201
