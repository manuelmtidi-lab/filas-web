"""Relatório de prioridade: acesso, números, CSV e PDF."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from filas import relatorio, utentes
from filas.models import Actividade, Atendimento, Balcao, Senha, registar
from filas.test_utentes_vistas import BaseVistasUtente


class RelatorioTest(BaseVistasUtente):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.supervisor = get_user_model().objects.create_user(username="sup", email="sup@teste.ao", password="x")
        cls.supervisor.groups.add(Group.objects.get(name="Supervisor"))

    def atendida(self, numero, prioridade, espera_min):
        chegada = timezone.now() - timedelta(minutes=120)
        senha = Senha.objects.create(
            servico=self.servico, dia=timezone.localdate(), numero=numero, prioridade=prioridade,
            letra="B" if prioridade == Senha.Prioridade.NORMAL else "P", estado=Senha.Estado.CONCLUIDA,
        )
        Senha.objects.filter(pk=senha.pk).update(criada_em=chegada)
        inicio = chegada + timedelta(minutes=espera_min)
        Atendimento.objects.create(
            senha=senha, balcao=Balcao.objects.get(numero=1), chamada_em=inicio, inicio_em=inicio,
            fim_em=inicio + timedelta(minutes=5),
        )

    def dados_de_teste(self):
        self.atendida(1, Senha.Prioridade.NORMAL, 30)
        self.atendida(2, Senha.Prioridade.NORMAL, 40)
        self.atendida(3, Senha.Prioridade.IDOSO, 10)

    def test_acesso(self):
        url = reverse("supervisor_prioridade")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_numeros_do_relatorio(self):
        self.dados_de_teste()
        d = relatorio.dados_prioridade(30)
        c = d["comparacao"]
        self.assertEqual((c["prioritarias"], c["normais"]), (1, 2))
        self.assertEqual((c["espera_prioritarias"], c["espera_normais"], c["diferenca"]), (10.0, 35.0, 25.0))
        idoso = next(x for x in d["categorias"] if x["nome"] == "Idoso")
        self.assertEqual((idoso["emitidas"], idoso["concluidas"]), (1, 1))
        self.assertEqual(len(d["por_dia"]), 1)

    def test_pedidos_e_controlo(self):
        utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        registar(self.funcionario, "prioridade_reclassificada", "teste")
        d = relatorio.dados_prioridade(7)
        self.assertEqual(d["pedidos"]["pendente"], 1)
        reclassificadas = next(x for x in d["controlo"] if "normal" in x["nome"])
        self.assertEqual(reclassificadas["total"], 1)

    def test_periodo_invalido_usa_30_dias(self):
        self.client.force_login(self.supervisor)
        resposta = self.client.get(reverse("supervisor_prioridade"), {"dias": "999"})
        self.assertEqual(resposta.context["dias"], 30)

    def test_exportar_csv(self):
        self.dados_de_teste()
        self.client.force_login(self.supervisor)
        resposta = self.client.get(reverse("supervisor_prioridade_exportar"), {"formato": "csv", "dias": 7})
        self.assertTrue(resposta["Content-Type"].startswith("text/csv"))
        self.assertTrue(resposta.content.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"Idoso", resposta.content)

    def test_exportar_pdf_fica_registado(self):
        self.client.force_login(self.supervisor)
        resposta = self.client.get(reverse("supervisor_prioridade_exportar"), {"formato": "pdf"})
        self.assertEqual(resposta["Content-Type"], "application/pdf")
        self.assertTrue(resposta.content.startswith(b"%PDF"))
        self.assertTrue(Actividade.objects.filter(acao="relatorio_exportado").exists())

    def test_formato_invalido(self):
        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(reverse("supervisor_prioridade_exportar"), {"formato": "xls"}).status_code, 404)

    def test_funcionario_nao_exporta(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(reverse("supervisor_prioridade_exportar")).status_code, 403)
