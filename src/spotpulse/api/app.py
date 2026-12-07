from flask import Flask

from src.spotpulse.api.data import bp as data_blueprint


def create_app() -> Flask:
    app = Flask(__name__)
    app.json.sort_keys = False  # keep the key order of the responses
    app.register_blueprint(data_blueprint)
    return app