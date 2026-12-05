from django.core.management.base import BaseCommand

from leadge.vitrine import atualizar_vitrine, iniciar_execucao


class Command(BaseCommand):
    help = (
        "Atualiza os anúncios dos veículos da TV: busca o estoque no site e gera "
        "com o Gemini o texto só dos veículos novos ou que mudaram."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--sem-site', action='store_true',
            help='Não busca o estoque no site; só gera os textos que faltam.',
        )
        parser.add_argument(
            '--forcar', action='store_true',
            help='Gera de novo o texto de todos os veículos, mesmo sem mudança.',
        )

    def handle(self, *args, **options):
        execucao = iniciar_execucao(origem='CRON')
        if execucao is None:
            self.stdout.write(self.style.WARNING("Já existe uma atualização rodando; nada a fazer."))
            return
        resumo = atualizar_vitrine(
            execucao=execucao,
            sincronizar=not options['sem_site'],
            forcar=options['forcar'],
            log=lambda msg: self.stdout.write(msg),
        )
        self.stdout.write(self.style.SUCCESS(f"Concluído: {resumo}"))
