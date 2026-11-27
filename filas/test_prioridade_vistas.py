"""Testes das páginas de prioridade: pedido do utente, validação pelo funcionário e senha prioritária."""
from datetime import time
from unittest.mock import patch

from django.urls import reverse

from filas import utentes
from filas.models import PedidoPrioridade, Senha
from filas.test_utentes import BI
from filas.test_utentes_vistas import BaseVistasUtente


class UtentePrioridadeTest(BaseVistasUtente):
    def test_utente_pede_prioridade(self):
        self.client.force_login(self.utente.user)
        resposta = self.client.post(
            reverse("utente_prioridade"), {"categoria": Senha.Prioridade.IDOSO}, follow=True
        )
        self.assertContains(resposta, "Pedido enviado")
        self.assertEqual(self.utente.pedidos_prioridade.get().estado, PedidoPrioridade.Estado.PENDENTE)

    def test_categoria_invalida_e_recusada(self):
        self.client.force_login(self.utente.user)
        resposta = self.client.post(reverse("utente_prioridade"), {"categoria": "xyz"}, follow=True)
        self.assertContains(resposta, "categoria válida")
        self.assertEqual(PedidoPrioridade.objects.count(), 0)

    def test_funcionario_nao_pede_prioridade_de_utente(self):
        self.client.force_login(self.funcionario)
        resposta = self.client.post(reverse("utente_prioridade"), {"categoria": Senha.Prioridade.IDOSO})
        self.assertEqual(resposta.status_code, 403)


class ValidacaoTest(BaseVistasUtente):
    def setUp(self):
        self.pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.GRAVIDA)

    def decidir(self, accao):
        return self.client.post(reverse("prioridade_decidir", args=[self.pedido.pk, accao]), {"bi": BI})

    def estado(self):
        self.pedido.refresh_from_db()
        return self.pedido.estado

    def test_lista_so_para_funcionarios(self):
        resposta = self.client.get(reverse("prioridades"))
        self.assertEqual(resposta.status_code, 302)
        self.client.force_login(self.utente.user)
        self.assertEqual(self.client.get(reverse("prioridades")).status_code, 403)
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse("prioridades")), "Ana Paula Silva")

    def test_funcionario_valida(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.decidir("validar").status_code, 302)
        self.assertEqual(self.estado(), PedidoPrioridade.Estado.VALIDADO)
        self.assertEqual(self.pedido.validado_por, self.funcionario)
        self.assertIsNotNone(self.pedido.valido_ate)

    def test_funcionario_recusa(self):
        self.client.force_login(self.funcionario)
        self.decidir("recusar")
        self.assertEqual(self.estado(), PedidoPrioridade.Estado.RECUSADO)

    def test_utente_nao_decide_o_proprio_pedido(self):
        self.client.force_login(self.utente.user)
        self.assertEqual(self.decidir("validar").status_code, 403)
        self.assertEqual(self.estado(), PedidoPrioridade.Estado.PENDENTE)

    def test_accao_invalida_da_404(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.decidir("xyz").status_code, 404)

    def test_decidir_so_aceita_post(self):
        self.client.force_login(self.funcionario)
        url = reverse("prioridade_decidir", args=[self.pedido.pk, "validar"])
        self.assertEqual(self.client.get(url).status_code, 405)


@patch.object(utentes, "ABERTURA", time(0, 0))
@patch.object(utentes, "FECHO", time(23, 59, 59, 999999))
class SenhaPrioritariaTest(BaseVistasUtente):
    def validar(self):
        pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        utentes.decidir_pedido(pedido, self.funcionario, True, bi=BI)

    def test_com_prioridade_validada_a_senha_e_prioritaria(self):
        self.validar()
        self.client.force_login(self.utente.user)
        self.client.post(reverse("utente_pedir"), {"servico": self.servico.pk, "prioritaria": "1"})
        self.assertEqual(Senha.objects.get().prioridade, Senha.Prioridade.IDOSO)

    def test_sem_validacao_o_pedido_prioritario_e_recusado(self):
        self.client.force_login(self.utente.user)
        resposta = self.client.post(
            reverse("utente_pedir"), {"servico": self.servico.pk, "prioritaria": "1"}, follow=True
        )
        self.assertContains(resposta, "Não tem prioridade validada")
        self.assertEqual(Senha.objects.count(), 0)

    def test_area_mostra_a_prioridade_validada(self):
        self.validar()
        self.client.force_login(self.utente.user)
        self.assertContains(self.client.get(reverse("utente")), "Prioridade validada")
