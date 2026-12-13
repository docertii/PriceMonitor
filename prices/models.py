from django.db import models
from django.db.models import Q
from django.core.validators import MinValueValidator, MaxValueValidator


class Product(models.Model):
    name = models.CharField('Название', max_length=200)
    sku = models.CharField('Артикул производителя', max_length=60, unique=True)
    active = models.BooleanField('Участвует в сборе', default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f'{self.name} ({self.sku})'


class Store(models.Model):
    name = models.CharField(max_length=100)
    domain = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class Offer(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='offers')
    store = models.ForeignKey(Store, on_delete=models.PROTECT)
    url = models.URLField('Ссылка на страницу товара', max_length=1000)
    active = models.BooleanField('Собирать цену', default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['product', 'store'], name='one_offer_per_store')]
        ordering = ['store__name']


class CollectionRun(models.Model):
    source = models.CharField(max_length=20, choices=[('manual', 'Вручную'), ('schedule', 'По расписанию'), ('cli', 'Команда')])
    started_at = models.DateTimeField(auto_now_add=True)
    heartbeat_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, default='running')
    total = models.PositiveIntegerField(default=0)
    success = models.PositiveIntegerField(default=0)
    errors = models.PositiveIntegerField(default=0)
    message = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ['-started_at']
        constraints = [models.UniqueConstraint(fields=['status'], condition=Q(status='running'), name='only_one_running_collection')]


class Observation(models.Model):
    offer = models.ForeignKey(Offer, on_delete=models.PROTECT, related_name='observations')
    run = models.ForeignKey(CollectionRun, on_delete=models.PROTECT, related_name='observations')
    collected_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=[('ok', 'Получена цена'), ('error', 'Ошибка')])
    price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    currency = models.CharField(max_length=3, default='RUB')
    availability = models.CharField(max_length=50, blank=True)
    # Preserve the source and identity even if the offer's URL/name is edited later.
    source_url = models.URLField(max_length=1000)
    product_sku = models.CharField(max_length=60)
    page_title = models.CharField(max_length=300, blank=True)
    method = models.CharField(max_length=40, blank=True)
    html_sha256 = models.CharField(max_length=64, blank=True)
    error = models.CharField(max_length=400, blank=True)

    class Meta:
        ordering = ['-collected_at', '-id']
        indexes = [models.Index(fields=['offer', 'status', 'collected_at'])]
        constraints = [models.CheckConstraint(condition=(Q(status='ok', price__gt=0, price__isnull=False) | Q(status='error', price__isnull=True)), name='price_only_on_success')]

    @property
    def availability_label(self):
        return {'InStock': 'В наличии', 'OutOfStock': 'Нет в наличии', 'PreOrder': 'Предзаказ',
                'BackOrder': 'Под заказ', 'Discontinued': 'Снят с продажи',
                'LimitedAvailability': 'Ограниченное наличие'}.get(self.availability, 'Наличие не определено')


class Schedule(models.Model):
    enabled = models.BooleanField('Автоматический сбор', default=False)
    interval_minutes = models.PositiveIntegerField('Интервал, минут', default=360,
        validators=[MinValueValidator(60), MaxValueValidator(10080)])
    next_run_at = models.DateTimeField(null=True, blank=True)
    worker_heartbeat_at = models.DateTimeField(null=True, blank=True)
