"""Limite de pedidos no terminal público (/emitir/)."""
from django.core.cache import cache
from django.urls import reverse

from filas.models import Parametro, Senha
from filas.test_vistas import BaseVistas


class LimiteTerminalTest(BaseVistas):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)  # um contador cheio não passa para os outros testes

    def definir_limite(self, valor):
        Parametro.objects.update_or_create(chave="limite_terminal", defaults={"valor": valor})

    def pedir(self, **extra):
        return self.client.post(
            reverse("emitir"), {"servico": self.servico.pk, "prioridade": Senha.Prioridade.NORMAL}, **extra
        )

    def test_depois_do_limite_responde_429_e_nao_emite(self):
        self.definir_limite(2)
        self.assertEqual(self.pedir().status_code, 302)
        self.assertEqual(self.pedir().status_code, 302)
        resposta = self.pedir()
        self.assertEqual(resposta.status_code, 429)
        self.assertContains(resposta, "muitas senhas", status_code=429)
        self.assertEqual(Senha.objects.count(), 2)

    def test_cada_endereco_tem_o_seu_contador(self):
        self.definir_limite(1)
        self.assertEqual(self.pedir(REMOTE_ADDR="10.0.0.1").status_code, 302)
        self.assertEqual(self.pedir(REMOTE_ADDR="10.0.0.1").status_code, 429)
        self.assertEqual(self.pedir(REMOTE_ADDR="10.0.0.2").status_code, 302)

    def test_limite_zero_desliga_o_controlo(self):
        self.definir_limite(0)
        for _ in range(5):
            self.assertEqual(self.pedir().status_code, 302)
        self.assertEqual(Senha.objects.count(), 5)

    def test_funcionario_com_login_nao_conta(self):
        self.definir_limite(1)
        self.client.force_login(self.funcionario)
        for _ in range(3):
            self.assertEqual(self.pedir().status_code, 302)
        self.assertEqual(Senha.objects.count(), 3)

    def test_servico_invalido_nao_conta_para_o_limite(self):
        self.definir_limite(1)
        for _ in range(3):
            self.assertEqual(self.client.post(reverse("emitir"), {"servico": "9999"}).status_code, 404)
        self.assertEqual(self.pedir().status_code, 302)

    def test_limite_por_omissao_e_20(self):
        self.assertEqual(Parametro.objects.get(chave="limite_terminal").valor, 20)
