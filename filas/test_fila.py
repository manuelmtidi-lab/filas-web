"""Testes da lógica da fila: numeração, prioridade, alternância, estados e estimativa."""
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from filas import fila
from filas.models import Atendimento, Balcao, Senha, Servico, parametro


class BaseFila(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        cls.servico = Servico.objects.get(sigla="B")
        cls.balcao = Balcao.objects.get(numero=1)

    def emitir(self, prioridade=Senha.Prioridade.NORMAL):
        return fila.emitir_senha(self.servico, prioridade)

    def chamar(self):
        return fila.chamar_proximo(self.balcao, self.servico)

    def atender(self):
        """Chama o próximo, atende e conclui. Devolve o código da senha."""
        atendimento = self.chamar()
        fila.iniciar_atendimento(atendimento)
        fila.concluir(atendimento)
        return atendimento.senha.codigo


class NumeracaoTest(BaseFila):
    def test_numeracao_diaria_e_codigo(self):
        codigos = [self.emitir().codigo for _ in range(3)]
        self.assertEqual(codigos, ["B001", "B002", "B003"])

    def test_numeracao_recomeca_noutro_dia(self):
        antiga = self.emitir()
        Senha.objects.filter(pk=antiga.pk).update(dia=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.emitir().codigo, "B001")


class OrdemDeChamadaTest(BaseFila):
    def test_fila_vazia_devolve_none(self):
        self.assertIsNone(self.chamar())

    def test_prioritarios_passam_a_frente(self):
        self.emitir()
        self.emitir()
        self.emitir(Senha.Prioridade.IDOSO)
        self.emitir(Senha.Prioridade.GRAVIDA)
        ordem = [self.atender() for _ in range(4)]
        self.assertEqual(ordem, ["B003", "B004", "B001", "B002"])

    def test_alternancia_chama_uma_normal_apos_n_prioritarias(self):
        n = parametro("alternancia")
        self.emitir()
        self.emitir()
        for _ in range(n + 1):
            self.emitir(Senha.Prioridade.IDOSO)
        ordem = [self.atender() for _ in range(n + 3)]
        esperado = [f"B{i:03d}" for i in range(3, 3 + n)] + ["B001", f"B{3 + n:03d}", "B002"]
        self.assertEqual(ordem, esperado)


class EstadosTest(BaseFila):
    def test_fluxo_completo(self):
        senha = self.emitir()
        self.assertEqual(senha.estado, Senha.Estado.ESPERA)

        atendimento = self.chamar()
        senha.refresh_from_db()
        self.assertEqual(senha.estado, Senha.Estado.CHAMADA)

        antes = atendimento.chamadas
        fila.repetir_chamada(atendimento)
        atendimento.refresh_from_db()
        self.assertEqual(atendimento.chamadas, antes + 1)

        fila.iniciar_atendimento(atendimento)
        senha.refresh_from_db()
        atendimento.refresh_from_db()
        self.assertEqual(senha.estado, Senha.Estado.ATENDIMENTO)
        self.assertIsNotNone(atendimento.inicio_em)

        fila.concluir(atendimento)
        senha.refresh_from_db()
        atendimento.refresh_from_db()
        self.assertEqual(senha.estado, Senha.Estado.CONCLUIDA)
        self.assertIsNotNone(atendimento.fim_em)

    def test_marcar_ausente(self):
        senha = self.emitir()
        fila.marcar_ausente(self.chamar())
        senha.refresh_from_db()
        self.assertEqual(senha.estado, Senha.Estado.AUSENTE)

    def test_nao_se_chama_com_senha_aberta_no_balcao(self):
        self.emitir()
        self.emitir()
        self.chamar()
        with self.assertRaises(fila.ErroFila):
            self.chamar()

    def test_nao_se_conclui_sem_iniciar(self):
        self.emitir()
        atendimento = self.chamar()
        with self.assertRaises(fila.ErroFila):
            fila.concluir(atendimento)

    def test_nao_se_marca_ausente_em_atendimento(self):
        self.emitir()
        atendimento = self.chamar()
        fila.iniciar_atendimento(atendimento)
        with self.assertRaises(fila.ErroFila):
            fila.marcar_ausente(atendimento)


class EstimativaTest(BaseFila):
    def test_pessoas_a_frente_considera_a_prioridade(self):
        a = self.emitir()
        b = self.emitir()
        c = self.emitir(Senha.Prioridade.IDOSO)
        self.assertEqual(fila.pessoas_a_frente(c), 0)  # o prioritário não espera por ninguém
        self.assertEqual(fila.pessoas_a_frente(a), 1)  # só o prioritário passa à frente
        self.assertEqual(fila.pessoas_a_frente(b), 2)  # o prioritário e a senha anterior

    def test_estimativa_zero_se_a_senha_ja_foi_chamada(self):
        senha = self.emitir()
        self.chamar()
        senha.refresh_from_db()
        self.assertEqual(fila.estimar_espera(senha), 0)

    def test_media_inicial_sem_atendimentos(self):
        self.assertEqual(
            fila.media_movel_duracao(self.servico), float(self.servico.tempo_medio_inicial)
        )

    def test_media_movel_usa_duracoes_reais(self):
        self.emitir()
        atendimento = self.chamar()
        fila.iniciar_atendimento(atendimento)
        fila.concluir(atendimento)
        agora = timezone.now()
        Atendimento.objects.filter(pk=atendimento.pk).update(
            inicio_em=agora - timedelta(minutes=30), fim_em=agora
        )
        self.assertAlmostEqual(fila.media_movel_duracao(self.servico), 30.0, places=1)
