"""Avisos por email aos utentes com conta. Uma falha no envio nunca interrompe o atendimento."""
import logging

from django.core.mail import send_mail
from django.utils import timezone

from .models import Atendimento, AvisoEmail, Senha, SenhaRemota, parametro

log = logging.getLogger(__name__)

RODAPE = "\n\nEsta mensagem é automática. Por favor, não responda."


def _remota(senha_id):
    return (
        SenhaRemota.objects.select_related("senha", "senha__servico", "utente", "utente__user")
        .filter(senha_id=senha_id)
        .first()
    )


def _enviar(remota, tipo, assunto, corpo):
    """Envia uma só vez por senha e tipo. Devolve True se foi enviado agora."""
    aviso, criado = AvisoEmail.objects.get_or_create(
        senha=remota.senha, tipo=tipo, defaults={"estado": AvisoEmail.Estado.FALHOU}
    )
    if not criado:
        return False
    try:
        endereco = remota.utente.user.email
        if not endereco:
            raise ValueError("a conta não tem email")
        send_mail(assunto, corpo + RODAPE, None, [endereco], fail_silently=False)
        aviso.estado = AvisoEmail.Estado.ENVIADO
    except Exception:
        log.exception("Falha ao enviar o aviso %s da senha %s", tipo, remota.senha)
    aviso.save(update_fields=["estado"])
    return aviso.estado == AvisoEmail.Estado.ENVIADO


def _primeiro_nome(remota):
    return remota.utente.nome.split()[0]


def senha_emitida(senha_id):
    from . import fila

    remota = _remota(senha_id)
    if remota is None:
        return False
    senha = remota.senha
    espera = fila.estimar_espera(senha)
    corpo = (
        f"Olá, {_primeiro_nome(remota)}.\n\n"
        f"A sua senha {senha.codigo} ({senha.servico.nome}) foi emitida.\n"
        f"Pessoas à sua frente: {fila.pessoas_a_frente(senha)}. Espera estimada: cerca de {espera} minutos.\n"
        "Enviaremos outro aviso quando estiver perto de ser chamado(a)."
    )
    return _enviar(remota, AvisoEmail.Tipo.EMITIDA, f"Senha {senha.codigo} emitida", corpo)


def apos_chamada(atendimento_id):
    """Avisa quem foi chamado e quem está perto de ser chamado."""
    atendimento = Atendimento.objects.select_related("senha", "senha__servico", "balcao").get(pk=atendimento_id)
    senha = atendimento.senha
    remota = _remota(senha.pk)
    if remota is not None:
        corpo = (
            f"Olá, {_primeiro_nome(remota)}.\n\n"
            f"A sua senha {senha.codigo} está a ser chamada no {atendimento.balcao}. "
            "Dirija-se ao balcão."
        )
        _enviar(remota, AvisoEmail.Tipo.CHAMADA, f"Senha {senha.codigo}: dirija-se ao {atendimento.balcao}", corpo)
    avisar_proximos(senha.servico)


def avisar_proximos(servico):
    from . import fila

    limite = parametro("aviso_a_frente")
    pendentes = (
        SenhaRemota.objects.select_related("senha", "senha__servico", "utente", "utente__user")
        .filter(senha__servico=servico, senha__dia=timezone.localdate(), senha__estado=Senha.Estado.ESPERA)
        .exclude(senha__avisos__tipo=AvisoEmail.Tipo.PROXIMA)
    )
    for remota in pendentes:
        a_frente = fila.pessoas_a_frente(remota.senha)
        if a_frente > limite:
            continue
        quem = "É o(a) próximo(a) a ser chamado(a)." if a_frente == 0 else f"Faltam {a_frente} pessoas à sua frente."
        corpo = (
            f"Olá, {_primeiro_nome(remota)}.\n\n"
            f"{quem} Senha {remota.senha.codigo} ({servico.nome}).\n"
            "Esteja perto do balcão e atento(a) ao painel de chamada."
        )
        assunto = (
            f"Senha {remota.senha.codigo}: é a próxima"
            if a_frente == 0 else f"Senha {remota.senha.codigo}: faltam {a_frente} pessoas"
        )
        _enviar(remota, AvisoEmail.Tipo.PROXIMA, assunto, corpo)
