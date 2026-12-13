from datetime import timedelta
import hashlib
import logging
import time
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from .models import CollectionRun, Offer, Observation, Schedule
from .fetching import ShopFetcher, FetchError
from .parsing import extract_price, ParseError

logger = logging.getLogger('prices')


def collect(source='manual', fetcher=None, delay=None):
    now = timezone.now()
    # A heartbeat older than 10 minutes indicates an abandoned process.
    CollectionRun.objects.filter(status='running', heartbeat_at__lt=now-timedelta(minutes=10)).update(
        status='interrupted', finished_at=now, message='Сбор прерван: нет сигнала активности более 10 минут.')
    try:
        with transaction.atomic():
            run = CollectionRun.objects.create(source=source)
    except IntegrityError:
        return None  # Another manual or scheduled collection owns the unique active slot.
    offers = list(Offer.objects.filter(active=True, product__active=True).select_related('product', 'store'))
    run.total = len(offers)
    run.save(update_fields=['total'])
    fetcher = fetcher or ShopFetcher()
    delay = settings.COLLECT_DELAY if delay is None else delay
    logger.info('run=%s source=%s started offers=%s', run.pk, source, len(offers))
    try:
        for index, offer in enumerate(offers):
            CollectionRun.objects.filter(pk=run.pk).update(heartbeat_at=timezone.now())
            data = {'offer': offer, 'run': run, 'source_url': offer.url, 'product_sku': offer.product.sku}
            try:
                html, raw = fetcher.fetch(offer.url, offer.store.domain)
                parsed = extract_price(html, offer.product.sku)
                Observation.objects.create(**data, status='ok', html_sha256=hashlib.sha256(raw).hexdigest(), **parsed)
                run.success += 1
                logger.info('run=%s sku=%s store=%s price=%s RUB', run.pk, offer.product.sku, offer.store.domain, parsed['price'])
            except (FetchError, ParseError) as error:
                Observation.objects.create(**data, status='error', error=str(error)[:400])
                run.errors += 1
                logger.warning('run=%s sku=%s store=%s error=%s', run.pk, offer.product.sku, offer.store.domain, error)
            run.heartbeat_at = timezone.now()
            run.save(update_fields=['success', 'errors', 'heartbeat_at'])
            if index < len(offers)-1 and delay:
                time.sleep(delay)
        run.status = 'completed' if not run.errors else 'partial' if run.success else 'failed'
        run.message = 'Сбор завершён.' if offers else 'Нет активных ссылок для сбора.'
    except Exception:
        run.status = 'failed'
        run.message = 'Непредвиденная ошибка сбора. Подробности в runtime/collection.log.'
        logger.exception('run=%s unexpected collection failure', run.pk)
    finally:
        run.finished_at = timezone.now()
        run.heartbeat_at = run.finished_at
        run.save()
        logger.info('run=%s finished status=%s success=%s errors=%s', run.pk, run.status, run.success, run.errors)
    return run


def run_due():
    schedule, _ = Schedule.objects.get_or_create(pk=1)
    now = timezone.now()
    Schedule.objects.filter(pk=1).update(worker_heartbeat_at=now)
    if not schedule.enabled or (schedule.next_run_at and schedule.next_run_at > now):
        return None
    run = collect('schedule')
    if run is not None:
        Schedule.objects.filter(pk=1, enabled=True).update(next_run_at=timezone.now()+timedelta(minutes=schedule.interval_minutes))
    return run
