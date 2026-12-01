"""Testes da página inicial pública."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

PALAVRA_PASSE = "Senha-forte-2026"


class PaginaInicial(TestCase):
    def test_anonimo_ve_a_pagina_inicial(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Criar conta")
        self.assertContains(resposta, "08:00")

    def test_ajuda_abre_sem_login(self):
        self.assertEqual(self.client.get(reverse("ajuda")).status_code, 200)

    # Independente do .env: quem tem CONTACTO_* definido lá não deve ver este teste falhar.
    @override_settings(CONTACTO_EMAIL="", CONTACTO_TELEFONE="", CONTACTO_HORARIO="")
    def test_sem_contactos_nao_mostra_links(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertNotContains(resposta, "mailto:")
        self.assertNotContains(resposta, "tel:")

    @override_settings(CONTACTO_EMAIL="apoio@teste.ao", CONTACTO_TELEFONE="900000000")
    def test_mostra_os_contactos_configurados(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertContains(resposta, "mailto:apoio@teste.ao")
        self.assertContains(resposta, "900000000")

    def test_quem_entrou_continua_a_ver_o_painel(self):
        admin = get_user_model().objects.create_superuser("admin@teste.ao", "admin@teste.ao", PALAVRA_PASSE)
        self.client.force_login(admin)
        resposta = self.client.get(reverse("inicio"))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, "Em 4 passos")
