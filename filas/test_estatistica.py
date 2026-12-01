"""A espera da simulação conta da chegada ao início do atendimento."""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from filas import estatistica
from filas.models import Atendimento, Balcao, Senha, Servico


class EsperaTest(TestCase):
    def setUp(self):
        self.balcao = Balcao.objects.create(numero=1)
        self.antes = Servico.objects.create(nome="Simulação antes", sigla="A", activo=False)
        self.depois = Servico.objects.create(nome="Simulação depois", sigla="D", activo=False)
        self.chegada = timezone.now() - timedelta(hours=3)

    def registar(self, servico, numero, chamada, inicio):
        estado = Senha.Estado.CONCLUIDA if inicio is not None else Senha.Estado.AUSENTE
        senha = Senha.objects.create(servico=servico, dia=timezone.localdate(), numero=numero, estado=estado)
        Senha.objects.filter(pk=senha.pk).update(criada_em=self.chegada)
        em = lambda m: None if m is None else self.chegada + timedelta(minutes=m)  # noqa: E731
        Atendimento.objects.create(
            senha=senha, balcao=self.balcao, chamada_em=em(chamada), inicio_em=em(inicio),
            fim_em=None if inicio is None else em(inicio + 5),
        )

    def texto(self):
        return "\n".join(estatistica.relatorio())

    def test_espera_vai_ate_ao_inicio_do_atendimento(self):
        self.registar(self.antes, 1, 40, 40)
        self.registar(self.depois, 1, 8, 10)  # chamada aos 8 min, atendimento a começar aos 10
        texto = self.texto()
        self.assertIn("espera média 40.0 min", texto)
        self.assertIn("espera média 10.0 min", texto)
        self.assertIn("75.0%", texto)

    def test_senha_ausente_nao_entra_na_espera(self):
        self.registar(self.antes, 1, 40, 40)
        self.registar(self.depois, 1, 8, 10)
        self.registar(self.depois, 2, 20, None)  # chamada, mas não compareceu
        self.assertIn("1 atendidas", self.texto())
