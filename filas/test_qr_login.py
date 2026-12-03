"""Código QR de entrada na página inicial."""
import sys
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse


class QrDeEntrada(TestCase):
    @override_settings(SITE_URL="http://192.168.1.158:8001")
    def test_usa_o_site_url_quando_definido(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertContains(resposta, "<svg")
        self.assertContains(resposta, "http://192.168.1.158:8001/accounts/login/")

    @override_settings(SITE_URL="", DEBUG=False)
    def test_sem_site_url_usa_o_endereco_do_pedido(self):
        resposta = self.client.get(reverse("inicio"))
        self.assertContains(resposta, "<svg")
        self.assertContains(resposta, "http://testserver/accounts/login/")

    @override_settings(SITE_URL="http://localhost:8001", DEBUG=True)
    def test_avisa_quando_o_endereco_e_local(self):
        self.assertContains(self.client.get(reverse("inicio")), "SITE_URL")

    @override_settings(SITE_URL="http://192.168.1.158:8001", DEBUG=True)
    def test_nao_avisa_com_o_ip_da_rede(self):
        self.assertNotContains(self.client.get(reverse("inicio")), "Defina o SITE_URL")

    def test_sem_a_biblioteca_a_pagina_abre_sem_qr(self):
        with patch.dict(sys.modules, {"segno": None}):
            resposta = self.client.get(reverse("inicio"))
        self.assertEqual(resposta.status_code, 200)
        self.assertNotContains(resposta, "ini-qr-codigo")
