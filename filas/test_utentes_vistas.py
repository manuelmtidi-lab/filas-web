"""Testes das páginas de utente: registo, início de sessão, área própria e pedido de senha."""
from datetime import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from filas import fila, utentes
from filas.models import PerfilUtente, Senha, SenhaRemota, Servico

ARMAZENAMENTO = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PALAVRA_PASSE = "Senha-forte-2026"


@override_settings(STORAGES=ARMAZENAMENTO)
class BaseVistasUtente(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        cls.servico = Servico.objects.get(sigla="B")
        cls.utente = utentes.criar_utente(
            "Ana Paula Silva", "ana@teste.ao", "923456789", "000123456LA041", PALAVRA_PASSE, confirmado=True
        )
        cls.funcionario = get_user_model().objects.create_user(
            username="func", email="func@teste.ao", password="x"
        )
        cls.funcionario.groups.add(Group.objects.get(name="Funcionário"))


class RegistoTest(BaseVistasUtente):
    def dados(self, **extra):
        base = {
            "nome": "Rui Manuel Costa", "email": "rui@teste.ao", "telefone": "921000111",
            "bi": "000777777LA041", "password1": PALAVRA_PASSE, "password2": PALAVRA_PASSE,
        }
        base.update(extra)
        return base

    def test_pagina_abre(self):
        self.assertEqual(self.client.get(reverse("utente_registo")).status_code, 200)

    def test_registo_valido_entra_na_area(self):
        resposta = self.client.post(reverse("utente_registo"), self.dados())
        self.assertRedirects(resposta, reverse("utente"))
        self.assertTrue(PerfilUtente.objects.filter(user__email="rui@teste.ao").exists())
        self.assertIn("_auth_user_id", self.client.session)

    def test_palavras_passe_diferentes(self):
        resposta = self.client.post(reverse("utente_registo"), self.dados(password2="outra"))
        self.assertContains(resposta, "não coincidem")
        self.assertEqual(PerfilUtente.objects.count(), 1)

    def test_bi_repetido_e_recusado(self):
        resposta = self.client.post(reverse("utente_registo"), self.dados(bi="0001 23456-LA041"))
        self.assertContains(resposta, "Já existe")
        self.assertEqual(PerfilUtente.objects.count(), 1)

    def test_iniciar_sessao_pelo_allauth(self):
        resposta = self.client.post(
            reverse("account_login"), {"login": "ana@teste.ao", "password": PALAVRA_PASSE}
        )
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("_auth_user_id", self.client.session)


class AreaTest(BaseVistasUtente):
    def test_anonimo_vai_para_o_login(self):
        resposta = self.client.get(reverse("utente"))
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("login", resposta["Location"])

    def test_utente_ve_a_sua_area(self):
        self.client.force_login(self.utente.user)
        self.assertEqual(self.client.get(reverse("utente")).status_code, 200)

    def test_funcionario_nao_entra_na_area_de_utente(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(reverse("utente")).status_code, 403)

    def test_inicio_leva_o_utente_para_a_sua_area(self):
        self.client.force_login(self.utente.user)
        self.assertRedirects(self.client.get(reverse("inicio")), reverse("utente"))

    def test_utente_nao_entra_nas_vistas_de_funcionario(self):
        self.client.force_login(self.utente.user)
        for nome in ("balcoes", "supervisor", "supervisor_dados"):
            self.assertEqual(self.client.get(reverse(nome)).status_code, 403, nome)

    def test_area_mostra_a_senha_activa(self):
        senha = fila.emitir_senha(self.servico)
        SenhaRemota.objects.create(senha=senha, utente=self.utente)
        self.client.force_login(self.utente.user)
        self.assertContains(self.client.get(reverse("utente")), "B001")


@patch.object(utentes, "ABERTURA", time(0, 0))
@patch.object(utentes, "FECHO", time(23, 59, 59, 999999))
class PedirSenhaTest(BaseVistasUtente):
    def setUp(self):
        self.client.force_login(self.utente.user)
        self.url = reverse("utente_pedir")

    def test_pedido_cria_senha_ligada_a_conta(self):
        resposta = self.client.post(self.url, {"servico": self.servico.pk})
        senha = Senha.objects.get()
        self.assertRedirects(resposta, reverse("senha", args=[senha.pk]))
        self.assertEqual(SenhaRemota.objects.get(senha=senha).utente, self.utente)

    def test_segundo_pedido_com_senha_activa_e_recusado(self):
        self.client.post(self.url, {"servico": self.servico.pk})
        resposta = self.client.post(self.url, {"servico": self.servico.pk}, follow=True)
        self.assertContains(resposta, "Já tem uma senha activa")
        self.assertEqual(Senha.objects.count(), 1)

    def test_fora_do_horario_e_recusado(self):
        with patch.object(utentes, "ABERTURA", time(23, 59, 59)), patch.object(
            utentes, "FECHO", time(23, 59, 59)
        ):
            resposta = self.client.post(self.url, {"servico": self.servico.pk}, follow=True)
        self.assertContains(resposta, "Só é possível pedir senha")
        self.assertEqual(Senha.objects.count(), 0)

    def test_servico_invalido_da_404(self):
        self.assertEqual(self.client.post(self.url, {"servico": "9999"}).status_code, 404)

    def test_so_aceita_post(self):
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_funcionario_nao_pode_pedir_senha_de_utente(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url, {"servico": self.servico.pk}).status_code, 403)
