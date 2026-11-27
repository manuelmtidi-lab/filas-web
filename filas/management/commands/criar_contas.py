"""Cria uma conta por perfil (Administrador, Supervisor, Funcionário).

  python manage.py criar_contas
"""
import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

PERFIS = [
    ("Administrador", "administrador", True),
    ("Supervisor", "supervisor", False),
    ("Funcionário", "funcionario", False),
]


class Command(BaseCommand):
    help = "Cria ou actualiza uma conta para cada perfil de acesso."

    def handle(self, *args, **opcoes):
        User = get_user_model()
        for grupo_nome, sugestao, acede_admin in PERFIS:
            try:
                grupo = Group.objects.get(name=grupo_nome)
            except Group.DoesNotExist:
                raise CommandError(f"O grupo '{grupo_nome}' não existe.")

            nome = input(f"Utilizador para {grupo_nome} [{sugestao}]: ").strip() or sugestao
            senha = getpass.getpass(f"Palavra-passe de {nome}: ")
            if len(senha) < 6:
                raise CommandError("Palavra-passe curta demais (mínimo 6 caracteres).")

            user, criado = User.objects.get_or_create(username=nome)
            user.set_password(senha)
            user.is_staff = acede_admin
            user.save()
            user.groups.set([grupo])
            self.stdout.write(
                f"{'Criado' if criado else 'Actualizado'}: {nome} -> {grupo_nome}"
            )
