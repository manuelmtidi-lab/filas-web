from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import confirmacao, fila, limites, relatorio, utentes
from .estatistica import SIGLA_ANTES
from .models import (
    PARAMETROS_PADRAO,
    TIPOS_DOCUMENTO,
    Atendimento,
    Balcao,
    Parametro,
    PedidoPrioridade,
    PerfilUtente,
    Senha,
    SenhaRemota,
    Servico,
    parametro,
    registar,
)
from .perfis import ATENDER, GERIR, SUPERVISIONAR, exigir
from .perfis import perfil as perfil_de


def inicio(request):
    if not request.user.is_authenticated:
        return pagina_inicial(request)
    return _inicio_autenticado(request)


@login_required
def _inicio_autenticado(request):
    if hasattr(request.user, "perfil_utente"):
        return redirect("utente")
    if perfil_de(request) == "nenhum":
        raise PermissionDenied
    agora = timezone.now()
    hoje = timezone.localdate()
    senhas = Senha.objects.filter(dia=hoje)

    abertos = {
        a.balcao_id: a
        for a in Atendimento.objects.filter(senha__dia=hoje, senha__estado__in=fila.ESTADOS_ABERTOS)
        .select_related("senha", "senha__servico")
    }
    balcoes = [{"balcao": b, "atendimento": abertos.get(b.pk)} for b in Balcao.objects.filter(activo=True)]

    em_espera = list(senhas.filter(estado=Senha.Estado.ESPERA).select_related("servico"))
    em_espera.sort(key=lambda s: (not s.prioritaria, s.criada_em))
    for s in em_espera:
        s.espera_min = int((agora - s.criada_em).total_seconds() // 60)

    esperas = [
        a.espera_minutos
        for a in Atendimento.objects.filter(senha__dia=hoje, inicio_em__isnull=False).select_related("senha")
    ]

    contexto = {
        "hoje": hoje,
        "balcoes": balcoes,
        "total": senhas.count(),
        "em_espera": len(em_espera),
        "concluidas": senhas.filter(estado=Senha.Estado.CONCLUIDA).count(),
        "ausentes": senhas.filter(estado=Senha.Estado.AUSENTE).count(),
        "espera_media": round(sum(esperas) / len(esperas)) if esperas else None,
        "proximas": em_espera[:8],
        "resto": max(len(em_espera) - 8, 0),
    }
    return render(request, "inicio.html", contexto)


# ---------- Terminal do utente (público, sem dados pessoais) ----------

def emitir(request):
    servicos = Servico.objects.filter(activo=True)
    contexto = {"servicos": servicos, "prioridades": Senha.Prioridade.choices}
    if request.method == "POST":
        try:
            servico = servicos.get(pk=int(request.POST.get("servico", "")))
        except (ValueError, Servico.DoesNotExist):
            raise Http404("Serviço inválido.")
        prioridade = request.POST.get("prioridade", Senha.Prioridade.NORMAL)
        if prioridade not in Senha.Prioridade.values:
            prioridade = Senha.Prioridade.NORMAL
        if limites.excedeu_limite_terminal(request):
            contexto["erro"] = "Foram pedidas muitas senhas deste terminal. Aguarde uns minutos ou dirija-se ao balcão."
            return render(request, "emitir.html", contexto, status=429)
        senha = fila.emitir_senha(
            servico, prioridade, request.user, confirmada=prioridade == Senha.Prioridade.NORMAL
        )
        return redirect("senha", pk=senha.pk)
    return render(request, "emitir.html", contexto)


def senha_detalhe(request, pk):
    senha = get_object_or_404(Senha.objects.select_related("servico"), pk=pk)
    contexto = {
        "senha": senha,
        "a_frente": fila.pessoas_a_frente(senha),
        "estimativa": fila.estimar_espera(senha),
    }
    return render(request, "senha.html", contexto)


# ---------- Painel de chamada (público, para a TV da sala de espera) ----------


def painel(request):
    return render(request, "painel.html")


def painel_dados(request):
    hoje = timezone.localdate()
    atendimentos = (
        Atendimento.objects.filter(senha__dia=hoje)
        .select_related("senha", "senha__servico", "balcao")
        .order_by("-chamada_em")
    )
    ultimo = atendimentos.first()
    chamada = None
    if ultimo:
        chamada = {
            "chave": f"{ultimo.pk}-{ultimo.chamadas}",
            "codigo": ultimo.senha.codigo,
            "balcao": ultimo.balcao.numero,
            "servico": ultimo.senha.servico.nome,
            "prioritaria": ultimo.senha.prioritaria,
        }

    abertos = {
        a.balcao_id: a
        for a in atendimentos.filter(senha__estado__in=fila.ESTADOS_ABERTOS)
    }
    balcoes = []
    for b in Balcao.objects.filter(activo=True):
        a = abertos.get(b.pk)
        balcoes.append({
            "numero": b.numero,
            "codigo": a.senha.codigo if a else None,
            "estado": a.senha.estado if a else "livre",
        })

    recentes = [
        {"codigo": a.senha.codigo, "balcao": a.balcao.numero}
        for a in atendimentos[1:7]
    ]
    em_espera = Senha.objects.filter(dia=hoje, estado=Senha.Estado.ESPERA).count()
    return JsonResponse({
        "chamada": chamada,
        "balcoes": balcoes,
        "recentes": recentes,
        "em_espera": em_espera,
        "hora": timezone.localtime().strftime("%H:%M"),
    })


# ---------- Terminal do funcionário (com login) ----------


def _atendimento_aberto(balcao):
    return (
        Atendimento.objects.filter(
            balcao=balcao, senha__dia=timezone.localdate(), senha__estado__in=fila.ESTADOS_ABERTOS
        )
        .select_related("senha", "senha__servico")
        .first()
    )


@exigir(*ATENDER)
def balcoes_escolha(request):
    return render(request, "balcoes.html", {"balcoes": Balcao.objects.filter(activo=True)})


@exigir(*ATENDER)
def balcao_terminal(request, numero):
    balcao = get_object_or_404(Balcao, numero=numero, activo=True)
    hoje = timezone.localdate()
    contexto = {
        "balcao": balcao,
        "atendimento": _atendimento_aberto(balcao),
        "em_espera": Senha.objects.filter(dia=hoje, estado=Senha.Estado.ESPERA).count(),
        "atendidos": Atendimento.objects.filter(
            balcao=balcao, senha__dia=hoje, senha__estado=Senha.Estado.CONCLUIDA
        ).count(),
    }
    return render(request, "balcao.html", contexto)


@exigir(*ATENDER)
@require_POST
def balcao_accao(request, numero):
    balcao = get_object_or_404(Balcao, numero=numero, activo=True)
    accao = request.POST.get("accao", "")
    try:
        if accao == "chamar":
            if fila.chamar_para_balcao(balcao, request.user) is None:
                messages.info(request, "Não há senhas em espera.")
        else:
            atendimento = _atendimento_aberto(balcao)
            if atendimento is None:
                raise fila.ErroFila("Não há nenhuma senha neste balcão.")
            funcoes = {
                "repetir": fila.repetir_chamada,
                "iniciar": fila.iniciar_atendimento,
                "ausente": fila.marcar_ausente,
                "concluir": fila.concluir,
                "confirmar_prioridade": lambda a, u: fila.confirmar_prioridade(a, u, True),
                "reclassificar": lambda a, u: fila.confirmar_prioridade(a, u, False),
            }
            if accao not in funcoes:
                raise fila.ErroFila("Acção inválida.")
            funcoes[accao](atendimento, request.user)
    except fila.ErroFila as erro:
        messages.error(request, str(erro))
    return redirect("balcao", numero=balcao.numero)


# ---------- Painel do supervisor (com login) ----------


def _media(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores), 1) if valores else None


@exigir(*SUPERVISIONAR)
def supervisor(request):
    return render(request, "supervisor.html", {"fora_de_horario": bool(parametro("fora_de_horario"))})


@exigir(*SUPERVISIONAR)
def supervisor_dados(request):
    hoje = timezone.localdate()
    inicio_semana = hoje - timedelta(days=6)

    # Afluência por hora (hoje)
    por_hora = [0] * 24
    for criada in Senha.objects.filter(dia=hoje).values_list("criada_em", flat=True):
        por_hora[timezone.localtime(criada).hour] += 1

    # Atendimentos dos últimos 7 dias com espera medida
    atendimentos = list(
        Atendimento.objects.filter(senha__dia__gte=inicio_semana)
        .exclude(senha__servico__sigla=SIGLA_ANTES)
        .select_related("senha")
        .order_by("chamada_em")
    )

    # Espera média por dia
    dias, medias_dia = [], []
    for i in range(7):
        d = inicio_semana + timedelta(days=i)
        dias.append(d.strftime("%d/%m"))
        medias_dia.append(_media(a.espera_minutos for a in atendimentos if a.senha.dia == d))

    # Prioritários contra normais (H2)
    prioritarios = _media(a.espera_minutos for a in atendimentos if a.senha.prioritaria)
    normais = _media(a.espera_minutos for a in atendimentos if not a.senha.prioritaria)

    # Estimativa da média móvel contra espera real (H3): para cada atendimento concluído,
    # a média das durações dos N anteriores (N = parâmetro) multiplicada pelas pessoas à frente
    # não é reconstituível sem guardar a estimativa, por isso usa-se a espera real das últimas senhas.
    ultimas = [a for a in atendimentos if a.espera_minutos is not None][-20:]
    reais = [round(a.espera_minutos, 1) for a in ultimas]
    codigos = [a.senha.codigo for a in ultimas]

    senhas_hoje = Senha.objects.filter(dia=hoje)
    resumo = {
        "emitidas_hoje": senhas_hoje.count(),
        "concluidas_hoje": senhas_hoje.filter(estado=Senha.Estado.CONCLUIDA).count(),
        "ausentes_hoje": senhas_hoje.filter(estado=Senha.Estado.AUSENTE).count(),
        "espera_media_hoje": _media(a.espera_minutos for a in atendimentos if a.senha.dia == hoje),
        "duracao_media": round(fila.media_movel_duracao(Servico.objects.filter(activo=True).first()), 1)
        if Servico.objects.filter(activo=True).exists() else None,
        "pico_hora": por_hora.index(max(por_hora)) if max(por_hora) else None,
    }

    return JsonResponse({
        "resumo": resumo,
        "afluencia": {"horas": [f"{h:02d}h" for h in range(24)], "valores": por_hora},
        "semana": {"dias": dias, "medias": medias_dia},
        "prioridade": {"prioritarios": prioritarios, "normais": normais},
        "recentes": {"codigos": codigos, "reais": reais},
    })


# ---------- Painel de chamada (público, para o ecrã da sala de espera) ----------


def _contexto_painel():
    hoje = timezone.localdate()
    atendimentos = Atendimento.objects.filter(senha__dia=hoje).select_related("senha", "senha__servico", "balcao")
    abertos = {a.balcao_id: a for a in atendimentos.filter(senha__estado__in=fila.ESTADOS_ABERTOS)}
    balcoes = [{"balcao": b, "atendimento": abertos.get(b.pk)} for b in Balcao.objects.filter(activo=True)]
    chamadas = [a for a in abertos.values() if a.senha.estado == Senha.Estado.CHAMADA]
    destaque = max(chamadas, key=lambda a: a.chamada_em) if chamadas else None
    em_espera = Senha.objects.filter(dia=hoje, estado=Senha.Estado.ESPERA).count()
    servico = Servico.objects.filter(activo=True).first()
    estimativa = None
    if servico:
        estimativa = round(em_espera * fila.media_movel_duracao(servico) / max(len(balcoes), 1))
    return {
        "balcoes": balcoes,
        "destaque": destaque,
        "ultimas": list(atendimentos.order_by("-chamada_em")[:6]),
        "em_espera": em_espera,
        "estimativa": estimativa,
    }


@never_cache
def painel_chamada(request):
    return render(request, "chamada.html", _contexto_painel())


@never_cache
def painel_chamada_dados(request):
    return render(request, "chamada_parcial.html", _contexto_painel())


# ---------- Conta de utente (registo público; área só para utentes) ----------


def utente_registo(request):
    if request.user.is_authenticated:
        return redirect("inicio")
    valores, erro = {}, None
    if request.method == "POST":
        valores = {c: request.POST.get(c, "") for c in ("nome", "email", "telefone", "bi", "tipo_documento")}
        try:
            if request.POST.get("password1", "") != request.POST.get("password2", ""):
                raise utentes.ErroUtente("As palavras-passe não coincidem.")
            novo = utentes.criar_utente(
                valores["nome"], valores["email"], valores["telefone"], valores["bi"],
                request.POST.get("password1", ""),
                tipo_documento=valores["tipo_documento"] or "bi",
            )
        except utentes.ErroUtente as e:
            erro = str(e)
        else:
            login(request, novo.user, backend=settings.AUTHENTICATION_BACKENDS[0])
            if not _enviar_confirmacao(request, novo):
                messages.warning(
                    request, "Não foi possível enviar o email de confirmação. Use «Enviar outra vez» na sua área."
                )
            request.session["confirmacao_enviada"] = timezone.now().timestamp()
            return redirect("utente")
    return render(request, "utente_registo.html", {"valores": valores, "erro": erro, "tipos": TIPOS_DOCUMENTO})


def _utente(request):
    try:
        return request.user.perfil_utente
    except PerfilUtente.DoesNotExist:
        raise PermissionDenied


@login_required
def utente_area(request):
    utente = _utente(request)
    remotas = list(
        SenhaRemota.objects.filter(utente=utente, senha__dia=timezone.localdate())
        .select_related("senha", "senha__servico")
        .order_by("-criada_em")
    )
    activas = [Senha.Estado.ESPERA] + list(fila.ESTADOS_ABERTOS)
    contexto = {
        "utente": utente,
        "activa": next((r.senha for r in remotas if r.senha.estado in activas), None),
        "historico": [r.senha for r in remotas],
        "servicos": Servico.objects.filter(activo=True),
        "restantes": max(utentes.MAX_POR_DIA - len(remotas), 0),
        "abertura": utentes.ABERTURA,
        "fecho": utentes.FECHO,
        "fora_de_horario": bool(parametro("fora_de_horario")),
        "vigente": utentes.prioridade_vigente(utente),
        "pendente": utente.pedidos_prioridade.filter(estado=PedidoPrioridade.Estado.PENDENTE).first(),
        "categorias": PedidoPrioridade._meta.get_field("categoria").choices,
    }
    return render(request, "utente_area.html", contexto)


@login_required
@require_POST
def utente_pedir(request):
    utente = _utente(request)
    try:
        servico = Servico.objects.filter(activo=True).get(pk=int(request.POST.get("servico", "")))
    except (ValueError, Servico.DoesNotExist):
        raise Http404("Serviço inválido.")
    try:
        senha = utentes.emitir_para_utente(utente, servico, prioritaria=request.POST.get("prioritaria") == "1")
    except utentes.ErroUtente as erro:
        messages.error(request, str(erro))
        return redirect("utente")
    return redirect("senha", pk=senha.pk)


# ---------- Prioridade: pedido do utente e validação pelo funcionário ----------
@login_required
@require_POST
def utente_prioridade(request):
    utente = _utente(request)
    try:
        utentes.pedir_prioridade(utente, request.POST.get("categoria", ""))
        messages.success(request, "Pedido enviado. Apresente o documento num balcão para ser validado.")
    except utentes.ErroUtente as erro:
        messages.error(request, str(erro))
    return redirect("utente")


@exigir(*ATENDER)
def prioridades(request):
    pendentes = PedidoPrioridade.objects.filter(estado=PedidoPrioridade.Estado.PENDENTE).select_related("utente")
    recentes = (
        PedidoPrioridade.objects.exclude(estado=PedidoPrioridade.Estado.PENDENTE)
        .select_related("utente", "validado_por")
        .order_by("-decidido_em")[:10]
    )
    return render(request, "prioridades.html", {"pendentes": pendentes, "recentes": recentes})


@exigir(*ATENDER)
@require_POST
def prioridade_decidir(request, pk, accao):
    pedido = get_object_or_404(PedidoPrioridade, pk=pk)
    if accao not in ("validar", "recusar"):
        raise Http404("Acção inválida.")
    try:
        utentes.decidir_pedido(pedido, request.user, accao == "validar", bi=request.POST.get("bi", ""))
        messages.success(request, "Pedido validado." if accao == "validar" else "Pedido recusado.")
    except utentes.ErroUtente as erro:
        messages.error(request, str(erro))
    return redirect("prioridades")


# ---------- Modo fora de horário (só o administrador) ----------
@exigir(*GERIR)
@require_POST
def modo_fora_horario(request):
    ligar = request.POST.get("estado") == "ligar"
    Parametro.objects.update_or_create(
        chave="fora_de_horario",
        defaults={"valor": 1 if ligar else 0, "descricao": PARAMETROS_PADRAO["fora_de_horario"][1]},
    )
    registar(request.user, "modo_fora_horario", "ligado" if ligar else "desligado")
    messages.success(request, "Modo fora de horário ligado." if ligar else "Modo fora de horário desligado.")
    return redirect("supervisor")


# ---------- Relatório de prioridade (supervisor) ----------


def _periodo(request):
    try:
        dias = int(request.GET.get("dias", ""))
    except ValueError:
        return 30
    return dias if dias in relatorio.PERIODOS else 30


@exigir(*SUPERVISIONAR)
def supervisor_prioridade(request):
    dias = _periodo(request)
    contexto = {"d": relatorio.dados_prioridade(dias), "periodos": relatorio.PERIODOS, "dias": dias}
    return render(request, "supervisor_prioridade.html", contexto)


@exigir(*SUPERVISIONAR)
def supervisor_prioridade_exportar(request):
    formato = request.GET.get("formato", "pdf")
    if formato not in ("pdf", "csv"):
        raise Http404("Formato inválido.")
    dias = _periodo(request)
    dados = relatorio.dados_prioridade(dias)
    registar(request.user, "relatorio_exportado", f"prioridade, {dias} dias, {formato}")
    if formato == "csv":
        resposta = HttpResponse(relatorio.para_csv(dados), content_type="text/csv; charset=utf-8")
    else:
        nome = request.user.get_full_name() or request.user.get_username()
        resposta = HttpResponse(relatorio.para_pdf(dados, nome), content_type="application/pdf")
    resposta["Content-Disposition"] = f'attachment; filename="relatorio-prioridade-{timezone.localdate():%Y%m%d}.{formato}"'
    return resposta


# ---------- Confirmação do email do utente ----------


def _enviar_confirmacao(request, utente):
    caminho = reverse("utente_confirmar", args=[confirmacao.gerar_token(utente)])
    link = (settings.SITE_URL.rstrip("/") + caminho) if settings.SITE_URL else request.build_absolute_uri(caminho)
    return confirmacao.enviar(utente, link)


def utente_confirmar(request, token):
    utente = confirmacao.ler_token(token)
    if utente is None:
        messages.error(request, "O link é inválido ou expirou. Entre na sua conta e peça um novo.")
    else:
        if not utente.email_confirmado:
            confirmacao.confirmar(utente)
        messages.success(request, "Email confirmado. Já pode pedir senha.")
    return redirect("utente")


@login_required
@require_POST
def utente_reenviar_confirmacao(request):
    utente = _utente(request)
    if utente.email_confirmado:
        messages.info(request, "O seu email já está confirmado.")
        return redirect("utente")
    agora = timezone.now().timestamp()
    if agora - request.session.get("confirmacao_enviada", 0) < 60:
        messages.error(request, "Aguarde um minuto antes de pedir outro email.")
        return redirect("utente")
    request.session["confirmacao_enviada"] = agora
    if _enviar_confirmacao(request, utente):
        messages.success(request, "Enviámos outro email de confirmação.")
    else:
        messages.error(request, "Não foi possível enviar o email. Tente mais tarde.")
    return redirect("utente")


# ---------- Página inicial pública (como usar o sistema e contactos) ----------
def _qr_de_entrada(request):
    """QR que abre a página de entrada. Usa o SITE_URL (rede local) se estiver definido."""
    try:
        import segno
    except ImportError:  # a imagem Docker ainda não foi reconstruída com o segno
        return None, ""
    from django.utils.safestring import mark_safe

    caminho = reverse("account_login")
    endereco = (settings.SITE_URL.rstrip("/") + caminho) if settings.SITE_URL else request.build_absolute_uri(caminho)
    svg = segno.make(endereco, error="m").svg_inline(
        scale=1, border=2, dark="#000000", light="#ffffff", omitsize=True
    )
    return mark_safe(svg), endereco


def pagina_inicial(request):
    qr_svg, qr_endereco = _qr_de_entrada(request)
    return render(request, "pagina_inicial.html", {
        "qr_svg": qr_svg,
        "qr_endereco": qr_endereco,
        "qr_aviso": bool(qr_svg) and settings.DEBUG and ("localhost" in qr_endereco or "127.0.0.1" in qr_endereco),
        "abertura": utentes.ABERTURA,
        "fecho": utentes.FECHO,
        "contacto_email": settings.CONTACTO_EMAIL,
        "contacto_telefone": settings.CONTACTO_TELEFONE,
        "contacto_horario": settings.CONTACTO_HORARIO,
    })
