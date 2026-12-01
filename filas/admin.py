from django.contrib import admin

from .models import Actividade, AvisoEmail, Atendimento, Balcao, Parametro, Senha, Servico


@admin.register(Servico)
class ServicoAdmin(admin.ModelAdmin):
    list_display = ("nome", "sigla", "tempo_medio_inicial", "activo")


@admin.register(Balcao)
class BalcaoAdmin(admin.ModelAdmin):
    list_display = ("__str__", "funcionario", "activo")


@admin.register(Senha)
class SenhaAdmin(admin.ModelAdmin):
    list_display = ("codigo", "dia", "prioridade", "estado", "criada_em")
    list_filter = ("dia", "estado", "prioridade", "servico")


@admin.register(Atendimento)
class AtendimentoAdmin(admin.ModelAdmin):
    list_display = ("senha", "balcao", "funcionario", "chamada_em", "inicio_em", "fim_em")
    list_filter = ("balcao",)


@admin.register(Parametro)
class ParametroAdmin(admin.ModelAdmin):
    list_display = ("chave", "valor", "descricao")


admin.site.register(Actividade)


@admin.register(AvisoEmail)
class AvisoEmailAdmin(admin.ModelAdmin):
    list_display = ("senha", "tipo", "estado", "criado_em")
    list_filter = ("tipo", "estado")

from . import admin_utilizadores  # noqa: E402,F401
