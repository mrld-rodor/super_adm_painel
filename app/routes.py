from datetime import datetime, timedelta
from urllib.parse import urlparse

from flask import (Blueprint, render_template, request, jsonify,
                   redirect, url_for, session)
from flask_login import (login_user, logout_user, login_required,
                         current_user)
from sqlalchemy import func, extract, case
from sqlalchemy.orm import joinedload
from werkzeug.security import check_password_hash

from .models import (db, Filial, Profissional, Cliente, Servico,
                     Agendamento, Usuario)
from . import limiter

bp = Blueprint('main', __name__)


# ============================================================
# Helpers
# ============================================================
def _is_safe_url(target: str) -> bool:
    """Bloqueia open redirect: só permite URLs do próprio host."""
    if not target:
        return False
    ref = urlparse(request.host_url)
    test = urlparse(target)
    return (test.scheme in ('', 'http', 'https')
            and (test.netloc == '' or test.netloc == ref.netloc))


def _periodo_bounds(periodo: str):
    agora = datetime.utcnow()
    mapa = {'7d': 7, '30d': 30, '90d': 90, '12m': 365}
    dias = mapa.get(periodo)
    if dias is None:
        return None, None, None, agora
    inicio = agora - timedelta(days=dias)
    inicio_anterior = inicio - timedelta(days=dias)
    return inicio, inicio_anterior, inicio, agora


def _meses_atras(dt, n):
    ano, mes = dt.year, dt.month - n
    while mes <= 0:
        mes += 12
        ano -= 1
    return dt.replace(year=ano, month=mes, day=1,
                      hour=0, minute=0, second=0, microsecond=0)


def _to_float(v):
    return float(v) if v is not None else 0.0


# ============================================================
# Autenticação
# ============================================================
@bp.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per minute")
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        email = (request.form.get('email') or '').strip().lower()
        senha = request.form.get('password') or ''
        lembrar = request.form.get('remember') == 'on'

        user = Usuario.query.filter_by(email=email, ativo=True).first()

        # Mensagem genérica: não revela se o email existe
        if not user or not check_password_hash(user.senha_hash, senha):
            return render_template('login.html',
                                erro='Credenciais inválidas.'), 401

        login_user(user, remember=lembrar)
        session.permanent = True

        next_url = request.args.get('next')
        if _is_safe_url(next_url):
            return redirect(next_url)
        return redirect(url_for('main.index'))

    return render_template('login.html')


@bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('main.login'))


# ============================================================
# Dashboard
# ============================================================
@bp.route('/')
@login_required
def index():
    if current_user.tipo != 'super_admin':
        return render_template('sem_acesso.html',
            mensagem='Seu perfil não tem acesso ao painel.'), 403

    filiais = Filial.query.filter_by(ativo=True).order_by(Filial.nome).all()
    filial_id = request.args.get('filial_id', type=int)

    if filial_id and not any(f.id == filial_id for f in filiais):
        filial_id = None

    return render_template('dashboard.html',
                           filiais=filiais,
                           filial_id=filial_id,
                           usuario=current_user)


# ============================================================
# API de estatísticas
# ============================================================
@bp.route('/api/stats/<int:filial_id>')
@login_required
@limiter.limit("60 per minute")
def api_stats(filial_id):
    if current_user.tipo != 'super_admin':
        return jsonify(error='acesso_restrito'), 403

    filial = Filial.query.get_or_404(filial_id)
    periodo = request.args.get('periodo', '30d')
    agora = datetime.utcnow()
    inicio, inicio_ant, fim_ant, _ = _periodo_bounds(periodo)

    def escopo(q, inicio_local=None):
        q = q.filter(Agendamento.filial_id == filial_id)
        if inicio_local is not None:
            q = q.filter(Agendamento.data_hora >= inicio_local)
            q = q.filter(Agendamento.data_hora <= agora)
        return q

    # ---------------- KPIs (período) ----------------
    total = escopo(Agendamento.query, inicio).count()
    concluidos = escopo(Agendamento.query, inicio).filter_by(status='completed').count()
    cancelados = escopo(Agendamento.query, inicio).filter_by(status='cancelled').count()
    agendados = escopo(Agendamento.query, inicio).filter_by(status='scheduled').count()

    receita = db.session.query(func.coalesce(func.sum(Servico.preco), 0)) \
        .join(Agendamento, Agendamento.servico_id == Servico.id) \
        .filter(Agendamento.filial_id == filial_id,
                Agendamento.status == 'completed',
                *([Agendamento.data_hora >= inicio,
                   Agendamento.data_hora <= agora] if inicio else [])
        ).scalar()
    receita = _to_float(receita)

    ticket_medio = receita / concluidos if concluidos else 0.0
    taxa_conclusao = (concluidos / total * 100) if total else 0.0
    taxa_cancelamento = (cancelados / total * 100) if total else 0.0

    clientes_ativos = db.session.query(
        func.count(func.distinct(Agendamento.cliente_id))
    ).filter(
        Agendamento.filial_id == filial_id,
        *([Agendamento.data_hora >= inicio,
           Agendamento.data_hora <= agora] if inicio else [])
    ).scalar() or 0

    profissionais_ativos = db.session.query(
        func.count(func.distinct(Agendamento.profissional_id))
    ).filter(
        Agendamento.filial_id == filial_id,
        *([Agendamento.data_hora >= inicio,
           Agendamento.data_hora <= agora] if inicio else [])
    ).scalar() or 0

    servicos_cadastrados = Servico.query.filter_by(
        filial_id=filial_id, ativo=True).count()

    # ---------------- Crescimento vs período anterior ----------------
    crescimento_agend = None
    crescimento_receita = None

    if inicio and inicio_ant:
        q_atual_ag = Agendamento.query.filter(
            Agendamento.filial_id == filial_id,
            Agendamento.data_hora >= inicio,
            Agendamento.data_hora <= agora
        ).count()
        q_ant_ag = Agendamento.query.filter(
            Agendamento.filial_id == filial_id,
            Agendamento.data_hora >= inicio_ant,
            Agendamento.data_hora < inicio
        ).count()

        if q_ant_ag > 0:
            crescimento_agend = round(
                (q_atual_ag - q_ant_ag) / q_ant_ag * 100, 2)

        rec_ant = db.session.query(
            func.coalesce(func.sum(Servico.preco), 0)
        ).join(Agendamento, Agendamento.servico_id == Servico.id) \
         .filter(Agendamento.filial_id == filial_id,
                 Agendamento.status == 'completed',
                 Agendamento.data_hora >= inicio_ant,
                 Agendamento.data_hora < inicio
         ).scalar()
        rec_ant = _to_float(rec_ant)

        if rec_ant > 0:
            crescimento_receita = round(
                (receita - rec_ant) / rec_ant * 100, 2)

    # ---------------- Tendência 12 meses ----------------
    inicio_12m = _meses_atras(agora, 11)

    ag_por_mes_raw = db.session.query(
        extract('year', Agendamento.data_hora).label('ano'),
        extract('month', Agendamento.data_hora).label('mes'),
        Agendamento.status,
        func.count(Agendamento.id).label('qtd')
    ).filter(
        Agendamento.filial_id == filial_id,
        Agendamento.data_hora >= inicio_12m
    ).group_by('ano', 'mes', Agendamento.status).all()

    ag_por_mes = {}
    for r in ag_por_mes_raw:
        chave = f"{int(r.ano)}-{int(r.mes):02d}"
        ag_por_mes.setdefault(chave,
                              {'scheduled': 0, 'completed': 0, 'cancelled': 0})
        ag_por_mes[chave][r.status] = int(r.qtd)

    receita_por_mes_raw = db.session.query(
        extract('year', Agendamento.data_hora).label('ano'),
        extract('month', Agendamento.data_hora).label('mes'),
        func.sum(Servico.preco).label('total')
    ).join(Agendamento, Agendamento.servico_id == Servico.id) \
     .filter(Agendamento.filial_id == filial_id,
             Agendamento.status == 'completed',
             Agendamento.data_hora >= inicio_12m
     ).group_by('ano', 'mes').all()

    receita_por_mes = {f"{int(r.ano)}-{int(r.mes):02d}": _to_float(r.total)
                       for r in receita_por_mes_raw}

    # ---------------- Distribuição por status ----------------
    status_dist = [
        {'status': 'completed', 'label': 'Concluídos', 'qtd': concluidos},
        {'status': 'cancelled', 'label': 'Cancelados', 'qtd': cancelados},
        {'status': 'scheduled', 'label': 'Agendados', 'qtd': agendados},
    ]

    # ---------------- Top 5 serviços ----------------
    receita_expr = func.sum(
        case((Agendamento.status == 'completed', Servico.preco), else_=0)
    )
    top_servicos_q = db.session.query(
        Servico.nome,
        func.count(Agendamento.id).label('qtd'),
        func.coalesce(receita_expr, 0).label('receita')
    ).join(Agendamento, Agendamento.servico_id == Servico.id) \
     .filter(Agendamento.filial_id == filial_id,
             *([Agendamento.data_hora >= inicio,
                Agendamento.data_hora <= agora] if inicio else [])
     ).group_by(Servico.id, Servico.nome) \
      .order_by(func.count(Agendamento.id).desc()) \
      .limit(5).all()

    top_servicos = [
        {'nome': r.nome, 'qtd': int(r.qtd), 'receita': _to_float(r.receita)}
        for r in top_servicos_q
    ]

    # ---------------- Top 5 profissionais ----------------
    top_profs_q = db.session.query(
        Profissional.nome,
        Profissional.especialidade,
        func.count(Agendamento.id).label('qtd'),
        func.coalesce(receita_expr, 0).label('receita')
    ).join(Agendamento, Agendamento.profissional_id == Profissional.id) \
     .filter(Agendamento.filial_id == filial_id,
             *([Agendamento.data_hora >= inicio,
                Agendamento.data_hora <= agora] if inicio else [])
     ).group_by(Profissional.id, Profissional.nome, Profissional.especialidade) \
      .order_by(func.count(Agendamento.id).desc()) \
      .limit(5).all()

    top_profissionais = [
        {'nome': r.nome, 'especialidade': r.especialidade,
         'qtd': int(r.qtd), 'receita': _to_float(r.receita)}
        for r in top_profs_q
    ]

    # ---------------- Dia da semana ----------------
    dow_q = db.session.query(
        func.dayofweek(Agendamento.data_hora).label('dia'),
        func.count(Agendamento.id).label('qtd')
    ).filter(Agendamento.filial_id == filial_id,
             *([Agendamento.data_hora >= inicio,
                Agendamento.data_hora <= agora] if inicio else [])
    ).group_by('dia').all()

    dias_semana = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0, 6: 0, 7: 0}
    for r in dow_q:
        dias_semana[int(r.dia)] = int(r.qtd)

    # ---------------- Hora do dia ----------------
    hora_q = db.session.query(
        func.hour(Agendamento.data_hora).label('hora'),
        func.count(Agendamento.id).label('qtd')
    ).filter(Agendamento.filial_id == filial_id,
             *([Agendamento.data_hora >= inicio,
                Agendamento.data_hora <= agora] if inicio else [])
    ).group_by('hora').order_by('hora').all()

    horas = [{'hora': int(r.hora), 'qtd': int(r.qtd)} for r in hora_q]

    # ---------------- Próximos agendamentos ----------------
    proximos_q = Agendamento.query.options(
        joinedload(Agendamento.cliente),
        joinedload(Agendamento.profissional),
        joinedload(Agendamento.servico),
    ).filter(
        Agendamento.filial_id == filial_id,
        Agendamento.status == 'scheduled',
        Agendamento.data_hora >= agora
    ).order_by(Agendamento.data_hora.asc()).limit(10).all()

    proximos = [
        {
            'id': a.id,
            'data_hora': a.data_hora.strftime('%d/%m/%Y %H:%M'),
            'cliente': a.cliente.nome if a.cliente else '—',
            'profissional': a.profissional.nome if a.profissional else '—',
            'servico': a.servico.nome if a.servico else '—',
        }
        for a in proximos_q
    ]

    # ---------------- Últimos agendamentos ----------------
    ultimos_q = Agendamento.query.options(
        joinedload(Agendamento.cliente),
        joinedload(Agendamento.profissional),
        joinedload(Agendamento.servico),
    ).filter(
        Agendamento.filial_id == filial_id,
        Agendamento.data_hora < agora,
        *([Agendamento.data_hora >= inicio] if inicio else [])
    ).order_by(Agendamento.data_hora.desc()).limit(10).all()

    ultimos = [
        {
            'id': a.id,
            'data_hora': a.data_hora.strftime('%d/%m/%Y %H:%M'),
            'cliente': a.cliente.nome if a.cliente else '—',
            'profissional': a.profissional.nome if a.profissional else '—',
            'servico': a.servico.nome if a.servico else '—',
            'status': a.status,
        }
        for a in ultimos_q
    ]

    return jsonify({
        'filial': {
            'id': filial.id, 'nome': filial.nome,
            'endereco': filial.endereco, 'telefone': filial.telefone,
        },
        'periodo': periodo,
        'kpis': {
            'total_agendamentos': total,
            'concluidos': concluidos,
            'cancelados': cancelados,
            'agendados': agendados,
            'receita': receita,
            'ticket_medio': round(ticket_medio, 2),
            'taxa_conclusao': round(taxa_conclusao, 2),
            'taxa_cancelamento': round(taxa_cancelamento, 2),
            'clientes_ativos': int(clientes_ativos),
            'profissionais_ativos': int(profissionais_ativos),
            'servicos_cadastrados': servicos_cadastrados,
        },
        'crescimento': {
            'agendamentos': crescimento_agend,
            'receita': crescimento_receita,
        },
        'agendamentos_por_mes': [
            {'chave': k, **v} for k, v in sorted(ag_por_mes.items())
        ],
        'receita_por_mes': [
            {'chave': k, 'total': v} for k, v in sorted(receita_por_mes.items())
        ],
        'status_distribuicao': status_dist,
        'top_servicos': top_servicos,
        'top_profissionais': top_profissionais,
        'agendamentos_por_dia_semana': [
            {'dia': 1, 'label': 'Dom', 'qtd': dias_semana[1]},
            {'dia': 2, 'label': 'Seg', 'qtd': dias_semana[2]},
            {'dia': 3, 'label': 'Ter', 'qtd': dias_semana[3]},
            {'dia': 4, 'label': 'Qua', 'qtd': dias_semana[4]},
            {'dia': 5, 'label': 'Qui', 'qtd': dias_semana[5]},
            {'dia': 6, 'label': 'Sex', 'qtd': dias_semana[6]},
            {'dia': 7, 'label': 'Sáb', 'qtd': dias_semana[7]},
        ],
        'agendamentos_por_hora': horas,
        'proximos_agendamentos': proximos,
        'ultimos_agendamentos': ultimos,
    })


@bp.after_app_request
def rastrear(resp):
    print('ROTA:', request.method, request.path, resp.status_code, resp.headers.get('Location'))
    return resp