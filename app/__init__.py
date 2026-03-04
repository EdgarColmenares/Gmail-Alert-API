from flask import Flask
from .config import Config
from .auth import auth_bp
from .routes import routes_bp


def create_app() -> Flask:
    app = Flask(__name__)

    # Validar variables de entorno críticas al arrancar
    Config.validate()
    app.secret_key = Config.SECRET_KEY

    app.register_blueprint(auth_bp)
    app.register_blueprint(routes_bp)

    return app
