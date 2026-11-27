"""Contas de utentes: cadastro sem BI legível e limites de senhas (uma activa, máximo por dia, horário)."""
import hashlib
import hmac
import re
from datetime import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import fila
from .models import PerfilUtente, Senha, SenhaRemota

MAX_POR_DIA = 2
ABERTURA = time(8, 0)
FECHO = time(15, 0)


class ErroUtente(Exception):
    """Dados inválidos ou limite atingido; a mensagem pode ser mostrada ao utente."""


def normalizar_bi(valor):
    return re.sub(r"[\s\-]", "", valor or "").upper()


def bi_valido(valor):
    return re.fullmatch(r"[A-Z0-9]{10,16}", normalizar_bi(valor)) is not None


def cifrar_bi(valor):
    """Cifra o BI com uma chave secreta do servidor. Não se consegue voltar ao número original."""
    return hmac.new(settings.SECRET_KEY.encode(), normalizar_bi(valor).encode(), hashlib.sha256).hexdigest()


def criar_utente(nome, email, telefone, bi, palavra_passe):
    nome = " ".join((nome or "").split())
    email = (email or "").strip().lower()
    telefone = re.sub(r"\s", "", telefone or "")

    if len(nome) < 5 or " " not in nome:
        raise ErroUtente("Escreva o nome completo.")
    try:
        validate_email(email)
    except ValidationError:
        raise ErroUtente("O email não é válido.")
    if not re.fullmatch(r"\+?\d{9,15}", telefone):
        raise ErroUtente("O telefone não é válido.")
    if not bi_valido(bi):
        raise ErroUtente("O número do BI não é válido.")
    try:
        validate_password(palavra_passe)
    except ValidationError as erro:
        raise ErroUtente(" ".join(erro.messages))

    Utilizador = get_user_model()
    if Utilizador.objects.filter(email__iexact=email).exists() or Utilizador.objects.filter(username__iexact=email).exists():
        raise ErroUtente("Já existe uma conta com este email.")
    cifrado = cifrar_bi(bi)
    if PerfilUtente.objects.filter(bi_hash=cifrado).exists():
        raise ErroUtente("Já existe uma conta registada com este BI.")

    try:
        with transaction.atomic():
            user = Utilizador.objects.create_user(username=email, email=email, password=palavra_passe)
            return PerfilUtente.objects.create(user=user, nome=nome, telefone=telefone, bi_hash=cifrado)
    except IntegrityError:
        raise ErroUtente("Já existe uma conta com estes dados.")


def emitir_para_utente(utente, servico, agora=None):
    """Emite uma senha normal pela conta do utente, respeitando os limites."""
    agora = agora or timezone.localtime()
    if not (ABERTURA <= agora.time() <= FECHO):
        raise ErroUtente(
            f"Só é possível pedir senha entre as {ABERTURA:%H:%M} e as {FECHO:%H:%M}."
        )
    with transaction.atomic():
        PerfilUtente.objects.select_for_update().get(pk=utente.pk)  # um pedido de cada vez por conta
        hoje_utente = SenhaRemota.objects.filter(utente=utente, senha__dia=agora.date())
        activas = [Senha.Estado.ESPERA] + list(fila.ESTADOS_ABERTOS)
        if hoje_utente.filter(senha__estado__in=activas).exists():
            raise ErroUtente("Já tem uma senha activa. Aguarde o atendimento antes de pedir outra.")
        if hoje_utente.count() >= MAX_POR_DIA:
            raise ErroUtente(f"Atingiu o limite de {MAX_POR_DIA} senhas por dia.")
        senha = fila.emitir_senha(servico, Senha.Prioridade.NORMAL, utente.user)
        SenhaRemota.objects.create(senha=senha, utente=utente)
    return senha
