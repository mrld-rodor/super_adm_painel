"""
Uso:
    python reset_senha.py email@exemplo.com "NovaSenhaForte!2025"
"""
import sys
from werkzeug.security import generate_password_hash
from app import create_app
from app.models import db, Usuario

if len(sys.argv) != 3:
    print('Uso: python reset_senha.py <email> <nova_senha>')
    sys.exit(1)

email, senha = sys.argv[1].lower().strip(), sys.argv[2]
app = create_app()

with app.app_context():
    user = Usuario.query.filter_by(email=email).first()
    if not user:
        print(f'Usuário {email!r} não encontrado.')
        sys.exit(1)
    user.senha_hash = generate_password_hash(senha)
    db.session.commit()
    print(f'✓ Senha atualizada para {email}')