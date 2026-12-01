"""Testes das contas de utentes: BI cifrado, contas repetidas e limites de senhas."""
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from filas import fila, utentes
from filas.models import Balcao, PerfilUtente, Senha, SenhaRemota, Servico
from filas.utentes import ErroUtente

BI = "000123456LA041"
PALAVRA_PASSE = "Senha-forte-2026"


class BaseUtentes(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        cls.servico = Servico.objects.get(sigla="B")
        cls.balcao = Balcao.objects.get(numero=1)

    def criar(self, nome="Ana Paula Silva", email="ana@teste.ao", telefone="923456789", bi=BI):
        return utentes.criar_utente(nome, email, telefone, bi, PALAVRA_PASSE, confirmado=True)

    def dez_da_manha(self):
        return timezone.localtime().replace(hour=10, minute=0, second=0, microsecond=0)

    def pedir(self, utente):
        return utentes.emitir_para_utente(utente, self.servico, agora=self.dez_da_manha())

    def atender_proxima(self):
        atendimento = fila.chamar_proximo(self.balcao, self.servico)
        fila.iniciar_atendimento(atendimento)
        fila.concluir(atendimento)


class BiTest(BaseUtentes):
    def test_validacao(self):
        self.assertTrue(utentes.bi_valido(BI))
        self.assertTrue(utentes.bi_valido("0001 23456-la041"))
        self.assertFalse(utentes.bi_valido("12345"))
        self.assertFalse(utentes.bi_valido(""))

    def test_formatos_equivalentes_dao_o_mesmo_valor_cifrado(self):
        self.assertEqual(utentes.cifrar_bi(BI), utentes.cifrar_bi("0001 23456-la041"))
        self.assertNotEqual(utentes.cifrar_bi(BI), utentes.cifrar_bi("000123457LA041"))
        self.assertEqual(len(utentes.cifrar_bi(BI)), 64)

    def test_bi_nao_fica_guardado_em_claro(self):
        perfil = self.criar()
        self.assertNotIn(BI, perfil.bi_hash)
        for campo in ("nome", "telefone", "bi_hash"):
            self.assertNotIn(BI, getattr(perfil, campo))
        self.assertNotIn(BI, perfil.user.username + perfil.user.email)


class CadastroTest(BaseUtentes):
    def test_cria_conta_sem_perfil_de_funcionario(self):
        perfil = self.criar()
        self.assertTrue(perfil.user.is_active)
        self.assertFalse(perfil.user.is_staff)
        self.assertEqual(perfil.user.groups.count(), 0)
        self.assertEqual(PerfilUtente.objects.count(), 1)

    def test_bi_repetido_e_recusado_mesmo_com_outro_formato(self):
        self.criar()
        with self.assertRaises(ErroUtente):
            self.criar(email="outra@teste.ao", bi="0001 23456-la041")
        self.assertEqual(PerfilUtente.objects.count(), 1)

    def test_email_repetido_e_recusado(self):
        self.criar()
        with self.assertRaises(ErroUtente):
            self.criar(bi="000999999LA041", email="ANA@teste.ao")

    def test_dados_invalidos_sao_recusados(self):
        casos = [
            {"nome": "Ana"},
            {"email": "sem-arroba"},
            {"telefone": "123"},
            {"bi": "123"},
        ]
        for caso in casos:
            with self.assertRaises(ErroUtente, msg=str(caso)):
                self.criar(**caso)
        self.assertEqual(PerfilUtente.objects.count(), 0)


class LimitesTest(BaseUtentes):
    def test_emite_senha_normal_e_liga_a_conta(self):
        utente = self.criar()
        senha = self.pedir(utente)
        self.assertEqual(senha.prioridade, Senha.Prioridade.NORMAL)
        self.assertEqual(SenhaRemota.objects.get(senha=senha).utente, utente)

    def test_fora_do_horario_e_recusado(self):
        utente = self.criar()
        base = timezone.localtime()
        for hora in (7, 16):
            with self.assertRaises(ErroUtente, msg=str(hora)):
                utentes.emitir_para_utente(
                    utente, self.servico, agora=base.replace(hour=hora, minute=0)
                )
        self.assertEqual(Senha.objects.count(), 0)

    def test_so_uma_senha_activa_de_cada_vez(self):
        utente = self.criar()
        self.pedir(utente)
        with self.assertRaises(ErroUtente):
            self.pedir(utente)
        self.assertEqual(Senha.objects.count(), 1)

    def test_depois_de_atendida_pode_pedir_outra_ate_ao_limite_diario(self):
        utente = self.criar()
        for _ in range(utentes.MAX_POR_DIA):
            self.pedir(utente)
            self.atender_proxima()
        with self.assertRaises(ErroUtente):
            self.pedir(utente)
        self.assertEqual(Senha.objects.count(), utentes.MAX_POR_DIA)

    def test_limites_sao_por_conta(self):
        primeira = self.criar()
        segunda = self.criar(nome="Rui Manuel Costa", email="rui@teste.ao", bi="000777777LA041")
        self.pedir(primeira)
        self.assertIsNotNone(self.pedir(segunda))
        self.assertEqual(Senha.objects.count(), 2)
