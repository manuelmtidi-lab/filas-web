"""Validação da prioridade: BI conferido no balcão e prioridade do terminal por confirmar."""
from django.urls import reverse

from filas import fila, utentes
from filas.models import Actividade, PedidoPrioridade, Senha
from filas.test_fila import BaseFila
from filas.test_utentes_vistas import BaseVistasUtente

PENDENTE = PedidoPrioridade.Estado.PENDENTE


class ValidarComBiTest(BaseVistasUtente):
    def setUp(self):
        self.pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        self.client.force_login(self.funcionario)

    def decidir(self, accao, bi=None):
        dados = {} if bi is None else {"bi": bi}
        url = reverse("prioridade_decidir", args=[self.pedido.pk, accao])
        return self.client.post(url, dados, follow=True)

    def estado(self):
        self.pedido.refresh_from_db()
        return self.pedido.estado

    def test_bi_certo_valida_mesmo_com_espacos_e_minusculas(self):
        self.decidir("validar", "0001 23456-la041")
        self.assertEqual(self.estado(), PedidoPrioridade.Estado.VALIDADO)

    def test_bi_errado_nao_valida_e_fica_registado(self):
        resposta = self.decidir("validar", "000999999LA041")
        self.assertContains(resposta, "não corresponde")
        self.assertEqual(self.estado(), PENDENTE)
        self.assertTrue(Actividade.objects.filter(acao="prioridade_bi_recusado").exists())

    def test_sem_bi_nao_valida(self):
        self.decidir("validar")
        self.assertEqual(self.estado(), PENDENTE)

    def test_recusar_nao_pede_bi(self):
        self.decidir("recusar")
        self.assertEqual(self.estado(), PedidoPrioridade.Estado.RECUSADO)


class ConfirmarPrioridadeTest(BaseFila):
    def por_confirmar(self):
        senha = fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO, confirmada=False)
        return senha, self.chamar()

    def test_por_omissao_a_prioridade_esta_confirmada(self):
        self.assertTrue(self.emitir(Senha.Prioridade.IDOSO).prioridade_confirmada)

    def test_confirmar_mantem_a_prioridade(self):
        senha, atendimento = self.por_confirmar()
        fila.confirmar_prioridade(atendimento, manter=True)
        senha.refresh_from_db()
        self.assertTrue(senha.prioridade_confirmada)
        self.assertEqual(senha.prioridade, Senha.Prioridade.IDOSO)

    def test_reclassificar_passa_a_normal_e_o_codigo_nao_muda(self):
        senha, atendimento = self.por_confirmar()
        fila.confirmar_prioridade(atendimento, manter=False)
        senha.refresh_from_db()
        self.assertEqual(senha.prioridade, Senha.Prioridade.NORMAL)
        self.assertEqual(senha.codigo, "P001")
        self.assertTrue(Actividade.objects.filter(acao="prioridade_reclassificada").exists())

    def test_so_se_decide_uma_vez(self):
        _, atendimento = self.por_confirmar()
        fila.confirmar_prioridade(atendimento, manter=True)
        with self.assertRaises(fila.ErroFila):
            fila.confirmar_prioridade(atendimento, manter=False)


class TerminalEBalcaoTest(BaseVistasUtente):
    def emitir(self, prioridade):
        self.client.post(reverse("emitir"), {"servico": self.servico.pk, "prioridade": prioridade})
        return Senha.objects.latest("pk")

    def test_terminal_deixa_a_prioridade_por_confirmar(self):
        self.assertFalse(self.emitir(Senha.Prioridade.GRAVIDA).prioridade_confirmada)
        self.assertTrue(self.emitir(Senha.Prioridade.NORMAL).prioridade_confirmada)

    def test_balcao_mostra_e_reclassifica(self):
        senha = self.emitir(Senha.Prioridade.IDOSO)
        self.client.force_login(self.funcionario)
        url = reverse("balcao_accao", args=[1])
        self.client.post(url, {"accao": "chamar"})
        self.assertContains(self.client.get(reverse("balcao", args=[1])), "Prioridade a confirmar")
        self.client.post(url, {"accao": "reclassificar"})
        senha.refresh_from_db()
        self.assertEqual(senha.prioridade, Senha.Prioridade.NORMAL)
        self.assertNotContains(self.client.get(reverse("balcao", args=[1])), "Prioridade a confirmar")
