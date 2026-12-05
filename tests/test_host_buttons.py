"""Layout of the presenter's Goed / Fout / Verder buttons.

"Verder" must sit right next to Goed / Fout, never in the same spot, so a double tap on
Goed or Fout can't also press "Verder" (and the other way round).
"""
from html.parser import HTMLParser

import pytest

from app.main import routes


class ButtonRows(HTMLParser):
	"""Collects the buttons of every element with one of the given classes, in order."""

	def __init__(self, row_classes):
		super().__init__()
		self.row_classes = row_classes
		self.rows = []
		self._stack = []  # (tag, row or None)

	def handle_starttag(self, tag, attrs):
		attrs = dict(attrs)
		classes = (attrs.get("class") or "").split()
		row = [] if any(c in classes for c in self.row_classes) else None
		if row is not None:
			self.rows.append(row)
		if tag == "button":
			for _, open_row in reversed(self._stack):
				if open_row is not None:
					open_row.append({"classes": classes, "onclick": attrs.get("onclick") or "",
									 "id": attrs.get("id")})
					break
		if tag not in ("img", "br", "input", "source", "link", "meta"):
			self._stack.append((tag, row))

	def handle_endtag(self, tag):
		while self._stack:
			open_tag, _ = self._stack.pop()
			if open_tag == tag:
				break


@pytest.fixture
def host_html(client, store, app):
	with app.app_context():
		routes.start_game("default", ["Anna", "Bert", "Carla"])
	response = client.get("/host")
	assert response.status_code == 200
	return response.get_data(as_text=True)


def is_advance(button):
	return "releaseAdvance" in button["onclick"]


def is_good(button):
	return "correct" in button["onclick"] or "correct" in button["classes"]


def is_bad(button):
	return "pass()" in button["onclick"]


def test_no_floating_verder_button(host_html):
	assert 'class="float' not in host_html


def test_hostbar_verder_sits_right_after_goed_and_fout(host_html):
	parser = ButtonRows(["hostbar-group"])
	parser.feed(host_html)
	(buttons,) = parser.rows
	kinds = ["good" if is_good(b) else "bad" if is_bad(b) else "advance" if is_advance(b) else "other"
			 for b in buttons]
	i = kinds.index("good")
	assert kinds[i:i + 3] == ["good", "bad", "advance"]
	assert kinds.count("advance") == 1


def test_round_controls_have_verder_next_to_goed_and_fout(host_html):
	parser = ButtonRows(["controls"])
	parser.feed(host_html)
	# 3-6-9 and Galerij have their own Goed / Fout row
	assert len(parser.rows) == 2
	for buttons in parser.rows:
		assert len(buttons) == 3
		good, bad, advance = buttons
		assert is_good(good) and is_bad(bad) and is_advance(advance)
		assert "advance-btn" in advance["classes"]


def test_css_keeps_goed_fout_place_and_shows_verder_beside_them():
	css = open("app/static/css/game.css", encoding="utf-8").read()
	# Goed / Fout are hidden with visibility (they keep their place), not removed
	assert ".unadvanced .controls {\n\tvisibility: hidden;" in css
	assert ".unadvanced .controls .advance-btn {\n\tdisplay: inline-flex;" in css
	# The host bar keeps a place for Verder, so the buttons after it never shift
	assert ".hb-advance {\n\tvisibility: hidden;" in css
	assert ".input-locked .advance-btn" in css


def test_galerij_hides_found_button_without_moving_the_others():
	js = open("app/static/js/rounds/Galerij.js", encoding="utf-8").read()
	assert 'classList.toggle("invisible"' in js
	assert "d-none" not in js.split("correctButton", 1)[1]


def test_double_tap_guard_in_client():
	js = open("app/static/js/dsmtw.js", encoding="utf-8").read()
	for method in ("correct(answerValue = null)", "pass()", "releaseAdvance()"):
		body = js.split(method, 1)[1].split("}", 1)[0]
		assert "this.inputLocked()" in body, method
	assert "this.lockInput();" in js
