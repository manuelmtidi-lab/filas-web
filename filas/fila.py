"""Lógica da fila: emissão de senhas, chamada com prioridade e estimativa de espera."""
from django.db import transaction
from django.db.models import Max, Min
from django.utils import timezone

from .models import Atendimento, Balcao, Senha, Servico, parametro, registar

ESTADOS_ABERTOS = [Senha.Estado.CHAMADA, Senha.Estado.ATENDIMENTO]


class ErroFila(Exception):
    """Operação não permitida no estado actual da fila."""


def _funcionario(utilizador):
    return utilizador if getattr(utilizador, "is_authenticated", False) else None


@transaction.atomic
def emitir_senha(servico, prioridade=Senha.Prioridade.NORMAL, utilizador=None, confirmada=True):
    """Emite a próxima senha do dia (a numeração recomeça em 1 todos os dias).

    As normais têm a sequência do seu serviço (B001, B002...). As prioritárias têm uma só sequência
    por dia para todos os serviços (P001, P002...), para o código não se repetir entre serviços.
    """
    hoje = timezone.localdate()
    if prioridade != Senha.Prioridade.NORMAL:
        letra = "P"
        # Bloqueia todos os serviços, sempre pela mesma ordem (assim dois pedidos não ficam bloqueados um ao outro).
        list(Servico.objects.select_for_update().order_by("pk"))
        anteriores = Senha.objects.filter(dia=hoje, letra=letra)
    else:
        letra = servico.sigla
        Servico.objects.select_for_update().get(pk=servico.pk)  # evita números repetidos
        anteriores = Senha.objects.filter(servico=servico, dia=hoje, letra=letra)
    ultimo = anteriores.aggregate(m=Max("numero"))["m"] or 0
    senha = Senha.objects.create(
        servico=servico, dia=hoje, letra=letra, numero=ultimo + 1, prioridade=prioridade,
        prioridade_confirmada=confirmada,
    )
    registar(utilizador, "senha_emitida", senha.codigo)
    return senha


def _seguidas_prioritarias(servico, dia):
    """Quantas senhas prioritárias foram chamadas seguidas, contando das mais recentes."""
    limite = parametro("alternancia")
    recentes = (
        Atendimento.objects.filter(senha__servico=servico, senha__dia=dia)
        .select_related("senha")
        .order_by("-chamada_em")[:limite]
    )
    seguidas = 0
    for atendimento in recentes:
        if not atendimento.senha.prioritaria:
            break
        seguidas += 1
    return seguidas


def proxima_senha(servico):
    """Escolhe quem será chamado: prioritários primeiro, com uma normal a cada N prioritárias."""
    hoje = timezone.localdate()
    em_espera = Senha.objects.filter(servico=servico, dia=hoje, estado=Senha.Estado.ESPERA)
    prioritaria = em_espera.exclude(prioridade=Senha.Prioridade.NORMAL).order_by("criada_em").first()
    normal = em_espera.filter(prioridade=Senha.Prioridade.NORMAL).order_by("criada_em").first()
    if prioritaria and normal:
        if _seguidas_prioritarias(servico, hoje) >= parametro("alternancia"):
            return normal
        return prioritaria
    return prioritaria or normal


@transaction.atomic
def chamar_proximo(balcao, servico, utilizador=None):
    """Chama a próxima senha para o balcão. Devolve o Atendimento, ou None se a fila estiver vazia."""
    Servico.objects.select_for_update().get(pk=servico.pk)
    hoje = timezone.localdate()
    if Atendimento.objects.filter(balcao=balcao, senha__dia=hoje, senha__estado__in=ESTADOS_ABERTOS).exists():
        raise ErroFila("Conclua ou marque como ausente a senha actual antes de chamar a seguinte.")
    senha = proxima_senha(servico)
    if senha is None:
        return None
    senha.estado = Senha.Estado.CHAMADA
    senha.save(update_fields=["estado"])
    atendimento = Atendimento.objects.create(
        senha=senha, balcao=balcao, funcionario=_funcionario(utilizador), chamada_em=timezone.now()
    )
    registar(utilizador, "senha_chamada", f"{senha.codigo} no {balcao}")
    from . import avisos

    transaction.on_commit(lambda: avisos.apos_chamada(atendimento.pk))
    return atendimento


def chamar_para_balcao(balcao, utilizador=None):
    """Chama para o balcão a senha que espera há mais tempo, entre todos os serviços activos.

    Percorrer os serviços por ordem de nome faria o primeiro servir sempre antes dos outros, que
    podiam nunca ser chamados. Aqui o serviço da senha mais antiga em espera passa à frente.
    Devolve o Atendimento, ou None se não houver ninguém em espera.
    """
    ordem = (
        Senha.objects.filter(dia=timezone.localdate(), estado=Senha.Estado.ESPERA, servico__activo=True)
        .values("servico")
        .annotate(mais_antiga=Min("criada_em"))
        .order_by("mais_antiga")
    )
    for linha in ordem:
        atendimento = chamar_proximo(balcao, Servico.objects.get(pk=linha["servico"]), utilizador)
        if atendimento is not None:
            return atendimento
    return None


@transaction.atomic
def repetir_chamada(atendimento, utilizador=None):
    atendimento = Atendimento.objects.select_for_update().select_related("senha").get(pk=atendimento.pk)
    if atendimento.senha.estado != Senha.Estado.CHAMADA:
        raise ErroFila("Só se pode repetir a chamada de uma senha ainda não atendida.")
    atendimento.chamadas += 1
    atendimento.save(update_fields=["chamadas"])
    registar(utilizador, "chamada_repetida", atendimento.senha.codigo)
    return atendimento


@transaction.atomic
def iniciar_atendimento(atendimento, utilizador=None):
    atendimento = Atendimento.objects.select_for_update().select_related("senha").get(pk=atendimento.pk)
    if atendimento.senha.estado != Senha.Estado.CHAMADA:
        raise ErroFila("A senha não está à espera de atendimento.")
    atendimento.inicio_em = timezone.now()
    atendimento.save(update_fields=["inicio_em"])
    atendimento.senha.estado = Senha.Estado.ATENDIMENTO
    atendimento.senha.save(update_fields=["estado"])
    registar(utilizador, "atendimento_iniciado", atendimento.senha.codigo)
    return atendimento


@transaction.atomic
def marcar_ausente(atendimento, utilizador=None):
    atendimento = Atendimento.objects.select_for_update().select_related("senha").get(pk=atendimento.pk)
    if atendimento.senha.estado != Senha.Estado.CHAMADA:
        raise ErroFila("Só se pode marcar como ausente uma senha chamada e ainda não atendida.")
    atendimento.senha.estado = Senha.Estado.AUSENTE
    atendimento.senha.save(update_fields=["estado"])
    registar(utilizador, "senha_ausente", atendimento.senha.codigo)
    return atendimento


@transaction.atomic
def concluir(atendimento, utilizador=None):
    atendimento = Atendimento.objects.select_for_update().select_related("senha").get(pk=atendimento.pk)
    if atendimento.senha.estado != Senha.Estado.ATENDIMENTO:
        raise ErroFila("Só se pode concluir uma senha em atendimento.")
    atendimento.fim_em = timezone.now()
    atendimento.save(update_fields=["fim_em"])
    atendimento.senha.estado = Senha.Estado.CONCLUIDA
    atendimento.senha.save(update_fields=["estado"])
    registar(utilizador, "atendimento_concluido", atendimento.senha.codigo)
    return atendimento


@transaction.atomic
def confirmar_prioridade(atendimento, utilizador=None, manter=True):
    """No balcão, o funcionário confere o documento: mantém a prioridade ou passa a senha a normal."""
    atendimento = Atendimento.objects.select_for_update().select_related("senha").get(pk=atendimento.pk)
    senha = atendimento.senha
    if senha.estado not in ESTADOS_ABERTOS:
        raise ErroFila("A senha já não está neste balcão.")
    if senha.prioridade_confirmada:
        raise ErroFila("A prioridade desta senha já foi decidida.")
    senha.prioridade_confirmada = True
    if manter:
        senha.save(update_fields=["prioridade_confirmada"])
        registar(utilizador, "prioridade_confirmada", senha.codigo)
    else:
        senha.prioridade = Senha.Prioridade.NORMAL
        senha.save(update_fields=["prioridade", "prioridade_confirmada"])
        registar(utilizador, "prioridade_reclassificada", f"{senha.codigo} passou a normal")
    return atendimento


# ---------- Estimativa (média móvel) ----------

def media_movel_duracao(servico):
    """Média da duração dos últimos N atendimentos concluídos (N = parâmetro janela_media_movel)."""
    janela = parametro("janela_media_movel")
    pares = (
        Atendimento.objects.filter(senha__servico=servico, inicio_em__isnull=False, fim_em__isnull=False)
        .order_by("-fim_em")
        .values_list("inicio_em", "fim_em")[:janela]
    )
    duracoes = [(fim - inicio).total_seconds() / 60 for inicio, fim in pares]
    if not duracoes:
        return float(servico.tempo_medio_inicial)
    return sum(duracoes) / len(duracoes)


def pessoas_a_frente(senha):
    """Senhas em espera que serão chamadas antes desta (aproximação: ignora a alternância)."""
    em_espera = Senha.objects.filter(
        servico=senha.servico, dia=senha.dia, estado=Senha.Estado.ESPERA, criada_em__lt=senha.criada_em
    )
    if senha.prioritaria:
        em_espera = em_espera.exclude(prioridade=Senha.Prioridade.NORMAL)
    else:
        outras = Senha.objects.filter(
            servico=senha.servico, dia=senha.dia, estado=Senha.Estado.ESPERA
        ).exclude(prioridade=Senha.Prioridade.NORMAL)
        return em_espera.count() + outras.count()
    return em_espera.count()


def estimar_espera(senha):
    """Espera estimada em minutos = pessoas à frente x média móvel / balcões activos."""
    if senha.estado != Senha.Estado.ESPERA:
        return 0
    balcoes = max(Balcao.objects.filter(activo=True).count(), 1)
    media = media_movel_duracao(senha.servico)
    return round(pessoas_a_frente(senha) * media / balcoes)
