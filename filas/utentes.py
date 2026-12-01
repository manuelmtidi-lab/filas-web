"""Contas de utentes: cadastro sem BI legível e limites de senhas (uma activa, máximo por dia, horário)."""
import hashlib
import hmac
import re
from datetime import time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import avisos, fila
from .models import TIPOS_DOCUMENTO, PedidoPrioridade, PerfilUtente, Senha, SenhaRemota, parametro, registar

MAX_POR_DIA = 2
ABERTURA = time(8, 0)
FECHO = time(15, 0)


def dentro_do_horario(agora):
    """Verdadeiro dentro do horário, ou sempre que o administrador ligar o modo fora de horário."""
    if parametro("fora_de_horario"):
        return True
    return ABERTURA <= agora.time() <= FECHO


class ErroUtente(Exception):
    """Dados inválidos ou limite atingido; a mensagem pode ser mostrada ao utente."""


def normalizar_bi(valor):
    return re.sub(r"[\s\-]", "", valor or "").upper()


def bi_valido(valor):
    return re.fullmatch(r"[A-Z0-9]{10,16}", normalizar_bi(valor)) is not None


def cifrar_bi(valor):
    """Calcula o HMAC-SHA256 do BI com a chave BI_HMAC_KEY. Não se consegue voltar ao número original."""
    return hmac.new(settings.BI_HMAC_KEY.encode(), normalizar_bi(valor).encode(), hashlib.sha256).hexdigest()


TIPOS_VALIDOS = {valor for valor, _ in TIPOS_DOCUMENTO}


def cifrar_documento(tipo, numero):
    """O BI mantém a cifra original; os outros documentos incluem o tipo, para não colidirem com um BI."""
    if tipo == "bi":
        return cifrar_bi(numero)
    texto = f"{tipo}:{normalizar_bi(numero)}"
    return hmac.new(settings.BI_HMAC_KEY.encode(), texto.encode(), hashlib.sha256).hexdigest()


def documento_valido(tipo, numero):
    if tipo == "bi":
        return bi_valido(numero)
    return tipo in TIPOS_VALIDOS and re.fullmatch(r"[A-Z0-9/]{5,25}", normalizar_bi(numero)) is not None


def criar_utente(nome, email, telefone, bi, palavra_passe, tipo_documento="bi", confirmado=False):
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
    if tipo_documento not in TIPOS_VALIDOS:
        raise ErroUtente("Escolha o tipo de documento.")
    if not documento_valido(tipo_documento, bi):
        raise ErroUtente(
            "O número do BI não é válido." if tipo_documento == "bi" else "O número do documento não é válido."
        )
    try:
        validate_password(palavra_passe)
    except ValidationError as erro:
        raise ErroUtente(" ".join(erro.messages))

    Utilizador = get_user_model()
    if Utilizador.objects.filter(email__iexact=email).exists() or Utilizador.objects.filter(username__iexact=email).exists():
        raise ErroUtente("Já existe uma conta com este email.")
    cifrado = cifrar_documento(tipo_documento, bi)
    if PerfilUtente.objects.filter(bi_hash=cifrado).exists():
        raise ErroUtente(
            "Já existe uma conta registada com este BI."
            if tipo_documento == "bi" else "Já existe uma conta registada com este documento."
        )

    try:
        with transaction.atomic():
            user = Utilizador.objects.create_user(username=email, email=email, password=palavra_passe)
            return PerfilUtente.objects.create(
                user=user, nome=nome, telefone=telefone, bi_hash=cifrado,
                tipo_documento=tipo_documento, email_confirmado=confirmado,
            )
    except IntegrityError:
        raise ErroUtente("Já existe uma conta com estes dados.")


def emitir_para_utente(utente, servico, prioritaria=False, agora=None):
    """Emite uma senha pela conta do utente (normal, ou prioritária se validada), respeitando os limites."""
    if not utente.email_confirmado:
        raise ErroUtente("Confirme o seu email antes de pedir senha. Enviámos-lhe uma mensagem com o link.")
    agora = agora or timezone.localtime()
    prioridade = Senha.Prioridade.NORMAL
    if prioritaria:
        vigente = prioridade_vigente(utente, agora.date())
        if vigente is None:
            raise ErroUtente("Não tem prioridade validada.")
        prioridade = vigente.categoria
    if not dentro_do_horario(agora):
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
        senha = fila.emitir_senha(servico, prioridade, utente.user)
        SenhaRemota.objects.create(senha=senha, utente=utente)
        transaction.on_commit(lambda: avisos.senha_emitida(senha.pk))
    return senha


# ---------- Prioridade: pedido do utente e validação por um funcionário ----------
VALIDADE_DIAS = 365
VALIDADE_GRAVIDA_DIAS = 270


def prioridade_vigente(utente, hoje=None):
    """O pedido validado e ainda dentro da validade, ou None."""
    hoje = hoje or timezone.localdate()
    return (
        utente.pedidos_prioridade.filter(estado=PedidoPrioridade.Estado.VALIDADO, valido_ate__gte=hoje)
        .order_by("-decidido_em")
        .first()
    )


def pedir_prioridade(utente, categoria):
    validas = [v for v, _ in PedidoPrioridade._meta.get_field("categoria").choices]
    if categoria not in validas:
        raise ErroUtente("Escolha uma categoria válida.")
    if prioridade_vigente(utente):
        raise ErroUtente("A sua prioridade já está validada.")
    try:
        with transaction.atomic():
            return PedidoPrioridade.objects.create(utente=utente, categoria=categoria)
    except IntegrityError:
        raise ErroUtente("Já tem um pedido pendente. Apresente o documento num balcão.")


def decidir_pedido(pedido, funcionario, aprovar, hoje=None, bi=None):
    """O funcionário valida ou recusa depois de ver o documento no balcão.

    Para validar, escreve o número do BI do documento: confere-se com a versão cifrada da conta.
    """
    tipo = pedido.utente.tipo_documento
    if aprovar and not (
        documento_valido(tipo, bi) and hmac.compare_digest(cifrar_documento(tipo, bi), pedido.utente.bi_hash)
    ):
        registar(funcionario, "prioridade_bi_recusado", f"pedido {pedido.pk}")
        raise ErroUtente("O número do documento não corresponde à conta deste utente.")
    with transaction.atomic():
        pedido = PedidoPrioridade.objects.select_for_update().get(pk=pedido.pk)
        if pedido.estado != PedidoPrioridade.Estado.PENDENTE:
            raise ErroUtente("Este pedido já foi decidido.")
        pedido.estado = PedidoPrioridade.Estado.VALIDADO if aprovar else PedidoPrioridade.Estado.RECUSADO
        pedido.validado_por = funcionario
        pedido.decidido_em = timezone.now()
        if aprovar:
            dias = VALIDADE_GRAVIDA_DIAS if pedido.categoria == Senha.Prioridade.GRAVIDA else VALIDADE_DIAS
            pedido.valido_ate = (hoje or timezone.localdate()) + timedelta(days=dias)
        pedido.save()
    registar(funcionario, "prioridade_validada" if aprovar else "prioridade_recusada", f"pedido {pedido.pk}")
    return pedido
