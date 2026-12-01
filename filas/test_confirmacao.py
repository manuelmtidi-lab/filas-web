"""Confirmação do email e cadastro com documento alternativo ao BI."""
from unittest.mock import patch

from django.core import mail
from django.urls import reverse

from filas import confirmacao, utentes
from filas.models import PerfilUtente, Senha
from filas.test_utentes import BaseUtentes
from filas.test_utentes_vistas import PALAVRA_PASSE, BaseVistasUtente


class ConfirmacaoTest(BaseVistasUtente):
    def dados(self, **extra):
        base = {
            "nome": "Rui Manuel Costa", "email": "rui@teste.ao", "telefone": "921000111",
            "tipo_documento": "certidao", "bi": "12345/2000",
            "password1": PALAVRA_PASSE, "password2": PALAVRA_PASSE,
        }
        base.update(extra)
        return base

    def registar(self, **extra):
        self.client.post(reverse("utente_registo"), self.dados(**extra))
        return PerfilUtente.objects.get(user__email=extra.get("email", "rui@teste.ao"))

    def test_registo_envia_o_link_e_a_conta_fica_por_confirmar(self):
        perfil = self.registar()
        self.assertFalse(perfil.email_confirmado)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["rui@teste.ao"])
        self.assertIn("/utente/confirmar/", mail.outbox[0].body)
        self.assertContains(self.client.get(reverse("utente")), "Confirme o seu email")

    def test_sem_confirmar_nao_pede_senha(self):
        perfil = self.registar()
        with self.assertRaises(utentes.ErroUtente):
            utentes.emitir_para_utente(perfil, self.servico)

    def test_link_confirma_a_conta(self):
        perfil = self.registar()
        resposta = self.client.get(reverse("utente_confirmar", args=[confirmacao.gerar_token(perfil)]), follow=True)
        self.assertContains(resposta, "Email confirmado")
        perfil.refresh_from_db()
        self.assertTrue(perfil.email_confirmado)

    def test_link_invalido_nao_confirma(self):
        perfil = self.registar()
        resposta = self.client.get(reverse("utente_confirmar", args=["lixo"]), follow=True)
        self.assertContains(resposta, "inválido")
        perfil.refresh_from_db()
        self.assertFalse(perfil.email_confirmado)

    def test_link_expirado_nao_confirma(self):
        perfil = self.registar()
        token = confirmacao.gerar_token(perfil)
        with patch("filas.confirmacao.VALIDADE", -1):
            self.assertIsNone(confirmacao.ler_token(token))

    def test_link_deixa_de_valer_se_o_email_mudar(self):
        perfil = self.registar()
        token = confirmacao.gerar_token(perfil)
        perfil.user.email = "outro@teste.ao"
        perfil.user.save()
        self.assertIsNone(confirmacao.ler_token(token))

    def test_reenviar_respeita_o_intervalo(self):
        self.registar()
        mail.outbox.clear()
        url = reverse("utente_reenviar_confirmacao")
        self.client.post(url)
        self.assertEqual(len(mail.outbox), 0)  # acabou de receber um
        sessao = self.client.session
        sessao["confirmacao_enviada"] = 0
        sessao.save()
        self.client.post(url)
        self.assertEqual(len(mail.outbox), 1)

    def test_falha_no_envio_nao_impede_o_registo(self):
        with patch("filas.confirmacao.send_mail", side_effect=OSError("sem rede")):
            perfil = self.registar()
        self.assertFalse(perfil.email_confirmado)
        self.assertContains(self.client.get(reverse("utente")), "Confirme o seu email")


class DocumentoTest(BaseUtentes):
    def test_documento_alternativo_ao_bi(self):
        perfil = utentes.criar_utente(
            "Rui Manuel Costa", "rui@teste.ao", "921000111", "12345/2000", PALAVRA_PASSE,
            tipo_documento="certidao",
        )
        self.assertEqual(perfil.tipo_documento, "certidao")
        self.assertNotIn("12345", perfil.bi_hash)

    def test_o_tipo_faz_parte_da_cifra(self):
        self.assertNotEqual(utentes.cifrar_documento("certidao", "12345/2000"), utentes.cifrar_documento("cedula", "12345/2000"))
        self.assertEqual(utentes.cifrar_documento("bi", "000123456LA041"), utentes.cifrar_bi("000123456LA041"))

    def test_nao_repete_o_mesmo_documento(self):
        utentes.criar_utente("Rui Manuel Costa", "rui@teste.ao", "921000111", "12345/2000", PALAVRA_PASSE, tipo_documento="certidao")
        with self.assertRaises(utentes.ErroUtente):
            utentes.criar_utente("Rita Manuel Costa", "rita@teste.ao", "921000222", "12345/2000", PALAVRA_PASSE, tipo_documento="certidao")

    def test_tipo_ou_numero_invalidos(self):
        for tipo, numero in (("inventado", "12345/2000"), ("certidao", "12"), ("bi", "12345")):
            with self.assertRaises(utentes.ErroUtente):
                utentes.criar_utente("Rui Manuel Costa", "rui@teste.ao", "921000111", numero, PALAVRA_PASSE, tipo_documento=tipo)

    def test_prioridade_valida_com_o_documento_da_conta(self):
        perfil = utentes.criar_utente(
            "Rui Manuel Costa", "rui@teste.ao", "921000111", "12345/2000", PALAVRA_PASSE,
            tipo_documento="certidao", confirmado=True,
        )
        funcionario = self.criar(email="f@teste.ao", bi="000999999LA041").user
        pedido = utentes.pedir_prioridade(perfil, Senha.Prioridade.GRAVIDA)
        with self.assertRaises(utentes.ErroUtente):
            utentes.decidir_pedido(pedido, funcionario, True, bi="99999/2000")
        utentes.decidir_pedido(pedido, funcionario, True, bi="12345/2000")
        pedido.refresh_from_db()
        self.assertEqual(pedido.estado, "validado")

