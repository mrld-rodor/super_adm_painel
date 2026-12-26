"""
Cria (ou atualiza a senha de) um super_admin.

Uso:
    python create_super_admin.py admin@seudominio.com "SenhaMuitoForte!2025"

Comportamento:
  - Se o email não existe em `usuarios` → cria com tipo='super_admin'
  - Se já existe (qualquer tipo) → atualiza a senha E garante tipo='super_admin'
  - Sempre garante filial_id=NULL, ativo=True
"""
import sys
from werkzeug.security import generate_password_hash
from app import create_app
from app.models import db, Usuario

if len(sys.argv) != 3:
    print('Uso: python create_super_admin.py <email> <senha>')
    sys.exit(1)

email = sys.argv[1].lower().strip()
senha = sys.argv[2]

if len(senha) < 8:
    print('⚠ Senha muito curta (mínimo 8 caracteres). Abortando.')
    sys.exit(1)

app = create_app()
with app.app_context():
    user = Usuario.query.filter_by(email=email).first()
    senha_hash = generate_password_hash(senha)

    if user:
        user.senha_hash = senha_hash
        user.tipo = 'super_admin'
        user.filial_id = None
        user.ativo = True
        acao = 'atualizado'
    else:
        user = Usuario(
            email=email,
            senha_hash=senha_hash,
            tipo='super_admin',
            filial_id=None,
            ativo=True,
        )
        db.session.add(user)
        acao = 'criado'

    db.session.commit()
    print(f'✓ super_admin {acao}: {email}')