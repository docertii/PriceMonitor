from django.core.management.base import BaseCommand
from prices.collection import collect


class Command(BaseCommand):
    help = 'Собрать цены по активным ссылкам.'

    def handle(self, *args, **options):
        run = collect('cli')
        self.stdout.write(f'Сбор #{run.pk}: {run.success}/{run.total}, ошибок {run.errors}.' if run else 'Сбор уже выполняется.')
