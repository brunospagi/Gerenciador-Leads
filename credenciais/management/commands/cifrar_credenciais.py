from django.core.management.base import BaseCommand

from credenciais.cripto import decifrar, esta_cifrada, recifrar, cifrar
from credenciais.models import Credencial


class Command(BaseCommand):
    help = "Cifra senhas ainda em texto puro e recifra as demais com a chave principal (CREDENCIAIS_CHAVE)."

    def handle(self, *args, **opts):
        ok = falhas = 0
        for c in Credencial.objects.all():
            if esta_cifrada(c.senha):
                if decifrar(c.senha) is None:
                    falhas += 1
                    self.stderr.write(f"Não consegui decifrar: {c.nome} (id {c.pk}) — chave errada?")
                    continue
                novo = recifrar(c.senha)
            else:
                novo = cifrar(c.senha)
            Credencial.objects.filter(pk=c.pk).update(senha=novo)
            ok += 1
        self.stdout.write(self.style.SUCCESS(f"{ok} credencial(is) cifrada(s). Falhas: {falhas}."))
