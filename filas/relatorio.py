"""Relatório de prioridade para o supervisor: agregados por categoria e por dia, sem dados pessoais."""
import csv
import io
from datetime import timedelta

from django.utils import timezone

from .estatistica import SIGLA_ANTES
from .models import Actividade, Atendimento, PedidoPrioridade, Senha

PERIODOS = (7, 30, 90)
CONTROLO = (
    ("prioridade_confirmada", "Prioridades do terminal confirmadas"),
    ("prioridade_reclassificada", "Passadas a normal no balcão"),
    ("prioridade_bi_recusado", "Validações recusadas por BI incorrecto"),
)


def _media(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores), 1) if valores else None


def dados_prioridade(dias=30):
    """Reúne os números do período. Espera = da chegada ao início do atendimento."""
    hoje = timezone.localdate()
    inicio = hoje - timedelta(days=dias - 1)
    senhas = list(Senha.objects.filter(dia__gte=inicio).exclude(servico__sigla=SIGLA_ANTES))
    esperas = {
        a.senha_id: a.espera_minutos
        for a in Atendimento.objects.filter(senha__dia__gte=inicio)
        .exclude(senha__servico__sigla=SIGLA_ANTES)
        .select_related("senha")
    }

    categorias = []
    for valor, nome in Senha.Prioridade.choices:
        grupo = [s for s in senhas if s.prioridade == valor]
        categorias.append({
            "nome": nome,
            "emitidas": len(grupo),
            "concluidas": sum(1 for s in grupo if s.estado == Senha.Estado.CONCLUIDA),
            "ausentes": sum(1 for s in grupo if s.estado == Senha.Estado.AUSENTE),
            "espera": _media(esperas.get(s.pk) for s in grupo),
        })

    prio = [s for s in senhas if s.prioritaria]
    norm = [s for s in senhas if not s.prioritaria]
    espera_prio = _media(esperas.get(s.pk) for s in prio)
    espera_norm = _media(esperas.get(s.pk) for s in norm)
    comparacao = {
        "prioritarias": len(prio),
        "normais": len(norm),
        "percentagem": round(100 * len(prio) / len(senhas), 1) if senhas else None,
        "espera_prioritarias": espera_prio,
        "espera_normais": espera_norm,
        "diferenca": round(espera_norm - espera_prio, 1)
        if espera_prio is not None and espera_norm is not None else None,
    }

    pedidos_qs = PedidoPrioridade.objects.filter(pedido_em__date__gte=inicio)
    pedidos = {"total": pedidos_qs.count()}
    for estado, _ in PedidoPrioridade.Estado.choices:
        pedidos[estado] = pedidos_qs.filter(estado=estado).count()

    controlo = [
        {"nome": nome, "total": Actividade.objects.filter(acao=acao, criado_em__date__gte=inicio).count()}
        for acao, nome in CONTROLO
    ]

    por_dia = []
    for i in range(dias):
        d = inicio + timedelta(days=i)
        do_dia = [s for s in senhas if s.dia == d]
        if not do_dia:
            continue
        p = [s for s in do_dia if s.prioritaria]
        n = [s for s in do_dia if not s.prioritaria]
        por_dia.append({
            "dia": d,
            "normais": len(n),
            "prioritarias": len(p),
            "espera_normais": _media(esperas.get(s.pk) for s in n),
            "espera_prioritarias": _media(esperas.get(s.pk) for s in p),
        })

    return {
        "dias": dias, "inicio": inicio, "fim": hoje, "total": len(senhas),
        "categorias": categorias, "comparacao": comparacao, "pedidos": pedidos,
        "controlo": controlo, "por_confirmar": sum(1 for s in prio if not s.prioridade_confirmada),
        "por_dia": por_dia,
    }


def _num(valor):
    return "" if valor is None else str(valor).replace(".", ",")


def _txt(valor, sufixo=""):
    return "–" if valor is None else f"{valor}{sufixo}".replace(".", ",")


def para_csv(d):
    """CSV com ponto e vírgula e BOM, para abrir bem no Excel."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    w.writerow(["Relatório de prioridade"])
    w.writerow(["Período", f"{d['inicio']:%d/%m/%Y} a {d['fim']:%d/%m/%Y}"])
    w.writerow(["Senhas no período", d["total"]])
    w.writerow([])
    w.writerow(["Categoria", "Emitidas", "Concluídas", "Ausentes", "Espera média (min)"])
    for c in d["categorias"]:
        w.writerow([c["nome"], c["emitidas"], c["concluidas"], c["ausentes"], _num(c["espera"])])
    w.writerow([])
    c = d["comparacao"]
    w.writerow(["Prioritárias", c["prioritarias"], "Normais", c["normais"]])
    w.writerow(["Espera prioritárias (min)", _num(c["espera_prioritarias"]), "Espera normais (min)", _num(c["espera_normais"])])
    w.writerow(["Diferença (min)", _num(c["diferenca"])])
    w.writerow([])
    w.writerow(["Pedidos de prioridade (contas)", "Total"])
    p = d["pedidos"]
    w.writerow(["Pedidos", p["total"]])
    w.writerow(["Validados", p["validado"]])
    w.writerow(["Recusados", p["recusado"]])
    w.writerow(["Pendentes", p["pendente"]])
    w.writerow([])
    w.writerow(["Controlo da prioridade", "Total"])
    for item in d["controlo"]:
        w.writerow([item["nome"], item["total"]])
    w.writerow(["Por confirmar neste momento", d["por_confirmar"]])
    w.writerow([])
    w.writerow(["Dia", "Normais", "Prioritárias", "Espera normais (min)", "Espera prioritárias (min)"])
    for linha in d["por_dia"]:
        w.writerow([
            f"{linha['dia']:%d/%m/%Y}", linha["normais"], linha["prioritarias"],
            _num(linha["espera_normais"]), _num(linha["espera_prioritarias"]),
        ])
    return "\ufeff" + buf.getvalue()


def para_pdf(d, gerado_por=""):
    """PDF A4 com as mesmas tabelas da página."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    estilos = getSampleStyleSheet()

    def tabela(linhas):
        t = Table(linhas, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#222222")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    c, p = d["comparacao"], d["pedidos"]
    historia = [
        Paragraph("Relatório de prioridade", estilos["Title"]),
        Paragraph(
            f"Período: {d['inicio']:%d/%m/%Y} a {d['fim']:%d/%m/%Y} ({d['dias']} dias). "
            f"Senhas no período: {d['total']}.", estilos["Normal"]),
        Spacer(1, 12),
        Paragraph("1. Senhas por categoria", estilos["Heading3"]),
        tabela([["Categoria", "Emitidas", "Concluídas", "Ausentes", "Espera média (min)"]] + [
            [x["nome"], x["emitidas"], x["concluidas"], x["ausentes"], _txt(x["espera"])] for x in d["categorias"]
        ]),
        Spacer(1, 12),
        Paragraph("2. Prioritárias contra normais", estilos["Heading3"]),
        tabela([
            ["", "Senhas", "Espera média (min)"],
            ["Prioritárias", c["prioritarias"], _txt(c["espera_prioritarias"])],
            ["Normais", c["normais"], _txt(c["espera_normais"])],
            ["Diferença", "", _txt(c["diferenca"])],
        ]),
        Spacer(1, 12),
        Paragraph("3. Pedidos de prioridade (contas de utentes)", estilos["Heading3"]),
        tabela([
            ["Pedidos", "Validados", "Recusados", "Pendentes"],
            [p["total"], p["validado"], p["recusado"], p["pendente"]],
        ]),
        Spacer(1, 12),
        Paragraph("4. Controlo da prioridade no balcão", estilos["Heading3"]),
        tabela([["Indicador", "Total"]] + [[x["nome"], x["total"]] for x in d["controlo"]]
               + [["Por confirmar neste momento", d["por_confirmar"]]]),
        Spacer(1, 12),
        Paragraph("5. Por dia", estilos["Heading3"]),
        tabela([["Dia", "Normais", "Prioritárias", "Espera normais", "Espera prioritárias"]] + [
            [f"{x['dia']:%d/%m/%Y}", x["normais"], x["prioritarias"],
             _txt(x["espera_normais"]), _txt(x["espera_prioritarias"])] for x in d["por_dia"]
        ]) if d["por_dia"] else Paragraph("Sem senhas no período.", estilos["Normal"]),
        Spacer(1, 14),
        Paragraph(
            "Espera = tempo entre a chegada e o início do atendimento, em minutos. "
            "Este relatório não contém nomes nem números de BI.", estilos["Italic"]),
        Paragraph(
            f"Gerado pelo sistema em {timezone.localtime():%d/%m/%Y %H:%M}"
            + (f" por {gerado_por}." if gerado_por else "."), estilos["Italic"]),
    ]
    buf = io.BytesIO()
    SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title="Relatório de prioridade",
    ).build(historia)
    return buf.getvalue()
