from django.core.management.base import BaseCommand

from leadge.tv_estado import obter_config
from leadge.tv_externos import atualizar_noticias


class Command(BaseCommand):
    help = "Busca as manchetes do UOL e do g1 (RSS) para a barra de notícias da TV."

    def handle(self, *args, **options):
        config = obter_config()
        total = atualizar_noticias(config)
        if total is None:
            self.stdout.write(self.style.WARNING("Não foi possível buscar as notícias; a TV mantém as da última vez."))
        else:
            self.stdout.write(self.style.SUCCESS(f"{total} manchetes salvas ({config.get_editoria_noticias_display()})."))
