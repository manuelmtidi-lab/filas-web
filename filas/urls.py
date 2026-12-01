from django.urls import path

from . import views

urlpatterns = [
    path("utente/prioridade/", views.utente_prioridade, name="utente_prioridade"),
    path("prioridades/", views.prioridades, name="prioridades"),
    path("prioridades/<int:pk>/<str:accao>/", views.prioridade_decidir, name="prioridade_decidir"),
    path("utente/", views.utente_area, name="utente"),
    path("utente/registo/", views.utente_registo, name="utente_registo"),
    path("utente/confirmar/reenviar/", views.utente_reenviar_confirmacao, name="utente_reenviar_confirmacao"),
    path("utente/confirmar/<str:token>/", views.utente_confirmar, name="utente_confirmar"),
    path("utente/pedir/", views.utente_pedir, name="utente_pedir"),
    path("", views.inicio, name="inicio"),
    path("ajuda/", views.pagina_inicial, name="ajuda"),
    path("emitir/", views.emitir, name="emitir"),
    path("senha/<int:pk>/", views.senha_detalhe, name="senha"),
    path("painel/", views.painel, name="painel"),
    path("painel/dados/", views.painel_dados, name="painel_dados"),
    path("chamada/", views.painel_chamada, name="chamada"),
    path("chamada/dados/", views.painel_chamada_dados, name="chamada_dados"),
    path("balcoes/", views.balcoes_escolha, name="balcoes"),
    path("balcao/<int:numero>/", views.balcao_terminal, name="balcao"),
    path("balcao/<int:numero>/accao/", views.balcao_accao, name="balcao_accao"),
    path("supervisor/", views.supervisor, name="supervisor"),
    path("supervisor/dados/", views.supervisor_dados, name="supervisor_dados"),
    path("supervisor/prioridade/", views.supervisor_prioridade, name="supervisor_prioridade"),
    path("supervisor/prioridade/exportar/", views.supervisor_prioridade_exportar, name="supervisor_prioridade_exportar"),
    path("supervisor/horario/", views.modo_fora_horario, name="modo_horario"),
]
