"""Testes de segurança: chave própria do HMAC dos documentos."""
import hashlib
import hmac

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from filas import utentes

BI = "000123456LA041"


class ChaveHmacTest(SimpleTestCase):
    def test_sem_chave_propria_o_valor_e_o_mesmo_de_antes(self):
        """Compatibilidade: com BI_HMAC_KEY igual à SECRET_KEY, os valores guardados continuam válidos."""
        with override_settings(BI_HMAC_KEY=settings.SECRET_KEY):
            esperado = hmac.new(settings.SECRET_KEY.encode(), BI.encode(), hashlib.sha256).hexdigest()
            self.assertEqual(utentes.cifrar_bi(BI), esperado)

    def test_chave_propria_muda_o_valor(self):
        with override_settings(BI_HMAC_KEY="chave-a"):
            a = utentes.cifrar_bi(BI)
        with override_settings(BI_HMAC_KEY="chave-b"):
            b = utentes.cifrar_bi(BI)
        self.assertNotEqual(a, b)

    def test_chave_propria_nao_depende_da_secret_key(self):
        with override_settings(BI_HMAC_KEY="chave-a", SECRET_KEY="uma"):
            a = utentes.cifrar_bi(BI)
        with override_settings(BI_HMAC_KEY="chave-a", SECRET_KEY="outra"):
            b = utentes.cifrar_bi(BI)
        self.assertEqual(a, b)

    def test_outros_documentos_tambem_usam_a_chave_propria(self):
        with override_settings(BI_HMAC_KEY="chave-a"):
            a = utentes.cifrar_documento("passaporte", "N1234567")
        with override_settings(BI_HMAC_KEY="chave-b"):
            b = utentes.cifrar_documento("passaporte", "N1234567")
        self.assertNotEqual(a, b)
