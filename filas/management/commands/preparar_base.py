from django.core.management.base import BaseCommand

from filas.models import PARAMETROS_PADRAO, Balcao, Parametro, Servico


class Command(BaseCommand):
    help = "Cria o serviço, os balcões e os parâmetros iniciais (pode correr-se várias vezes)."

    def handle(self, *args, **opcoes):
        Servico.objects.get_or_create(
            sigla="B",
            defaults={
                "nome": "Emissão do Bilhete de Identidade",
                "descricao": "Primeira emissão do BI.",
                "tempo_medio_inicial": 12,
            },
        )
        for n in (1, 2, 3):
            Balcao.objects.get_or_create(numero=n)
        for chave, (valor, descricao) in PARAMETROS_PADRAO.items():
            Parametro.objects.get_or_create(chave=chave, defaults={"valor": valor, "descricao": descricao})
        self.stdout.write(self.style.SUCCESS("Base preparada: 1 serviço, 3 balcões e parâmetros."))
