import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase, SimpleTestCase, Client
from django.core.management import call_command
from django.utils import timezone
from .parsing import extract_price, normalize_price, ParseError
from .fetching import validate_url, FetchError, ShopFetcher
from .models import Product, Store, Offer, Observation, CollectionRun, Schedule
from .collection import collect, run_due
from .analysis import historical_minimum
from .forms import ProductForm, OfferForm, ScheduleForm


def page(sku='32831000', price='12000', currency='RUB'):
    data = {'@type': 'Product', 'sku': sku, 'offers': {'price': price, 'priceCurrency': currency}}
    return f'<h1>GROHE {sku}</h1><del>25000</del><script type="application/ld+json">{json.dumps(data)}</script>'


class ParserTests(SimpleTestCase):
    def test_jsonld_ignores_old_price(self):
        self.assertEqual(extract_price(page(), '32831000')['price'], Decimal('12000'))

    def test_microdata(self):
        html = '<h1>GROHE 32831000</h1><meta itemprop="price" content="12 345,67"><meta itemprop="priceCurrency" content="RUB">'
        self.assertEqual(extract_price(html, '32831000')['price'], Decimal('12345.67'))

    def test_wrong_sku(self):
        with self.assertRaises(ParseError): extract_price(page(), '23756000')

    def test_sku_suffix_is_different_product(self):
        with self.assertRaises(ParseError): extract_price(page('32831000/UA'), '32831000')

    def test_challenge_is_not_price(self):
        with self.assertRaises(ParseError): extract_price('<h1>Проверяем браузер</h1>12000', '32831000')

    def test_currency_rejected(self):
        with self.assertRaises(ParseError): extract_price(page(currency='USD'), '32831000')

    def test_ambiguous_prices_rejected(self):
        with self.assertRaises(ParseError): extract_price(page()+page(price='13000'), '32831000')

    def test_invalid_prices(self):
        for value in ('0', '-1', 'NaN', 'Infinity', '12.345', '1000000000', 'от 500'):
            with self.subTest(value=value), self.assertRaises(ParseError): normalize_price(value)

    def test_nbsp_and_comma(self):
        self.assertEqual(normalize_price('12\u00a0345,90'), Decimal('12345.90'))

    def test_recommendations_not_selected(self):
        html = page()+page('other', '1')
        self.assertEqual(extract_price(html, '32831000')['price'], Decimal('12000'))


class UrlTests(SimpleTestCase):
    def test_allowed(self):
        self.assertEqual(validate_url('https://entero.ru/item/1', 'entero.ru'), 'https://entero.ru/item/1')

    def test_unsafe_urls_rejected(self):
        for url in ('http://entero.ru/a', 'https://localhost/a', 'https://entero.ru.evil.com/a',
                    'https://user:pass@entero.ru/a', 'https://entero.ru:22/a', 'https://entero.ru/a?q=1'):
            with self.subTest(url=url), self.assertRaises(FetchError): validate_url(url, 'entero.ru')

    @patch('prices.fetching.socket.getaddrinfo', return_value=[(2, 1, 6, '', ('127.0.0.1', 443))])
    def test_private_dns_rejected(self, mock):
        with self.assertRaises(FetchError): validate_url('https://entero.ru/a', 'entero.ru', resolve=True)

    @patch('prices.fetching.download', return_value=('User-agent: *\nDisallow: /item/', b''))
    def test_robots_disallow(self, mock):
        with self.assertRaises(FetchError): ShopFetcher().fetch('https://entero.ru/item/1', 'entero.ru')
        self.assertEqual(mock.call_count, 1)


class AppTests(TestCase):
    def setUp(self):
        call_command('seed_catalog', verbosity=0)
        self.product = Product.objects.get(sku='32831000')

    @staticmethod
    def fetcher(fail=False):
        class Fake:
            def fetch(self, url, domain):
                offer = Offer.objects.select_related('product').get(url=url)
                if fail and domain == 'entero.ru': raise FetchError('HTTP 503: test')
                html = page(offer.product.sku)
                return html, html.encode()
        return Fake()

    def test_seed_idempotent(self):
        call_command('seed_catalog', verbosity=0)
        self.assertEqual((Product.objects.count(), Store.objects.count(), Offer.objects.count()), (3, 3, 9))

    def test_all_pages_render(self):
        for url in ('/', '/history/', '/history/?product=1&status=ok', '/schedule/', '/products/new/',
                    '/products/1/', '/products/1/edit/', '/products/1/offers/new/', '/products/1/offers/1/'):
            with self.subTest(url=url): self.assertEqual(self.client.get(url).status_code, 200)

    def test_collection_creates_nine_observations(self):
        run = collect(fetcher=self.fetcher(), delay=0)
        self.assertEqual((run.status, run.success, run.errors), ('completed', 9, 0))
        self.assertEqual(Observation.objects.count(), 9)
        self.assertTrue(all(o.html_sha256 and o.source_url for o in Observation.objects.all()))

    def test_failures_preserve_previous_history(self):
        collect(fetcher=self.fetcher(), delay=0)
        run = collect(fetcher=self.fetcher(True), delay=0)
        self.assertEqual((run.status, run.success, run.errors), ('partial', 6, 3))
        self.assertEqual(Observation.objects.count(), 18)
        self.assertEqual(Observation.objects.filter(status='error', price__isnull=True).count(), 3)
        self.assertEqual(historical_minimum(self.product)['price'], Decimal('12000'))

    def test_active_run_excludes_second(self):
        CollectionRun.objects.create()
        self.assertIsNone(collect(fetcher=self.fetcher(), delay=0))
        self.assertEqual(Observation.objects.count(), 0)

    def test_stale_run_recovered(self):
        old = CollectionRun.objects.create()
        CollectionRun.objects.filter(pk=old.pk).update(heartbeat_at=timezone.now()-timedelta(minutes=11))
        self.assertEqual(collect(fetcher=self.fetcher(), delay=0).success, 9)
        old.refresh_from_db()
        self.assertEqual(old.status, 'interrupted')

    def test_inactive_product_skipped(self):
        self.product.active = False
        self.product.save()
        self.assertEqual(collect(fetcher=self.fetcher(), delay=0).total, 6)

    def test_historical_minimum_and_ties(self):
        collect(fetcher=self.fetcher(), delay=0)
        self.assertEqual(len(historical_minimum(self.product)['stores'].split(', ')), 3)
        first = Observation.objects.filter(offer__product=self.product).first()
        first.price = Decimal('9000'); first.save()
        collect(fetcher=self.fetcher(), delay=0)
        minimum = historical_minimum(self.product)
        self.assertEqual(minimum['price'], Decimal('9000'))
        self.assertEqual(minimum['stores'], first.offer.store.name)

    def test_no_prices_no_minimum(self):
        self.assertIsNone(historical_minimum(self.product))

    def test_collect_requires_post_and_csrf(self):
        self.assertEqual(self.client.get('/collect/').status_code, 405)
        self.assertEqual(Client(enforce_csrf_checks=True).post('/collect/').status_code, 403)

    @patch('prices.views.collect')
    def test_manual_post_calls_collector(self, mock):
        mock.return_value = None
        self.assertEqual(self.client.post('/collect/').status_code, 302)
        mock.assert_called_once_with('manual')

    def test_product_create_and_edit(self):
        self.assertEqual(self.client.post('/products/new/', {'name': 'Товар', 'sku': 'ABC', 'active': 'on'}).status_code, 302)
        p = Product.objects.get(sku='ABC')
        self.client.post(f'/products/{p.pk}/edit/', {'name': 'Новый', 'sku': 'ABC'})
        p.refresh_from_db(); self.assertEqual(p.name, 'Новый'); self.assertFalse(p.active)

    def test_sku_history_cannot_be_reassigned(self):
        form = ProductForm({'name': 'GROHE', 'sku': 'OTHER', 'active': True}, instance=self.product)
        self.assertFalse(form.is_valid()); self.assertIn('sku', form.errors)

    def test_duplicate_offer_rejected(self):
        offer = self.product.offers.first()
        form = OfferForm({'store': offer.store_id, 'url': offer.url, 'active': True}, product=self.product)
        self.assertFalse(form.is_valid())

    def test_schedule_interval_validation(self):
        self.assertFalse(ScheduleForm({'enabled': True, 'interval_minutes': 1}).is_valid())
        self.assertTrue(ScheduleForm({'enabled': True, 'interval_minutes': 60}).is_valid())

    @patch('prices.collection.collect')
    def test_schedule_off_and_future_do_not_collect(self, mock):
        run_due(); mock.assert_not_called()
        Schedule.objects.filter(pk=1).update(enabled=True, next_run_at=timezone.now()+timedelta(hours=1))
        run_due(); mock.assert_not_called()

    @patch('prices.collection.collect')
    def test_schedule_due_advances_next_run(self, mock):
        Schedule.objects.filter(pk=1).update(enabled=True, next_run_at=timezone.now()-timedelta(minutes=1))
        run_due(); mock.assert_called_once_with('schedule')
        self.assertGreater(Schedule.objects.get(pk=1).next_run_at, timezone.now())

    @patch('prices.collection.collect', return_value=None)
    def test_busy_schedule_keeps_due_time(self, mock):
        due = timezone.now()-timedelta(minutes=1)
        Schedule.objects.filter(pk=1).update(enabled=True, next_run_at=due)
        run_due()
        self.assertEqual(Schedule.objects.get(pk=1).next_run_at, due)
