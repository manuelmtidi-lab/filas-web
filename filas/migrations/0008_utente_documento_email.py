from django.db import migrations, models


def confirmar_existentes(apps, schema_editor):
    """As contas criadas antes desta regra ficam com o email confirmado."""
    apps.get_model("filas", "PerfilUtente").objects.update(email_confirmado=True)


class Migration(migrations.Migration):
    dependencies = [("filas", "0007_avisoemail")]

    operations = [
        migrations.AddField(
            model_name="perfilutente",
            name="tipo_documento",
            field=models.CharField(
                choices=[
                    ("certidao", "Certidão de nascimento"), ("cedula", "Cédula pessoal"),
                    ("bi", "Bilhete de Identidade"), ("passaporte", "Passaporte"), ("outro", "Outro documento"),
                ],
                default="bi", max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="perfilutente",
            name="email_confirmado",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(confirmar_existentes, migrations.RunPython.noop),
    ]
