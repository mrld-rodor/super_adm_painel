from dotenv import load_dotenv
load_dotenv()

from flask import Flask, jsonify, request, redirect, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman

from .models import db, Usuario

login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["200 per minute"],
)


def create_app():
    app = Flask(__name__)
    app.config.from_object('config.Config')

    # ---------- Segurança de sessão e cookies ----------
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=app.config.get('COOKIE_SECURE', False),
        PERMANENT_SESSION_LIFETIME=1800,
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SAMESITE='Lax',
        REMEMBER_COOKIE_SECURE=app.config.get('COOKIE_SECURE', False),
    )

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    # ---------- Flask-Login ----------
    login_manager.init_app(app)
    login_manager.login_view = 'main.login'
    login_manager.session_protection = 'strong'

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Usuario, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        # API → JSON 401. UI → redireciona para login.
        if request.path.startswith('/api/'):
            return jsonify(error='autenticacao_necessaria'), 401
        return redirect(url_for('main.login', next=request.url))

    # ---------- Headers de segurança (Talisman) ----------
    # CSP libera os CDNs do dashboard (Tailwind + Chart.js + FontAwesome)
    csp = {
        'default-src': "'self'",
        'script-src': [
            "'self'", "'unsafe-inline'", "'unsafe-eval'",
            "https://cdn.tailwindcss.com",
            "https://cdn.jsdelivr.net",
        ],
        'style-src': [
            "'self'", "'unsafe-inline'",
            "https://cdnjs.cloudflare.com",
            "https://fonts.googleapis.com",
        ],
        'font-src': [
            "'self'",
            "https://cdnjs.cloudflare.com",
            "https://fonts.gstatic.com",
        ],
        'img-src': ["'self'", "data:"],
        'connect-src': "'self'",
    }
    Talisman(
        app,
        content_security_policy=csp,
        force_https=False,               # True só atrás de HTTPS real
        strict_transport_security=False,  # HSTS só com HTTPS
    )

    # ---------- Blueprint ----------
    from .routes import bp
    app.register_blueprint(bp)

    return app