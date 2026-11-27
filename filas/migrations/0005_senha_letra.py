from django.db import migrations, models


def preencher(apps, schema_editor):
    """As senhas já existentes ficam com a sigla do serviço (os códigos antigos não mudam)."""
    Servico = apps.get_model("filas", "Servico")
    Senha = apps.get_model("filas", "Senha")
    for servico in Servico.objects.all():
        Senha.objects.filter(servico=servico).update(letra=servico.sigla)


class Migration(migrations.Migration):
    dependencies = [("filas", "0004_pedidoprioridade")]

    operations = [
        migrations.AddField(
            model_name="senha",
            name="letra",
            field=models.CharField(
                blank=True, default="", max_length=3,
                help_text="Prefixo da senha: P nas prioritárias, a sigla do serviço nas restantes.",
            ),
        ),
        migrations.RunPython(preencher, migrations.RunPython.noop),
        migrations.RemoveConstraint(model_name="senha", name="senha_unica_por_servico_e_dia"),
        migrations.AddConstraint(
            model_name="senha",
            constraint=models.UniqueConstraint(
                fields=("servico", "dia", "letra", "numero"), name="senha_unica_por_servico_dia_letra"
            ),
        ),
    ]
