"""Com vários serviços, o balcão chama a senha que espera há mais tempo, não o serviço por ordem de nome."""
from filas import fila
from filas.models import Senha, Servico
from filas.test_fila import BaseFila


class ChamadaEntreServicosTest(BaseFila):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # O nome começa por «A», por isso viria antes do serviço B numa ordem alfabética.
        cls.outro = Servico.objects.create(nome="Alvará", sigla="C")

    def test_chama_primeiro_o_servico_da_senha_mais_antiga(self):
        antiga = fila.emitir_senha(self.servico)  # B001, mais antiga
        recente = fila.emitir_senha(self.outro)  # C001, mais recente
        primeiro = fila.chamar_para_balcao(self.balcao)
        self.assertEqual(primeiro.senha, antiga)
        fila.iniciar_atendimento(primeiro)
        fila.concluir(primeiro)
        segundo = fila.chamar_para_balcao(self.balcao)
        self.assertEqual(segundo.senha, recente)

    def test_nenhum_servico_fica_sem_ser_chamado(self):
        a = fila.emitir_senha(self.outro)  # C001 primeiro
        b = fila.emitir_senha(self.servico)  # B001 depois
        codigos = []
        for _ in range(2):
            atendimento = fila.chamar_para_balcao(self.balcao)
            codigos.append(atendimento.senha.codigo)
            fila.iniciar_atendimento(atendimento)
            fila.concluir(atendimento)
        self.assertEqual(codigos, [a.codigo, b.codigo])

    def test_fila_vazia_devolve_none(self):
        self.assertIsNone(fila.chamar_para_balcao(self.balcao))

    def test_ignora_servicos_inactivos(self):
        fila.emitir_senha(self.outro)
        Servico.objects.filter(pk=self.outro.pk).update(activo=False)
        self.assertIsNone(fila.chamar_para_balcao(self.balcao))

    def test_com_senha_aberta_no_balcao_da_erro(self):
        fila.emitir_senha(self.servico)
        fila.emitir_senha(self.outro)
        fila.chamar_para_balcao(self.balcao)
        with self.assertRaises(fila.ErroFila):
            fila.chamar_para_balcao(self.balcao)

    def test_dentro_do_servico_mantem_a_prioridade(self):
        fila.emitir_senha(self.servico)
        prioritaria = fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO)
        self.assertEqual(fila.chamar_para_balcao(self.balcao).senha, prioritaria)
