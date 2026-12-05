"""A generic game show: rounds, subrounds and players. DeSlimsteMens builds on it."""
import logging
import secrets

log = logging.getLogger(__name__)


class Player:
	def __init__(self, name, points=0):
		self.name = name
		self.points = points
		self.finalist = False

	def as_dict(self):
		return dict(self.__dict__)


class Gameshow:
	def __init__(self, name, rounds, player_names):
		self.name = name
		self.running = False
		# Changes with every new game, so open screens know to start over
		self.game_id = secrets.token_hex(4)

		# e.g. [ "3-6-9", "Open deur", "Galerij" ]
		self.rounds = list(rounds)
		self.current_round = 0
		self.current_round_text = self.rounds[0]
		self.current_subround = 0

		self.players = [Player(player_name) for player_name in player_names]
		self.no_players = len(self.players)
		self.active_player = None
		self.active_player_index = None

	@property
	def is_last_round(self):
		return self.current_round == len(self.rounds) - 1

	def advance_round(self):
		"""Go to the next round. Returns False when this already is the last round."""
		if self.is_last_round:
			log.warning("Cannot advance beyond the last round (%s)", self.current_round_text)
			return False

		self.current_round += 1
		self.current_round_text = self.rounds[self.current_round]
		self.current_subround = 0
		log.info("Round advanced to %s", self.current_round_text)
		return True

	def advance_subround(self):
		self.current_subround += 1
		log.info("Subround advanced to %d", self.current_subround)

	def set_active_player(self, player_index):
		self.active_player = self.players[player_index]
		self.active_player_index = player_index

	def start_game(self):
		self.running = True
		log.info("Game started")

	def end_game(self):
		self.running = False
		log.info("Game ended")

	# Attributes that stay on the server: they are large, secret or meaningless to clients
	PRIVATE_FIELDS = ()

	def as_dict(self):
		"""The game state as plain data, sent to every screen."""
		state = {key: value for key, value in self.__dict__.items()
				 if key not in self.PRIVATE_FIELDS}
		state["players"] = [player.as_dict() for player in self.players]
		if self.active_player is not None:
			state["active_player"] = self.active_player.as_dict()
		return state
