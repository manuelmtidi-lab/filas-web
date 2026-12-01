"""Avisos por email: emitida, quase a ser chamado e chamada."""
from unittest.mock import patch

from django.core import mail

from filas import avisos, fila
from filas.models import Atendimento, AvisoEmail
from filas.test_utentes import BaseUtentes


class AvisosTest(BaseUtentes):
    def setUp(self):
        self.utente = self.criar()

    def emitir_remota(self):
        with self.captureOnCommitCallbacks(execute=True):
            return self.pedir(self.utente)

    def chamar(self):
        with self.captureOnCommitCallbacks(execute=True):
            return fila.chamar_proximo(self.balcao, self.servico)

    def tipos(self):
        return set(AvisoEmail.objects.values_list("tipo", flat=True))

    def test_emitida_envia_email_para_o_utente(self):
        senha = self.emitir_remota()
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ana@teste.ao"])
        self.assertIn(senha.codigo, mail.outbox[0].subject)
        self.assertEqual(AvisoEmail.objects.get().estado, AvisoEmail.Estado.ENVIADO)

    def test_chamada_avisa_com_o_balcao(self):
        self.emitir_remota()
        mail.outbox.clear()
        self.chamar()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Balcão 1", mail.outbox[0].subject)
        self.assertIn("chamada", self.tipos())

    def test_quase_a_ser_chamado_so_avisa_uma_vez(self):
        for _ in range(4):
            fila.emitir_senha(self.servico)  # B001 a B004, sem conta
        self.emitir_remota()  # B005
        mail.outbox.clear()
        self.chamar()  # B001: faltam 3 à frente da B005
        self.assertEqual([m.subject for m in mail.outbox], ["Senha B005: faltam 3 pessoas"])
        self.chamar_e_concluir()
        self.assertEqual(AvisoEmail.objects.filter(tipo="proxima").count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def chamar_e_concluir(self):
        atendimento = Atendimento.objects.filter(balcao=self.balcao).latest("chamada_em")
        fila.marcar_ausente(atendimento)
        self.chamar()

    def test_senha_sem_conta_nao_envia(self):
        fila.emitir_senha(self.servico)
        self.chamar()
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(AvisoEmail.objects.count(), 0)

    def test_falha_no_envio_nao_impede_o_atendimento(self):
        senha = self.emitir_remota()
        mail.outbox.clear()
        with patch("filas.avisos.send_mail", side_effect=OSError("sem rede")):
            atendimento = self.chamar()
        self.assertEqual(atendimento.senha.pk, senha.pk)
        self.assertEqual(AvisoEmail.objects.get(tipo="chamada").estado, AvisoEmail.Estado.FALHOU)

    def test_nao_repete_o_mesmo_aviso(self):
        self.emitir_remota()
        atendimento = self.chamar()
        mail.outbox.clear()
        avisos.apos_chamada(atendimento.pk)
        self.assertEqual(len(mail.outbox), 0)
