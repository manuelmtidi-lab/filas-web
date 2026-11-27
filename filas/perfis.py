"""Perfis: Administrador, Supervisor e Funcionário (grupos criados na migração 0002_grupos)."""
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def perfil(request):
    if not hasattr(request, "_perfil"):
        user = request.user
        nomes = set(user.groups.values_list("name", flat=True))
        if user.is_superuser or "Administrador" in nomes:
            request._perfil = "administrador"
        elif "Supervisor" in nomes:
            request._perfil = "supervisor"
        elif "Funcionário" in nomes:
            request._perfil = "funcionario"
        else:
            request._perfil = "nenhum"
    return request._perfil


def exigir(*perfis):
    """Login obrigatório e perfil dentro da lista; caso contrário, 403."""

    def decorador(view):
        @login_required
        @wraps(view)
        def interna(request, *args, **kwargs):
            if perfil(request) not in perfis:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return interna

    return decorador


ATENDER = ("administrador", "supervisor", "funcionario")
SUPERVISIONAR = ("administrador", "supervisor")
GERIR = ("administrador",)
