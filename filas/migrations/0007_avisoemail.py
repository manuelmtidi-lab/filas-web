import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("filas", "0006_senha_prioridade_confirmada")]

    operations = [
        migrations.CreateModel(
            name="AvisoEmail",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("tipo", models.CharField(
                    choices=[("emitida", "Senha emitida"), ("proxima", "Quase a ser chamado"), ("chamada", "Chamada")],
                    max_length=10,
                )),
                ("estado", models.CharField(
                    choices=[("enviado", "Enviado"), ("falhou", "Falhou")], default="falhou", max_length=10,
                )),
                ("criado_em", models.DateTimeField(auto_now_add=True)),
                ("senha", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="avisos", to="filas.senha",
                )),
            ],
            options={
                "verbose_name": "aviso por email",
                "verbose_name_plural": "avisos por email",
                "ordering": ["-criado_em"],
                "constraints": [
                    models.UniqueConstraint(fields=("senha", "tipo"), name="um_aviso_por_senha_e_tipo"),
                ],
            },
        ),
    ]
