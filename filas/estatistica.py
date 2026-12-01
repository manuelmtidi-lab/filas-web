"""Comparação antes/depois e validação das hipóteses H1, H2 e H3, a partir dos dados gravados."""
from filas.models import Atendimento, Senha, Servico, parametro

SIGLA_ANTES = "A"
SIGLA_DEPOIS = "D"


def _espera(a):
    """Chegada até ao início do atendimento (a mesma definição do modelo e do painel do supervisor)."""
    return (a.inicio_em - a.senha.criada_em).total_seconds() / 60


def _carregar(sigla):
    return list(
        Atendimento.objects.filter(senha__servico__sigla=sigla)
        .select_related("senha")
        .order_by("chamada_em")
    )


def _media(valores):
    valores = list(valores)
    return sum(valores) / len(valores) if valores else None


def estimativas(depois, balcoes, janela, inicial):
    """Para cada senha, a estimativa que o sistema daria ao ser emitida, contra a espera real."""
    concluidos = sorted(
        (a.fim_em, (a.fim_em - a.inicio_em).total_seconds() / 60)
        for a in depois if a.inicio_em and a.fim_em
    )
    por_dia = {}
    for a in depois:
        por_dia.setdefault(a.senha.dia, []).append(a)

    pares = []
    for lista in por_dia.values():
        for a in lista:
            if not a.inicio_em:
                continue
            t = a.senha.criada_em
            na_fila = [o for o in lista if o.senha.criada_em < t < o.chamada_em]
            if a.senha.prioridade != Senha.Prioridade.NORMAL:
                na_fila = [o for o in na_fila if o.senha.prioridade != Senha.Prioridade.NORMAL]
            duracoes = [d for fim, d in concluidos if fim <= t][-janela:]
            media = sum(duracoes) / len(duracoes) if duracoes else float(inicial)
            pares.append((round(len(na_fila) * media / balcoes), _espera(a)))
    return pares


def relatorio(balcoes=8):
    antes = [a for a in _carregar(SIGLA_ANTES) if a.inicio_em]
    depois = [a for a in _carregar(SIGLA_DEPOIS)]
    if not antes or not depois:
        return ["Ainda não há dados de simulação. Corre: python manage.py simular"]

    atendidos = [a for a in depois if a.inicio_em]
    ma = _media(_espera(a) for a in antes)
    md = _media(_espera(a) for a in atendidos)
    reducao = (ma - md) / ma * 100 if ma else 0

    pri = [_espera(a) for a in atendidos if a.senha.prioridade != Senha.Prioridade.NORMAL]
    nor = [_espera(a) for a in atendidos if a.senha.prioridade == Senha.Prioridade.NORMAL]
    mp, mn = _media(pri), _media(nor)

    servico = Servico.objects.get(sigla=SIGLA_DEPOIS)
    pares = estimativas(depois, balcoes, parametro("janela_media_movel"), servico.tempo_medio_inicial)
    erros = [abs(est - real) for est, real in pares]
    erro_medio = _media(erros)
    dentro = sum(1 for e in erros if e <= 15) / len(erros) * 100 if erros else 0

    def veredicto(ok):
        return "CONFIRMADA" if ok else "NÃO CONFIRMADA"

    linhas = [
        "",
        "COMPARAÇÃO ANTES / DEPOIS (ambiente de teste)",
        "Espera = da chegada ao início do atendimento.",
        f"Antes  (processo manual): {len(antes)} senhas, espera média {ma:.1f} min",
        f"Depois (com o sistema):   {len(atendidos)} atendidas, espera média {md:.1f} min",
        "",
        f"H1  Redução da espera média: {reducao:.1f}% (meta: 30%)  ->  {veredicto(reducao >= 30)}",
    ]
    if mp is not None and mn is not None:
        linhas.append(
            f"H2  Prioritários {mp:.1f} min contra normais {mn:.1f} min  ->  {veredicto(mp < mn)}"
        )
    linhas.append(
        f"H3  Estimativa por média móvel: erro médio {erro_medio:.1f} min, "
        f"{dentro:.0f}% das senhas com erro até 15 min  ->  {veredicto(erro_medio is not None and erro_medio <= 15)}"
    )
    return linhas
