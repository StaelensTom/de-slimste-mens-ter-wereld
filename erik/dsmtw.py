"""The rules of De Slimste Mens Ter Wereld.

All game state lives in one DeSlimsteMens object. The Socket.IO handlers in
app/main/events.py call its methods and broadcast as_dict() to every screen.
Methods that get input from a screen ignore input that doesn't fit the current
state (a double click, a stale screen), so a game can never get stuck or crash
because of it.
"""
import logging
import random
import time

from gameshow.gameshow import Gameshow

log = logging.getLogger(__name__)

ROUNDS = [ "3-6-9", "Open deur", "Puzzel", "Galerij", "Collectief geheugen", "Finale" ]
QUESTIONS_IN_369 = 15
PUZZLES_PER_PLAYER = 3
KEYWORDS_PER_PUZZLE = 4
STARTING_SECONDS = 60

# Seconds for a correct answer (Collectief geheugen goes up: 10, 20, 30, ...)
SECONDS_369 = 10
SECONDS_PER_ANSWER = { "Open deur": 20, "Puzzel": 30, "Galerij": 10, "Finale": 20 }
SECONDS_STEP_COLLECTIEF = 10

# Rounds where every player gets one subround, starting with whoever has the fewest seconds
PLAYER_ROUNDS = [ "Open deur", "Puzzel", "Galerij", "Collectief geheugen" ]
# Rounds where answers are picked from a list on the host screen
LIST_ROUNDS = PLAYER_ROUNDS + [ "Finale" ]

# Values of to_advance
SUBROUND, ROUND, VIDEO = "subround", "round", "video"


def _is_index(value, length):
	return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < length


class DeSlimsteMens(Gameshow):
	# The full question list stays on the server so player screens can't peek at answers
	PRIVATE_FIELDS = ("questions", "timer_start")

	def __init__(self, players, questions_by_round, finale_rules=True):
		super().__init__("De Slimste Mens Ter Wereld", ROUNDS, players)

		self.settings = { "369_round_no": QUESTIONS_IN_369 }

		self.questions = [ [] for _ in self.rounds ]
		self.warnings = self.load_questions(questions_by_round)

		# Start off by setting the current question to the first question
		# This, of course, assumes we're starting in 3-6-9
		self.current_question = None
		self.set_current_question(0)

		# Open deur: a player is free to choose whichever questioneer they want
		self.available_questions = []
		self.question_history = []

		# Used to signal whether it's time to answer a specific question (Open deur)
		self.answer_time = False

		# Indices of the answers found for the current question
		self.answers_found = []
		# Collectief geheugen: seconds awarded per found answer, in the order found
		self.awarded_seconds = []

		# Galerij: the overview part after answering, and the image being shown
		self.overview = False
		self.galerij_index = 0

		# Every player starts with 60 seconds, which they'll need in the game
		# ...and maybe also in the finals!
		for player in self.players:
			player.points = STARTING_SECONDS

		# The finalists: the best two players with finale_rules, the worst two otherwise
		self.finale_rules = finale_rules
		self.finalist_player_indices = []

		# Seconds clock
		self.timer_running = False
		self.timer_start = None

		# Instead of immediately advancing the game when all answers have been
		# given / no turns are left / there are no more subrounds, we hold the current
		# screen for a little longer so the host can still review the answers.
		self.to_advance = None

		# Only show the clock toggle on the client when necessary
		self.clock_visible = False

		# Player with last turn
		# Important for ex aequo scores in the Finale round
		self.last_player_index = 1

		# The leftmost player should start
		self.set_active_player(0)
		self.turn_history = []
		self.player_history = []

	def as_dict(self):
		state = super().as_dict()
		state["clock_seconds_left"] = self.clock_seconds_left()
		return state

	@property
	def waiting_to_advance(self):
		"""The current question is over; the host is reviewing it before moving on."""
		return self.to_advance in (SUBROUND, ROUND)

	#
	# Turn taking
	#

	# We use the turn history to keep track of which players have already had a guess
	# in this specific subround. This allows game-crucial mechanics such as keeping track
	# of who can complement an answer first.
	# The player history is the same, but for whose subround it is (EXTERNAL turns).
	def reset_turn_history(self, save_latest_player=True):
		if save_latest_player and self.turn_history:
			self.last_player_index = self.turn_history[-1]
		self.turn_history = []

	def reset_player_history(self):
		self.player_history = []

	# Simple turn advancement, not based on seconds: 1 -> 2 -> 3 etc.
	# Only used in 3-6-9
	def advance_turn_simply(self):
		if len(self.turn_history) == self.no_players:
			# Everyone had a go: give the turn back to the first player and move on
			self.set_active_player(self.turn_history[0])
			self.to_advance = SUBROUND
			return

		self.set_active_player((self.turn_history[-1] + 1) % self.no_players)

	# Turn advancement based on seconds: the player with the fewest seconds
	# who did not already have a go takes the turn
	def advance_turn_logically(self, history=None):
		# "history" can either be the EXTERNAL turn history or the INTERNAL turn history
		if history is None:
			history = self.turn_history

		candidates = [ index for index, player in enumerate(self.players)
					   if index not in history
					   and (self.current_round_text != "Finale" or player.finalist) ]
		if not candidates:
			log.warning("No player left to take the turn")
			return

		lowest = min(self.players[index].points for index in candidates)
		tied = [ index for index in candidates if self.players[index].points == lowest ]
		next_player_index = tied[0]

		# Both finalists have the same score: the player who had the turn last goes first
		if self.current_round_text == "Finale" and self.current_subround != 0 \
			and len(tied) > 1 and self.last_player_index in tied:
			next_player_index = self.last_player_index

		self.set_active_player(next_player_index)
		history.append(next_player_index)

	#
	# Round flow
	#

	def advance_round(self):
		if self.is_last_round:
			log.warning("Already in the last round")
			return False

		# Whatever was going on in the old round is over
		self.clock_stop(pass_turn=False)
		self.to_advance = None

		super().advance_round()

		self.reset_player_history()
		self.reset_turn_history()

		# Show client clock for all rounds except 3-6-9
		if self.current_round_text != "3-6-9":
			self.clock_visible = True

		# Needs to come before general advance, else no finalists will be found
		if self.current_round_text == "Finale":
			self.prepare_finale()

		self.general_advance()

		if self.current_round_text == "Open deur":
			self.set_available_questions()
		return True

	# Advance the subround, and clear the turn history
	def advance_subround(self):
		self.clock_stop(pass_turn=False)
		self.to_advance = None

		self.reset_turn_history()

		if self.current_round_text == "Finale":
			# Player history is reset over subrounds in the Finale round as well
			self.reset_player_history()

		# Every Galerij subround ends with an overview of all images
		if self.current_round_text == "Galerij" and not self.overview:
			self.reset_galerij_index()
			self.overview = True
			return

		# Find the end of a round
		if self.current_round_text == "3-6-9":
			if self.current_subround == self.settings["369_round_no"] - 1:
				self.advance_round()
				return
		elif self.current_round_text in PLAYER_ROUNDS:
			if self.current_subround == self.no_players - 1:
				self.advance_round()
				return

			# Reset the current question, else the questioneer face stays on screen
			self.current_question = None

		super().advance_subround()
		self.general_advance()

	# Logic shared by round advance and subround advance
	def general_advance(self):
		self.answers_found = []
		self.answer_time = False

		if self.current_round_text == "Open deur":
			# No question until the player picks a questioneer
			self.current_question = None
		else:
			# Subround 0 <=> question 0 etc.
			self.set_current_question(self.current_subround)

		if self.current_round_text in LIST_ROUNDS:
			# Player with the least seconds can start
			# We decide on the GLOBAL turn first (*not* complement turns)
			self.advance_turn_logically(history=self.player_history)
			# Then the INTERNAL turn (= the one used for complement turns) starts with them
			self.turn_history.append(self.active_player_index)

		if self.current_round_text == "Galerij":
			# The overview part comes after answering
			self.overview = False
			self.reset_galerij_index()

		if self.current_round_text == "Collectief geheugen":
			# Wait until the host plays the video
			self.to_advance = VIDEO
			self.awarded_seconds = []

	def set_current_question(self, question_no):
		if self.current_round_text == "Puzzel":
			self.set_current_question_puzzle(question_no)
			return

		questions = self.questions[self.current_round]
		if not questions:
			self.current_question = None
			return
		if question_no >= len(questions):
			# Only the Finale has no fixed number of questions: start over rather than crash
			log.warning("Out of %s questions, starting over", self.current_round_text)
			question_no %= len(questions)
		self.current_question = questions[question_no]

	# Used only in Open deur because question order is free there
	def set_available_questions(self):
		self.available_questions = self.questions[self.current_round][:self.no_players]
		self.question_history = []

	# Used to *actually* advance after host review
	def release_advance(self):
		to_advance, self.to_advance = self.to_advance, None

		if to_advance == SUBROUND:
			self.advance_subround()
		elif to_advance == ROUND:
			self.advance_round()
		elif to_advance == VIDEO:
			return VIDEO
		return False

	#
	# Clock
	#

	def clock_start(self):
		"""Start the active player's clock. Returns False if it was already running."""
		if self.timer_running or self.active_player is None:
			return False
		log.info("Timer started")
		self.timer_start = time.monotonic()
		self.timer_running = True
		return True

	def clock_stop(self, pass_turn=True):
		"""Stop the clock and take the seconds used from the active player.

		Returns False (and does nothing) if the clock wasn't running.
		"""
		if not self.timer_running:
			return False
		log.info("Timer halted")
		self.active_player.points -= round(time.monotonic() - self.timer_start)
		self.timer_running = False
		self.timer_start = None

		if pass_turn:
			self.answer_pass()
		return True

	def clock_seconds_left(self):
		"""The active player's seconds right now, counting the running clock."""
		if self.active_player is None:
			return None
		if not self.timer_running:
			return self.active_player.points
		return self.active_player.points - (time.monotonic() - self.timer_start)

	#
	# Answering
	#

	def answer_correct(self, answer_index=None):
		"""Register a correct answer. Returns the seconds awarded, or None."""
		if not self.running or self.waiting_to_advance:
			return None

		round_text = self.current_round_text
		if round_text == "3-6-9":
			return self.handle_369_answer_correct()

		if round_text == "Galerij":
			if self.overview:
				return None
			primary = len(self.turn_history) == 1
			if primary and answer_index is None:
				answer_index = self.galerij_index
			registered = self.handle_list_answer_correct(answer_index, SECONDS_PER_ANSWER[round_text])
			# Only move to the next image if the primary player is answering
			if primary:
				self.advance_galerij()
			return SECONDS_PER_ANSWER[round_text] if registered else None

		if round_text == "Collectief geheugen":
			# Every answer is worth more than the one before
			points = SECONDS_STEP_COLLECTIEF * (len(self.answers_found) + 1)
			if not self.handle_list_answer_correct(answer_index, points):
				return None
			self.awarded_seconds.append(points)
			return points

		if round_text in LIST_ROUNDS:
			points = SECONDS_PER_ANSWER[round_text]
			return points if self.handle_list_answer_correct(answer_index, points) else None

		return None

	def answer_pass(self):
		if not self.running or self.waiting_to_advance:
			return

		round_text = self.current_round_text
		if round_text == "3-6-9":
			self.handle_369_answer_pass()
		elif round_text == "Galerij" and (len(self.turn_history) == 1 or self.overview):
			# The primary player skips an image; in the overview "pass" just means next
			self.advance_galerij()
		elif round_text in LIST_ROUNDS:
			self.handle_list_answer_pass()

	def award_seconds(self, seconds):
		self.active_player.points += seconds

	def other_finalist_index(self):
		first, second = self.finalist_player_indices
		return second if self.active_player_index == first else first

	def deduct_seconds(self, seconds):
		"""Finale: a correct answer takes seconds from the other finalist."""
		target = self.players[self.other_finalist_index()]
		target.points -= seconds

		if target.points <= 0:
			target.points = 0
			self.clock_stop(pass_turn=False)
			self.end_game()

	def handle_list_answer_correct(self, answer_index, awarded_seconds):
		"""Returns True if the answer was registered."""
		answers = (self.current_question or {}).get("answers") or []
		if not _is_index(answer_index, len(answers)):
			log.warning("Ignoring answer %r: not an answer to this question", answer_index)
			return False
		if answer_index in self.answers_found:
			log.info("Ignoring answer %r: already found", answer_index)
			return False

		self.answers_found.append(answer_index)

		if self.current_round_text == "Finale":
			self.deduct_seconds(awarded_seconds)
		else:
			self.award_seconds(awarded_seconds)

		if self.running and len(self.answers_found) == len(self.current_question["answers"]):
			self.clock_stop(pass_turn=False)
			self.to_advance = SUBROUND
		return True

	def handle_list_answer_pass(self):
		# The player who passes stops their clock; the next player starts their own
		self.clock_stop(pass_turn=False)

		# If no one is left to guess, move on
		if len(self.turn_history) == self.no_players or \
			(self.current_round_text == "Finale" and len(self.turn_history) == 2):
			self.to_advance = SUBROUND
			return

		self.advance_turn_logically()

	#
	# 3-6-9
	#

	def handle_369_answer_correct(self):
		points_awarded = None

		# Every third question is worth 10 seconds
		if (self.current_subround + 1) % 3 == 0:
			points_awarded = SECONDS_369
			self.award_seconds(points_awarded)

		self.to_advance = SUBROUND
		return points_awarded

	def handle_369_answer_pass(self):
		self.turn_history.append(self.active_player_index)
		self.advance_turn_simply()

	#
	# Open deur
	#

	def open_deur_choose(self, questioneer_index):
		"""Pick a questioneer. Returns their video, or None if the choice isn't possible now."""
		if self.current_round_text != "Open deur" or self.answer_time:
			return None
		if not _is_index(questioneer_index, len(self.available_questions)):
			log.warning("Ignoring Open deur choice %r", questioneer_index)
			return None
		if questioneer_index in self.question_history:
			log.info("Open deur question %d was already asked", questioneer_index)
			return None

		self.current_question = self.available_questions[questioneer_index]
		self.question_history.append(questioneer_index)
		self.answer_time = True
		return self.current_question.get("video") or None

	#
	# Puzzel
	#

	def set_current_question_puzzle(self, puzzle_index):
		# Each puzzle combines three questions of four keywords each
		start = puzzle_index * PUZZLES_PER_PLAYER
		picked_questions = self.questions[self.current_round][start:start + PUZZLES_PER_PLAYER]

		keywords_with_indices = [ (keyword, answer_index)
								  for answer_index, question in enumerate(picked_questions)
								  for keyword in question["keywords"] ]
		random.shuffle(keywords_with_indices)

		self.current_question = {
			"keywords": [ keyword for keyword, _ in keywords_with_indices ],
			# Which answer each keyword belongs to
			"answer_indices": [ answer_index for _, answer_index in keywords_with_indices ],
			"answers": [ question["answer"] for question in picked_questions ],
		}

	#
	# Galerij
	#

	def reset_galerij_index(self):
		self.galerij_index = 0
		self.show_galerij_image()

	def show_galerij_image(self):
		self.current_question["image"] = self.current_question["images"][self.galerij_index]

	def advance_galerij(self):
		if self.galerij_index < len(self.current_question["images"]) - 1:
			self.galerij_index += 1
			self.show_galerij_image()
			return

		# End of the gallery
		if self.overview:
			self.advance_subround()
			return

		# The primary player is done; their clock stops and the others can complement
		self.clock_stop(pass_turn=False)
		self.current_question["image"] = None
		if self.to_advance is None:
			self.handle_list_answer_pass()

	#
	# Finale
	#

	def prepare_finale(self):
		# With final episode rules, the best two players play the Finale round
		# With regular rules, the worst two
		scores_with_indices = sorted(((player.points, index) for index, player in enumerate(self.players)),
									 reverse=self.finale_rules)
		self.finalist_player_indices = [ index for _, index in scores_with_indices[:2] ]

		for index in self.finalist_player_indices:
			self.players[index].finalist = True

	def timeout(self):
		"""The active finalist ran out of seconds: the other finalist wins."""
		if not self.timer_running:
			return False
		self.clock_stop(pass_turn=False)
		self.active_player.points = 0
		self.end_game()
		return True

	def end_game(self):
		self.clock_stop(pass_turn=False)
		super().end_game()

	#
	# Question loading
	#

	def load_questions(self, questions_by_round):
		"""Take the questions per round ({round: [question, ...]}).

		Returns a list of problems with rounds that have too few questions.
		"""
		for i, round_text in enumerate(self.rounds):
			self.questions[i] = list(questions_by_round.get(round_text) or [])
		return question_set_problems(questions_by_round, self.no_players)


def question_set_problems(questions_by_round, no_players):
	"""Rounds that don't have enough questions to play with this many players."""
	needed = {
		"3-6-9": QUESTIONS_IN_369,
		"Open deur": no_players,
		"Puzzel": no_players * PUZZLES_PER_PLAYER,
		"Galerij": no_players,
		"Collectief geheugen": no_players,
		"Finale": 1,
	}
	problems = []
	for round_text in ROUNDS:
		count = len(questions_by_round.get(round_text) or [])
		if count < needed[round_text]:
			problems.append(f"{round_text}: {count} vragen, minstens {needed[round_text]} nodig")
	return problems
