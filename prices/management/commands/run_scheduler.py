import logging
import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from prices.collection import run_due


class Command(BaseCommand):
    help = 'Проверять расписание каждые 10 секунд; не запускать второй экземпляр.'

    def handle(self, *args, **options):
        self.stdout.write('Планировщик работает. Остановка: Ctrl+C.')
        try:
            while True:
                close_old_connections()
                try:
                    run_due()
                except Exception:
                    logging.getLogger('prices').exception('scheduler iteration failed')
                time.sleep(10)
        except KeyboardInterrupt:
            self.stdout.write('Планировщик остановлен.')
