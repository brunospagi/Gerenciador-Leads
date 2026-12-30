from django.db import migrations


def cifrar_existentes(apps, schema_editor):
    from credenciais.cripto import cifrar, esta_cifrada

    Credencial = apps.get_model('credenciais', 'Credencial')
    for c in Credencial.objects.all():
        if c.senha and not esta_cifrada(c.senha):
            c.senha = cifrar(c.senha)
            c.save(update_fields=['senha'])


def decifrar_existentes(apps, schema_editor):
    from credenciais.cripto import decifrar, esta_cifrada

    Credencial = apps.get_model('credenciais', 'Credencial')
    for c in Credencial.objects.all():
        if esta_cifrada(c.senha):
            aberta = decifrar(c.senha)
            if aberta is not None:
                c.senha = aberta
                c.save(update_fields=['senha'])


class Migration(migrations.Migration):

    dependencies = [
        ('credenciais', '0002_senha_cifrada_pin_uso'),
    ]

    operations = [
        migrations.RunPython(cifrar_existentes, decifrar_existentes),
    ]
