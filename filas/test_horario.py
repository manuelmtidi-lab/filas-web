"""Testes do modo fora de horário: só o administrador o liga, e a mudança fica registada."""
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from filas import utentes
from filas.models import Actividade, Parametro, Senha, Servico, parametro
from filas.utentes import ErroUtente

PALAVRA_PASSE = "Senha-forte-2026"


class HorarioDoUtente(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        cls.servico = Servico.objects.get(sigla="B")
        cls.utente = utentes.criar_utente("Ana Paula Silva", "ana@teste.ao", "923456789", "000123456LA041", PALAVRA_PASSE, confirmado=True)
        cls.noite = timezone.localtime().replace(hour=22, minute=0, second=0, microsecond=0)

    def test_fora_de_horas_e_recusado_por_omissao(self):
        with self.assertRaises(ErroUtente):
            utentes.emitir_para_utente(self.utente, self.servico, agora=self.noite)

    def test_com_o_modo_ligado_aceita_fora_de_horas(self):
        Parametro.objects.update_or_create(chave="fora_de_horario", defaults={"valor": 1})
        senha = utentes.emitir_para_utente(self.utente, self.servico, agora=self.noite)
        self.assertEqual(senha.estado, Senha.Estado.ESPERA)


class ModoHorarioVista(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("preparar_base", verbosity=0)
        Utilizador = get_user_model()
        cls.admin = Utilizador.objects.create_superuser("admin@teste.ao", "admin@teste.ao", PALAVRA_PASSE)
        cls.supervisor = Utilizador.objects.create_user("sup@teste.ao", "sup@teste.ao", PALAVRA_PASSE)
        cls.supervisor.groups.add(Group.objects.get(name="Supervisor"))

    def test_administrador_liga_e_desliga_e_fica_registado(self):
        self.client.force_login(self.admin)
        resposta = self.client.post(reverse("modo_horario"), {"estado": "ligar"})
        self.assertRedirects(resposta, reverse("supervisor"))
        self.assertEqual(parametro("fora_de_horario"), 1)
        self.client.post(reverse("modo_horario"), {"estado": "desligar"})
        self.assertEqual(parametro("fora_de_horario"), 0)
        self.assertEqual(Actividade.objects.filter(acao="modo_fora_horario").count(), 2)

    def test_supervisor_nao_pode_ligar(self):
        self.client.force_login(self.supervisor)
        resposta = self.client.post(reverse("modo_horario"), {"estado": "ligar"})
        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(parametro("fora_de_horario"), 0)

    def test_anonimo_vai_para_o_login(self):
        resposta = self.client.post(reverse("modo_horario"), {"estado": "ligar"})
        self.assertEqual(resposta.status_code, 302)
        self.assertIn("login", resposta.url)

    def test_so_aceita_post(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("modo_horario")).status_code, 405)
