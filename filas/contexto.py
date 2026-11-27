from .perfis import perfil


def perfil_actual(request):
    if getattr(request, "user", None) and request.user.is_authenticated:
        return {"perfil_actual": perfil(request)}
    return {}
