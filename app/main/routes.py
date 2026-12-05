import hmac
import json
import os
from datetime import datetime, timezone

from flask import current_app, jsonify, redirect, render_template, request, session, url_for

from erik.dsmtw import DeSlimsteMens, question_set_problems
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
# Editor password
#

EDITOR_SESSION_KEY = "editor"


def editor_password():
	return os.environ.get("EDITOR_PASSWORD", "")


def _is_safe_next(target):
	return bool(target) and target.startswith("/") and not target.startswith("//")


@main.before_app_request
def require_editor_login():
	"""The question editor and its API need the editor password (when one is set)."""
	path = request.path
	if not (path.startswith("/manage_questions") or path.startswith("/api/")):
		return None
	if not editor_password() or session.get(EDITOR_SESSION_KEY):
		return None
	if path.startswith("/api/"):
		return jsonify({"success": False, "error": "Log opnieuw in om vragen te bewerken"}), 401
	return redirect(url_for("main.login", next=request.full_path.rstrip("?")))


@main.route("/login", methods=["GET", "POST"])
def login():
	next_url = request.values.get("next")
	if not _is_safe_next(next_url):
		next_url = url_for("main.manage_questions")
	error = None
	if request.method == "POST":
		given = request.form.get("password", "")
		if editor_password() and hmac.compare_digest(given.encode(), editor_password().encode()):
			session.permanent = True
			session[EDITOR_SESSION_KEY] = True
			return redirect(next_url)
		error = "Fout wachtwoord"
	return render_template("login.html", error=error, next_url=next_url), 401 if error else 200


@main.route("/logout", methods=["POST"])
def logout():
	session.pop(EDITOR_SESSION_KEY, None)
	return redirect(url_for("main.landing"))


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
	problems = question_set_problems(questions, len(player_names))
	if problems:
		raise InvalidInput("Deze vragenset is niet volledig: " + "; ".join(problems), status=422)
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


#
# Backups
#

def _download(data, filename):
	response = current_app.response_class(
		json.dumps(data, ensure_ascii=False, indent=2), mimetype="application/json")
	response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
	return _no_cache(response)


def _today():
	return datetime.now(timezone.utc).strftime("%Y-%m-%d")


@main.route("/api/sets/<string:name>/export")
def api_export_set(name):
	return _download(store.export_set(name), f"{name}-{_today()}.json")


@main.route("/api/export")
def api_export_all():
	sets = [store.export_set(s["name"]) for s in store.list_sets()]
	return _download({"format": "dsmtw-backup/1", "sets": sets}, f"dsmtw-backup-{_today()}.json")


@main.route("/api/sets/import", methods=["POST"])
def api_import_set():
	file = request.files.get("file")
	if file is None:
		raise InvalidInput("Geen bestand gekozen")
	try:
		backup = json.load(file.stream)
	except (ValueError, UnicodeDecodeError):
		raise InvalidInput("Dit is geen geldig backupbestand")
	if not isinstance(backup, dict) or "rounds" not in backup:
		raise InvalidInput("Dit is geen backup van één vragenset")
	name = request.form.get("name") or backup.get("name")
	name = store.import_set(name, backup["rounds"])
	return jsonify({"success": True, "name": name}), 201


@main.route("/healthz")
def healthz():
	"""For uptime checks; also keeps the free Supabase project from pausing."""
	ok = store.health_check()
	return jsonify({"ok": ok, "database": "ok" if ok else "unreachable"}), 200 if ok else 503
