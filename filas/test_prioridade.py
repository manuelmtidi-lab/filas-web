"""Testes da prioridade de utentes: pedido, validação no balcão, validade e uso na fila."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from filas import fila, utentes
from filas.models import PedidoPrioridade, Senha
from filas.test_utentes import BI, BaseUtentes
from filas.utentes import ErroUtente


class PrioridadeTest(BaseUtentes):
    def setUp(self):
        self.funcionario = get_user_model().objects.create_user(
            username="func", email="func@teste.ao", password="x"
        )
        self.utente = self.criar()

    def validar(self, utente, categoria=Senha.Prioridade.IDOSO, bi=BI):
        pedido = utentes.pedir_prioridade(utente, categoria)
        return utentes.decidir_pedido(pedido, self.funcionario, True, bi=bi)

    def test_pedido_fica_pendente(self):
        pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        self.assertEqual(pedido.estado, PedidoPrioridade.Estado.PENDENTE)
        self.assertIsNone(utentes.prioridade_vigente(self.utente))

    def test_categoria_invalida_e_recusada(self):
        for categoria in (Senha.Prioridade.NORMAL, "xyz", ""):
            with self.assertRaises(ErroUtente, msg=categoria):
                utentes.pedir_prioridade(self.utente, categoria)
        self.assertEqual(PedidoPrioridade.objects.count(), 0)

    def test_so_um_pedido_pendente_por_utente(self):
        utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        with self.assertRaises(ErroUtente):
            utentes.pedir_prioridade(self.utente, Senha.Prioridade.GRAVIDA)
        self.assertEqual(PedidoPrioridade.objects.count(), 1)

    def test_sem_validacao_nao_ha_senha_prioritaria(self):
        with self.assertRaises(ErroUtente):
            utentes.emitir_para_utente(
                self.utente, self.servico, prioritaria=True, agora=self.dez_da_manha()
            )
        self.assertEqual(Senha.objects.count(), 0)

    def test_prioridade_validada_passa_a_frente_na_fila(self):
        fila.emitir_senha(self.servico)  # B001, normal, chegou primeiro
        self.validar(self.utente)
        senha = utentes.emitir_para_utente(
            self.utente, self.servico, prioritaria=True, agora=self.dez_da_manha()
        )
        self.assertEqual(senha.prioridade, Senha.Prioridade.IDOSO)
        chamado = fila.chamar_proximo(self.balcao, self.servico)
        self.assertEqual(chamado.senha.pk, senha.pk)

    def test_validade_depende_da_categoria(self):
        outra = self.criar(nome="Rui Manuel Costa", email="rui@teste.ao", bi="000777777LA041")
        idoso = self.validar(self.utente, Senha.Prioridade.IDOSO)
        gravida = self.validar(outra, Senha.Prioridade.GRAVIDA, bi="000777777LA041")
        hoje = timezone.localdate()
        self.assertEqual(idoso.valido_ate, hoje + timedelta(days=utentes.VALIDADE_DIAS))
        self.assertEqual(gravida.valido_ate, hoje + timedelta(days=utentes.VALIDADE_GRAVIDA_DIAS))
        self.assertEqual(idoso.validado_por, self.funcionario)

    def test_recusado_pode_pedir_de_novo(self):
        pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        utentes.decidir_pedido(pedido, self.funcionario, False)
        self.assertEqual(PedidoPrioridade.objects.get(pk=pedido.pk).estado, PedidoPrioridade.Estado.RECUSADO)
        self.assertIsNone(utentes.prioridade_vigente(self.utente))
        self.assertIsNotNone(utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO))

    def test_pedido_so_se_decide_uma_vez(self):
        pedido = utentes.pedir_prioridade(self.utente, Senha.Prioridade.IDOSO)
        utentes.decidir_pedido(pedido, self.funcionario, True, bi=BI)
        with self.assertRaises(ErroUtente):
            utentes.decidir_pedido(pedido, self.funcionario, False)

    def test_prioridade_expirada_deixa_de_valer(self):
        pedido = self.validar(self.utente)
        PedidoPrioridade.objects.filter(pk=pedido.pk).update(
            valido_ate=timezone.localdate() - timedelta(days=1)
        )
        self.assertIsNone(utentes.prioridade_vigente(self.utente))
        with self.assertRaises(ErroUtente):
            utentes.emitir_para_utente(
                self.utente, self.servico, prioritaria=True, agora=self.dez_da_manha()
            )
