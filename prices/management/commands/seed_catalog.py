from django.core.management.base import BaseCommand
from prices.models import Store, Product, Offer, Schedule
from prices.catalog import STORES, PRODUCTS


class Command(BaseCommand):
    help = 'Добавить 3 магазина и 3 товара со ссылками; существующие записи не менять.'

    def handle(self, *args, **options):
        stores = [Store.objects.get_or_create(domain=domain, defaults={'name': name})[0] for name, domain in STORES]
        for item in PRODUCTS:
            product, _ = Product.objects.get_or_create(sku=item['sku'], defaults={'name': item['name']})
            for store, url in zip(stores, item['urls']):
                Offer.objects.get_or_create(product=product, store=store, defaults={'url': url})
        Schedule.objects.get_or_create(pk=1)
        self.stdout.write('Каталог готов: 3 магазина, 3 товара, 9 ссылок. Цены не подставляются — нужен сбор.')
