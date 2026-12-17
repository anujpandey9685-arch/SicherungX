"""Application factory + WSGI entry point."""
import os
import sys

from flask import Flask

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
from backend.routes import api_bp, login_manager, main_bp  # noqa: E402
from utils.logger import setup_logger  # noqa: E402

logger = setup_logger('app', 'backend.log')


def create_app():
    app = Flask(__name__,
                template_folder=config.TEMPLATE_DIR,
                static_folder=config.STATIC_DIR)
    app.config['SECRET_KEY'] = config.SECRET_KEY

    login_manager.init_app(app)
    login_manager.login_view = 'main.login'

    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp, url_prefix='/api')

    logger.info("SicherungX backend initialised.")
    return app


if __name__ == '__main__':
    from database.db_init import init_db
    init_db()
    from waitress import serve
    application = create_app()
    logger.info("Serving on %s:%s", config.HOST, config.PORT)
    serve(application, host=config.HOST, port=config.PORT)
