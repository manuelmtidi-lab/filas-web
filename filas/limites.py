"""Limite de pedidos no terminal público (sem login), para um script não encher a fila de senhas."""
from django.core.cache import cache

from .models import parametro

JANELA_SEGUNDOS = 600  # 10 minutos


def excedeu_limite_terminal(request):
    """Conta um pedido de senha deste endereço IP e diz se já passou o limite (parâmetro limite_terminal).

    Notas:
    - o funcionário com login não conta (quem atende no balcão pode emitir muitas senhas);
    - o contador está na cache do Django; com vários processos, o limite é por processo (aproximado);
    - atrás de um proxy (Nginx), REMOTE_ADDR é o do proxy: configura-o para passar o IP real antes
      de contares com este limite por cliente.
    """
    if getattr(request.user, "is_authenticated", False):
        return False
    limite = parametro("limite_terminal")
    if not limite:  # 0 = sem limite
        return False
    chave = f"filas:terminal:{request.META.get('REMOTE_ADDR', '')}"
    if cache.add(chave, 1, JANELA_SEGUNDOS):
        return False
    try:
        total = cache.incr(chave)
    except ValueError:  # a chave expirou entre o add e o incr
        cache.set(chave, 1, JANELA_SEGUNDOS)
        total = 1
    return total > limite
