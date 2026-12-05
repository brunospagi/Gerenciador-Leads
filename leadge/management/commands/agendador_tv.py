from django.core.management.base import BaseCommand

from leadge.tv_agenda import hora_da_vitrine, hora_das_noticias
from leadge.tv_estado import obter_config
from leadge.tv_externos import atualizar_noticias
from leadge.vitrine import atualizar_vitrine, iniciar_execucao


class Command(BaseCommand):
    help = (
        "Roda de hora em hora pelo cron. Busca as notícias e atualiza os anúncios da TV "
        "nos horários escolhidos na configuração da TV (/tv/gestao/configuracao/)."
    )

    def handle(self, *args, **options):
        config = obter_config()

        if hora_das_noticias(config):
            total = atualizar_noticias(config)
            self.stdout.write(f"Notícias: {total if total is not None else 'falhou, mantidas as anteriores'}")

        if hora_da_vitrine(config):
            execucao = iniciar_execucao(origem='CRON')
            if execucao is None:
                self.stdout.write("Anúncios: já existe uma atualização rodando.")
            else:
                resumo = atualizar_vitrine(execucao=execucao, log=lambda msg: self.stdout.write(msg))
                self.stdout.write(f"Anúncios: {resumo}")
