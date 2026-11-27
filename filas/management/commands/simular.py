"""Simulação em ambiente de teste: dias anteriores de atendimento, antes (manual) e depois (sistema).

  python manage.py simular                  gera 5 dias úteis e mostra o relatório
  python manage.py simular --so-relatorio   só mostra o relatório
  python manage.py simular --limpar         apaga os dados de simulação

Só escreve em dias anteriores a hoje e nos serviços inactivos A e D. As senhas reais não são tocadas.
"""
import random
from datetime import datetime, time, timedelta
from math import log

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from filas.estatistica import SIGLA_ANTES, SIGLA_DEPOIS, relatorio
from filas.models import Atendimento, Balcao, Senha, Servico, parametro

HORAS = list(range(8, 15))                 # chegadas das 08h às 15h
PESOS = [1.0, 1.4, 1.5, 1.2, 0.9, 1.0, 0.7]  # mais afluência a meio da manhã


def _servico(sigla, nome):
    servico, _ = Servico.objects.get_or_create(
        sigla=sigla, defaults={"nome": nome, "descricao": "Dados de simulação", "activo": False}
    )
    return servico


def _dias_uteis(n):
    dia, dias = timezone.localdate(), []
    while len(dias) < n:
        dia -= timedelta(days=1)
        if dia.weekday() < 5:
            dias.append(dia)
    return dias[::-1]


def _chegadas(rng, n, prop_prio):
    chegadas = []
    for _ in range(n):
        hora = rng.choices(HORAS, weights=PESOS)[0]
        chegadas.append({"t": (hora - 8) * 60 + rng.random() * 60, "prio": rng.random() < prop_prio})
    chegadas.sort(key=lambda c: c["t"])
    return chegadas


def _duracao(rng, medio):
    sigma = 0.5
    return rng.lognormvariate(log(medio) - sigma ** 2 / 2, sigma)


def _antes(chegadas, postos, medio, rng):
    """Cada utente escolhe uma fila de um posto; atendimento por ordem de chegada, sem prioridade."""
    livres = [0.0] * postos
    saida = []
    for ch in chegadas:
        k = rng.randrange(postos)
        inicio = max(ch["t"], livres[k])
        fim = inicio + _duracao(rng, medio)
        livres[k] = fim
        saida.append({**ch, "prio": False, "posto": k, "chamada": inicio,
                      "inicio": inicio, "fim": fim, "ausente": False})
    return saida


def _depois(chegadas, postos, medio, alternancia, p_ausente, rng):
    """Fila única: prioritários primeiro, com uma senha normal a cada N prioritárias."""
    livres = [0.0] * postos
    fila, saida = [], []
    i, agora, seguidas = 0, 0.0, 0
    while i < len(chegadas) or fila:
        k = min(range(postos), key=livres.__getitem__)
        agora = max(agora, livres[k])
        if not fila and chegadas[i]["t"] > agora:
            agora = chegadas[i]["t"]
        while i < len(chegadas) and chegadas[i]["t"] <= agora:
            fila.append(chegadas[i])
            i += 1
        prioritarias = [s for s in fila if s["prio"]]
        normais = [s for s in fila if not s["prio"]]
        if prioritarias and normais:
            escolhido = normais[0] if seguidas >= alternancia else prioritarias[0]
        else:
            escolhido = (prioritarias or normais)[0]
        fila.remove(escolhido)
        seguidas = seguidas + 1 if escolhido["prio"] else 0

        if rng.random() < p_ausente:
            livres[k] = agora + 1.5
            saida.append({**escolhido, "posto": k, "chamada": agora,
                          "inicio": None, "fim": None, "ausente": True})
            continue
        inicio = agora + rng.uniform(0.5, 2.0)
        fim = inicio + _duracao(rng, medio)
        livres[k] = fim
        saida.append({**escolhido, "posto": k, "chamada": agora,
                      "inicio": inicio, "fim": fim, "ausente": False})
    return saida


def _gravar(servico, dia, itens, balcoes, rng):
    itens = sorted(itens, key=lambda it: it["t"])
    base = timezone.make_aware(datetime.combine(dia, time(8, 0)))

    def em(minutos):
        return None if minutos is None else base + timedelta(minutes=minutos)

    especiais = [v for v in Senha.Prioridade.values if v != Senha.Prioridade.NORMAL]
    senhas = [
        Senha(
            servico=servico, dia=dia, numero=n,
            prioridade=rng.choice(especiais) if it["prio"] else Senha.Prioridade.NORMAL,
            estado=Senha.Estado.AUSENTE if it["ausente"] else Senha.Estado.CONCLUIDA,
        )
        for n, it in enumerate(itens, 1)
    ]
    Senha.objects.bulk_create(senhas)
    for s, it in zip(senhas, itens):
        s.criada_em = em(it["t"])
    Senha.objects.bulk_update(senhas, ["criada_em"])

    atendimentos = [
        Atendimento(
            senha=s, balcao=balcoes[it["posto"] % len(balcoes)], chamadas=1,
            chamada_em=em(it["chamada"]), inicio_em=em(it["inicio"]), fim_em=em(it["fim"]),
        )
        for s, it in zip(senhas, itens)
    ]
    Atendimento.objects.bulk_create(atendimentos)
    Atendimento.objects.bulk_update(atendimentos, ["chamada_em", "inicio_em", "fim_em"])


class Command(BaseCommand):
    help = "Gera dados de simulação (antes e depois) e mostra a comparação das hipóteses."

    def add_arguments(self, parser):
        parser.add_argument("--dias", type=int, default=5)
        parser.add_argument("--utentes", type=int, default=150, help="utentes por dia")
        parser.add_argument("--balcoes", type=int, default=8, help="postos de atendimento simulados")
        parser.add_argument("--medio", type=float, default=20, help="duração média do atendimento (min)")
        parser.add_argument("--prioritarios", type=float, default=0.15)
        parser.add_argument("--ausentes", type=float, default=0.04)
        parser.add_argument("--semente", type=int, default=2026)
        parser.add_argument("--so-relatorio", action="store_true")
        parser.add_argument("--limpar", action="store_true")

    def handle(self, *args, **o):
        if o["limpar"]:
            siglas = [SIGLA_ANTES, SIGLA_DEPOIS]
            Atendimento.objects.filter(senha__servico__sigla__in=siglas).delete()
            Senha.objects.filter(servico__sigla__in=siglas).delete()
            self.stdout.write("Dados de simulação apagados.")
            return
        if not o["so_relatorio"]:
            self.gerar(o)
        for linha in relatorio(o["balcoes"]):
            self.stdout.write(linha)

    def gerar(self, o):
        balcoes = list(Balcao.objects.filter(activo=True).order_by("numero"))
        if not balcoes:
            raise CommandError("Não há balcões activos. Corre primeiro: preparar_base")
        rng = random.Random(o["semente"])
        antes = _servico(SIGLA_ANTES, "Simulação - antes (manual)")
        depois = _servico(SIGLA_DEPOIS, "Simulação - depois (sistema)")
        alternancia = parametro("alternancia")
        with transaction.atomic():
            for dia in _dias_uteis(o["dias"]):
                Atendimento.objects.filter(senha__servico__in=[antes, depois], senha__dia=dia).delete()
                Senha.objects.filter(servico__in=[antes, depois], dia=dia).delete()
                n = round(o["utentes"] * rng.uniform(0.9, 1.1))
                chegadas = _chegadas(rng, n, o["prioritarios"])
                _gravar(antes, dia, _antes(chegadas, o["balcoes"], o["medio"], rng), balcoes, rng)
                _gravar(depois, dia,
                        _depois(chegadas, o["balcoes"], o["medio"], alternancia, o["ausentes"], rng),
                        balcoes, rng)
        self.stdout.write(f"Gerados {o['dias']} dias úteis de simulação.")
