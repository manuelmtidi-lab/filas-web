"""O menu em telemóveis existe para quem tem sessão iniciada."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

PALAVRA_PASSE = "Senha-forte-2026"


class MenuMovel(TestCase):
    def setUp(self):
        admin = get_user_model().objects.create_superuser("admin@teste.ao", "admin@teste.ao", PALAVRA_PASSE)
        self.client.force_login(admin)

    def test_pagina_tem_o_botao_a_gaveta_e_o_fundo(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertContains(resposta, 'data-menu-abrir')
        self.assertContains(resposta, 'id="menu-lateral"')
        self.assertContains(resposta, 'data-menu-fechar')
        self.assertContains(resposta, "css/menu-movel.css")

    def test_a_gaveta_tem_a_navegacao_do_supervisor(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertContains(resposta, reverse("supervisor"))
        self.assertContains(resposta, reverse("prioridades"))
