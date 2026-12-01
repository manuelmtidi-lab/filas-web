"""A sequência P é uma só por dia, para todos os serviços; as normais seguem a do seu serviço."""
from datetime import timedelta

from django.utils import timezone

from filas import fila
from filas.models import Senha, Servico
from filas.test_fila import BaseFila


class NumeracaoPrioritariaTest(BaseFila):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.outro = Servico.objects.create(nome="Alvará", sigla="C")

    def test_codigo_p_nao_se_repete_entre_servicos(self):
        a = fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO)
        b = fila.emitir_senha(self.outro, Senha.Prioridade.GRAVIDA)
        c = fila.emitir_senha(self.servico, Senha.Prioridade.DEFICIENCIA)
        self.assertEqual([a.codigo, b.codigo, c.codigo], ["P001", "P002", "P003"])

    def test_normais_continuam_com_a_sequencia_do_servico(self):
        fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO)
        codigos = [
            fila.emitir_senha(self.servico).codigo,
            fila.emitir_senha(self.outro).codigo,
            fila.emitir_senha(self.servico).codigo,
        ]
        self.assertEqual(codigos, ["B001", "C001", "B002"])

    def test_sequencia_p_recomeca_noutro_dia(self):
        antiga = fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO)
        Senha.objects.filter(pk=antiga.pk).update(dia=timezone.localdate() - timedelta(days=1))
        self.assertEqual(fila.emitir_senha(self.outro, Senha.Prioridade.IDOSO).codigo, "P001")

    def test_continua_depois_de_numeros_antigos_repetidos_entre_servicos(self):
        """Dados anteriores a esta regra podiam ter um P001 em cada serviço; a seguinte não colide."""
        hoje = timezone.localdate()
        for servico in (self.servico, self.outro):
            Senha.objects.create(
                servico=servico, dia=hoje, letra="P", numero=1, prioridade=Senha.Prioridade.IDOSO
            )
        self.assertEqual(fila.emitir_senha(self.servico, Senha.Prioridade.IDOSO).codigo, "P002")
