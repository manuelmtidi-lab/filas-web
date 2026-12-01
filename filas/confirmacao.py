"""Confirmação do email: link assinado, válido por 3 dias e ligado ao endereço da conta."""
import logging

from django.core import signing
from django.core.mail import send_mail

from .models import PerfilUtente, registar

log = logging.getLogger(__name__)

SAL = "filas.confirmar-email"
VALIDADE = 3 * 24 * 3600


def gerar_token(perfil):
    return signing.dumps({"p": perfil.pk, "e": perfil.user.email}, salt=SAL)


def ler_token(token):
    """Devolve o perfil se o link for válido e o email da conta não tiver mudado; senão, None."""
    try:
        dados = signing.loads(token, salt=SAL, max_age=VALIDADE)
    except signing.BadSignature:
        return None
    return PerfilUtente.objects.select_related("user").filter(pk=dados["p"], user__email=dados["e"]).first()


def confirmar(perfil):
    perfil.email_confirmado = True
    perfil.save(update_fields=["email_confirmado"])
    registar(perfil.user, "email_confirmado", "")


def enviar(perfil, link):
    """Envia o link. Devolve False se o envio falhar (o registo não deve falhar por isso)."""
    corpo = (
        f"Olá, {perfil.nome.split()[0]}.\n\n"
        "Para confirmar o seu email e poder pedir senha, abra este link (válido por 3 dias):\n"
        f"{link}\n\n"
        "Se não criou esta conta, ignore esta mensagem.\n\n"
        "Esta mensagem é automática. Por favor, não responda."
    )
    try:
        send_mail("Confirme o seu email", corpo, None, [perfil.user.email], fail_silently=False)
    except Exception:
        log.exception("Falha ao enviar a confirmação de email da conta %s", perfil.pk)
        return False
    return True
