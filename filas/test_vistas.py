"""Testes das vistas: páginas públicas, emissão sem login, permissões por perfil e terminal do balcão."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from filas import fila
from filas.models import Balcao, Senha, Servico

# Nos testes o DEBUG é falso; um armazenamento simples evita exigir os ficheiros estáticos compilados.
ARMAZENAMENTO = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


@override_settings(STORAGES=ARMAZENAMENTO)
class BaseVistas(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        cls.servico = Servico.objects.get(sigla="B")
        cls.balcao = Balcao.objects.get(numero=1)
        Utilizador = get_user_model()

        def criar(nome, grupo=None, **extra):
            u = Utilizador.objects.create_user(
                username=nome, email=f"{nome}@teste.ao", password="x", **extra
            )
            if grupo:
                u.groups.add(Group.objects.get(name=grupo))
            return u

        cls.funcionario = criar("func", "Funcionário")
        cls.supervisor = criar("sup", "Supervisor")
        cls.sem_perfil = criar("semperfil")
        cls.admin = criar("adm", is_superuser=True, is_staff=True)

    def emitir(self, prioridade=Senha.Prioridade.NORMAL):
        return fila.emitir_senha(self.servico, prioridade)


class PaginasPublicasTest(BaseVistas):
    def test_emitir_abre_sem_login(self):
        resposta = self.client.get(reverse("emitir"))
        self.assertEqual(resposta.status_code, 200)

    def test_emitir_cria_senha_sem_login(self):
        resposta = self.client.post(
            reverse("emitir"), {"servico": self.servico.pk, "prioridade": Senha.Prioridade.NORMAL}
        )
        senha = Senha.objects.get()
        self.assertRedirects(resposta, reverse("senha", args=[senha.pk]))
        self.assertEqual(senha.codigo, "B001")

    def test_prioridade_invalida_vira_normal(self):
        self.client.post(reverse("emitir"), {"servico": self.servico.pk, "prioridade": "xyz"})
        self.assertEqual(Senha.objects.get().prioridade, Senha.Prioridade.NORMAL)

    def test_servico_invalido_da_404(self):
        for valor in ("9999", "abc", ""):
            resposta = self.client.post(reverse("emitir"), {"servico": valor})
            self.assertEqual(resposta.status_code, 404, valor)
        self.assertEqual(Senha.objects.count(), 0)

    def test_painel_abre_sem_login(self):
        self.assertEqual(self.client.get(reverse("painel")).status_code, 200)

    def test_painel_dados_tem_a_estrutura_esperada(self):
        dados = self.client.get(reverse("painel_dados")).json()
        for chave in ("chamada", "balcoes", "recentes", "em_espera", "hora"):
            self.assertIn(chave, dados)
        self.assertIsNone(dados["chamada"])

    def test_painel_dados_mostra_a_chamada(self):
        self.emitir()
        fila.chamar_proximo(self.balcao, self.servico)
        chamada = self.client.get(reverse("painel_dados")).json()["chamada"]
        self.assertEqual(chamada["codigo"], "B001")
        self.assertEqual(chamada["balcao"], 1)


class PermissoesTest(BaseVistas):
    def test_anonimo_vai_para_o_login(self):
        for nome in ("inicio", "balcoes", "supervisor", "supervisor_dados"):
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn("login", resposta["Location"], nome)

    def test_sem_perfil_recebe_403(self):
        self.client.force_login(self.sem_perfil)
        for nome in ("balcoes", "supervisor", "supervisor_dados"):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 403, nome)

    def test_funcionario_atende_mas_nao_supervisiona(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(reverse("balcoes")).status_code, 200)
        self.assertEqual(self.client.get(reverse("balcao", args=[1])).status_code, 200)
        self.assertEqual(self.client.get(reverse("supervisor")).status_code, 403)
        self.assertEqual(self.client.get(reverse("supervisor_dados")).status_code, 403)

    def test_supervisor_ve_os_indicadores(self):
        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(reverse("balcoes")).status_code, 200)
        self.assertEqual(self.client.get(reverse("supervisor")).status_code, 200)
        dados = self.client.get(reverse("supervisor_dados")).json()
        for chave in ("resumo", "afluencia", "semana", "prioridade", "recentes"):
            self.assertIn(chave, dados)

    def test_administrador_acede_a_tudo(self):
        self.client.force_login(self.admin)
        for nome in ("inicio", "balcoes", "supervisor"):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 200, nome)


class TerminalBalcaoTest(BaseVistas):
    def setUp(self):
        self.client.force_login(self.funcionario)
        self.url = reverse("balcao_accao", args=[1])

    def accao(self, nome):
        return self.client.post(self.url, {"accao": nome})

    def estado(self, senha):
        senha.refresh_from_db()
        return senha.estado

    def test_fluxo_completo_pelo_terminal(self):
        senha = self.emitir()
        self.assertEqual(self.accao("chamar").status_code, 302)
        self.assertEqual(self.estado(senha), Senha.Estado.CHAMADA)
        self.accao("iniciar")
        self.assertEqual(self.estado(senha), Senha.Estado.ATENDIMENTO)
        self.accao("concluir")
        self.assertEqual(self.estado(senha), Senha.Estado.CONCLUIDA)

    def test_repetir_incrementa_as_chamadas(self):
        senha = self.emitir()
        self.accao("chamar")
        self.accao("repetir")
        self.assertEqual(senha.atendimento.chamadas, 2)

    def test_marcar_ausente(self):
        senha = self.emitir()
        self.accao("chamar")
        self.accao("ausente")
        self.assertEqual(self.estado(senha), Senha.Estado.AUSENTE)

    def test_accoes_sem_senha_aberta_nao_rebentam(self):
        for nome in ("chamar", "concluir", "iniciar", "repetir", "ausente"):
            self.assertEqual(self.accao(nome).status_code, 302, nome)

    def test_accao_invalida_nao_altera_nada(self):
        senha = self.emitir()
        self.accao("chamar")
        self.assertEqual(self.accao("xyz").status_code, 302)
        self.assertEqual(self.estado(senha), Senha.Estado.CHAMADA)

    def test_accao_so_aceita_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_pagina_do_balcao_mostra_a_senha_chamada(self):
        self.emitir()
        self.accao("chamar")
        resposta = self.client.get(reverse("balcao", args=[1]))
        self.assertContains(resposta, "B001")
