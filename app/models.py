"""Models SQLAlchemy — versão mínima funcional (completa depois)."""

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class Filial(db.Model):
    __tablename__ = 'filiais'
    id        = db.Column(db.Integer, primary_key=True)
    nome      = db.Column(db.String(100), nullable=False)
    slug      = db.Column(db.String(50),  nullable=False, unique=True)
    endereco  = db.Column(db.String(255))
    telefone  = db.Column(db.String(20))
    email     = db.Column(db.String(100))
    ativo     = db.Column(db.Boolean, nullable=False, default=True)
    criado_em = db.Column(db.DateTime, nullable=False,
                          server_default=db.func.current_timestamp())


class Profissional(db.Model):
    __tablename__ = 'profissionais'
    id                = db.Column(db.Integer, primary_key=True)
    filial_id         = db.Column(db.Integer, db.ForeignKey('filiais.id'),
                                  nullable=False, index=True)
    nome              = db.Column(db.String(100), nullable=False)
    especialidade     = db.Column(db.String(100), nullable=False)
    email             = db.Column(db.String(100))
    telefone          = db.Column(db.String(20))
    intervalo_minutos = db.Column(db.Integer, nullable=False, default=15)
    ativo             = db.Column(db.Boolean, nullable=False, default=True)


class Cliente(db.Model):
    __tablename__ = 'clientes'
    id        = db.Column(db.Integer, primary_key=True)
    filial_id = db.Column(db.Integer, db.ForeignKey('filiais.id'),
                          nullable=False, index=True)
    nome      = db.Column(db.String(100), nullable=False)
    email     = db.Column(db.String(100))
    telefone  = db.Column(db.String(20))


class Servico(db.Model):
    __tablename__ = 'servicos'
    id              = db.Column(db.Integer, primary_key=True)
    filial_id       = db.Column(db.Integer, db.ForeignKey('filiais.id'),
                                nullable=False, index=True)
    nome            = db.Column(db.String(100), nullable=False)
    descricao       = db.Column(db.Text)
    duracao_minutos = db.Column(db.Integer, nullable=False)
    preco           = db.Column(db.Numeric(10, 2), nullable=False)
    ativo           = db.Column(db.Boolean, nullable=False, default=True)


class Agendamento(db.Model):
    __tablename__ = 'agendamentos'
    id              = db.Column(db.Integer, primary_key=True)
    filial_id       = db.Column(db.Integer, db.ForeignKey('filiais.id'),
                                nullable=False, index=True)
    profissional_id = db.Column(db.Integer,
                                db.ForeignKey('profissionais.id'),
                                nullable=False)
    cliente_id      = db.Column(db.Integer,
                                db.ForeignKey('clientes.id'),
                                nullable=False)
    servico_id      = db.Column(db.Integer,
                                db.ForeignKey('servicos.id'),
                                nullable=False)
    data_hora       = db.Column(db.DateTime, nullable=False)
    status          = db.Column(
        db.Enum('scheduled', 'completed', 'cancelled',
                name='agendamento_status'),
        nullable=False, default='scheduled',
    )

    profissional = db.relationship('Profissional')
    cliente      = db.relationship('Cliente')
    servico      = db.relationship('Servico')