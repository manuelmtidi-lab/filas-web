"""Prefixo e numeração própria: P001 para prioritárias, B001 para as restantes."""
from filas.models import Senha
from filas.test_fila import BaseFila


class PrefixoTest(BaseFila):
    def test_numeracao_separada_por_prefixo(self):
        codigos = [
            self.emitir().codigo,
            self.emitir(Senha.Prioridade.IDOSO).codigo,
            self.emitir(Senha.Prioridade.GRAVIDA).codigo,
            self.emitir(Senha.Prioridade.DEFICIENCIA).codigo,
            self.emitir().codigo,
        ]
        self.assertEqual(codigos, ["B001", "P001", "P002", "P003", "B002"])

    def test_codigo_nao_muda_depois_de_emitida(self):
        senha = self.emitir(Senha.Prioridade.IDOSO)
        Senha.objects.filter(pk=senha.pk).update(prioridade=Senha.Prioridade.NORMAL)
        senha.refresh_from_db()
        self.assertEqual(senha.codigo, "P001")

    def test_codigo_sem_letra_usa_a_sigla(self):
        senha = Senha(servico=self.servico, numero=7)
        self.assertEqual(senha.codigo, "B007")
