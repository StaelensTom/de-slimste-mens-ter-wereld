import io
import json


def test_landing_lists_playable_sets(client, store):
	store.sets["leeg"] = {}
	page = client.get("/").get_data(as_text=True)
	assert "default (max 3 spelers)" in page
	assert "leeg (nog niet volledig)" in page


def test_start_game_and_reject_incomplete_set(client, store):
	ok = client.post("/initialize_game", json={"question_set": "default", "player_names": ["A", "B"]})
	assert ok.status_code == 200 and ok.get_json()["success"]
	client.post("/reset_configuration")

	store.sets["leeg"] = {}
	bad = client.post("/initialize_game", json={"question_set": "leeg", "player_names": ["A", "B"]})
	assert bad.status_code == 422
	assert "niet volledig" in bad.get_json()["error"]

	missing = client.post("/initialize_game", json={"question_set": "nope", "player_names": ["A", "B"]})
	assert missing.status_code == 404


def test_editor_requires_password(client):
	assert client.get("/manage_questions").status_code == 302
	assert client.get("/api/sets").status_code == 401
	assert client.post("/login", data={"password": "fout"}).status_code == 401
	response = client.post("/login", data={"password": "geheim", "next": "//evil.example"})
	assert response.headers["Location"] == "/manage_questions"
	assert client.get("/api/sets").status_code == 200
	client.post("/logout")
	assert client.get("/api/sets").status_code == 401


def test_create_edit_and_delete_set(editor, store):
	assert editor.post("/api/sets", json={"name": "kerst"}).status_code == 201
	assert editor.post("/api/sets", json={"name": "kerst"}).status_code == 409
	assert editor.post("/api/sets", json={"name": "met spatie"}).status_code == 400

	loaded = editor.get("/api/sets/kerst/rounds/Finale").get_json()
	questions = loaded["questions"]
	questions[0]["question"] = "Nieuwe vraag"
	saved = editor.put("/api/sets/kerst/rounds/Finale", json={"questions": questions, "version": loaded["version"]})
	assert saved.status_code == 200
	assert store.sets["kerst"]["Finale"][0]["question"] == "Nieuwe vraag"
	assert store.sets["default"]["Finale"][0]["question"] == "Noem er vijf"

	assert editor.delete("/api/sets/kerst").status_code == 200
	assert "kerst" not in store.sets
	assert editor.delete("/api/sets/default").status_code == 403


def test_conflicting_save_is_refused_unless_forced(editor, store):
	first = editor.get("/api/sets/default/rounds/Finale").get_json()
	editor.put("/api/sets/default/rounds/Finale", json={"questions": first["questions"][:9], "version": first["version"]})

	stale = editor.put("/api/sets/default/rounds/Finale", json={"questions": first["questions"], "version": first["version"]})
	assert stale.status_code == 409
	assert len(store.sets["default"]["Finale"]) == 9

	forced = editor.put("/api/sets/default/rounds/Finale", json={"questions": first["questions"], "version": first["version"], "force": True})
	assert forced.status_code == 200
	assert len(store.sets["default"]["Finale"]) == 10


def test_invalid_questions_are_not_saved(editor, store):
	loaded = editor.get("/api/sets/default/rounds/Puzzel").get_json()
	before = json.dumps(store.sets["default"]["Puzzel"])
	response = editor.put("/api/sets/default/rounds/Puzzel", json={"questions": [{"keywords": ["a"], "answer": "x"}], "version": loaded["version"]})
	assert response.status_code == 422
	assert json.dumps(store.sets["default"]["Puzzel"]) == before


def test_unknown_round_and_set(editor):
	assert editor.get("/api/sets/default/rounds/Bogus").status_code == 404
	assert editor.get("/api/sets/nope/rounds/Finale").status_code == 404


def test_upload_returns_storage_url(editor, store):
	response = editor.post("/api/sets/default/media",
						   data={"image": (io.BytesIO(b"png"), "foto.png")},
						   content_type="multipart/form-data")
	assert response.status_code == 201
	assert response.get_json()["url"].startswith("https://storage.example.com/default/")


def test_backup_round_trip(editor, store):
	backup = editor.get("/api/sets/default/export")
	assert backup.status_code == 200
	assert "attachment" in backup.headers["Content-Disposition"]

	restored = editor.post("/api/sets/import",
						   data={"file": (io.BytesIO(backup.data), "default.json"), "name": "hersteld"},
						   content_type="multipart/form-data")
	assert restored.status_code == 201
	assert store.sets["hersteld"] == store.sets["default"]

	everything = editor.get("/api/export").get_json()
	assert {s["name"] for s in everything["sets"]} == {"default", "hersteld"}


def test_broken_backup_creates_nothing(editor, store):
	data = json.dumps({"name": "kapot", "rounds": {"Finale": [{"question": 1}]}}).encode()
	response = editor.post("/api/sets/import", data={"file": (io.BytesIO(data), "kapot.json")},
						   content_type="multipart/form-data")
	assert response.status_code == 422
	assert "kapot" not in store.sets


def test_healthz(client):
	assert client.get("/healthz").get_json() == {"ok": True, "database": "ok"}
