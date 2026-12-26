import os
from urllib.parse import quote_plus


class Config:
    # ---------- Banco ----------
    DB_HOST     = os.getenv('DB_HOST', 'localhost')
    DB_PORT     = int(os.getenv('DB_PORT', 3306))
    DB_USER     = os.getenv('DB_USER', 'root')
    DB_PASSWORD = os.getenv('DB_PASSWORD', '')
    DB_NAME     = os.getenv('DB_NAME', 'agendamentos_teste')

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}@"
        f"{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # ---------- Segurança ----------
    SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'dev-secret-change-me')
    COOKIE_SECURE = os.getenv('COOKIE_SECURE', 'false').lower() == 'true'

    # Flask-Limiter (dev = memória; produção usar redis://)
    RATELIMIT_STORAGE_URI = os.getenv('RATELIMIT_STORAGE_URI', 'memory://')