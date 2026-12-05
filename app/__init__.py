import os
import secrets
from datetime import timedelta

from flask import Flask
from flask_socketio import SocketIO

socketio = SocketIO()


def create_app(question_set=None, player_names=None, debug=False):
	"""Create the application. With a question set and players, a game starts right away."""
	app = Flask(__name__)
	app.debug = debug
	# Signs the editor login cookie; random (logs editors out on restart) when not set
	app.config['SECRET_KEY'] = (os.environ.get('SECRET_KEY') or os.environ.get('EDITOR_SECRET_KEY')
								or secrets.token_hex(32))
	app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024  # uploads
	app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
	app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
	app.config['SESSION_COOKIE_SECURE'] = bool(os.environ.get('RENDER'))
	app.config['question_set'] = None
	app.config['game'] = None

	from .main import main as main_blueprint
	app.register_blueprint(main_blueprint, url_prefix='')

	socketio.init_app(app)

	if question_set and player_names:
		from .main.routes import start_game
		with app.app_context():
			start_game(question_set, player_names)

	return app
