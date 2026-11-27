from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("filas", "0005_senha_letra")]

    operations = [
        migrations.AddField(
            model_name="senha",
            name="prioridade_confirmada",
            field=models.BooleanField(
                default=True,
                help_text="Falso quando a prioridade foi escolhida no terminal e ainda falta o funcionário confirmar.",
            ),
        ),
    ]
