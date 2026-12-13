from datetime import timedelta
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_GET, require_http_methods
from .models import Product, Store, Offer, Observation, CollectionRun, Schedule
from .forms import ProductForm, OfferForm, ScheduleForm
from .analysis import product_summary
from .collection import collect


@require_GET
def dashboard(request):
    products = Product.objects.all()
    return render(request, 'prices/dashboard.html', {
        'cards': [product_summary(product) for product in products],
        'store_count': Store.objects.count(), 'observation_count': Observation.objects.filter(status='ok').count(),
        'last_run': CollectionRun.objects.first(), 'running': CollectionRun.objects.filter(status='running').exists(),
    })


@require_http_methods(['GET', 'POST'])
def product_edit(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    form = ProductForm(request.POST if request.method == 'POST' else None, instance=product)
    if request.method == 'POST' and form.is_valid():
        saved = form.save()
        messages.success(request, 'Товар сохранён. Добавьте или проверьте ссылки магазинов.')
        return redirect('product_detail', pk=saved.pk)
    return render(request, 'prices/form.html', {'form': form, 'title': 'Редактировать товар' if product else 'Добавить товар', 'hint': 'Сопоставляйте одну модель, артикул, цвет и комплектацию. Снятие флажка отключает сбор, но сохраняет историю.'})


@require_GET
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    return render(request, 'prices/product.html', {**product_summary(product),
        'history': product.offers.values_list('id', flat=True),
        'observations': Observation.objects.filter(offer__product=product).select_related('offer__store')[:30]})


@require_http_methods(['GET', 'POST'])
def offer_edit(request, product_pk, pk=None):
    product = get_object_or_404(Product, pk=product_pk)
    offer = get_object_or_404(Offer, pk=pk, product=product) if pk else None
    form = OfferForm(request.POST if request.method == 'POST' else None, instance=offer, product=product)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Ссылка сохранена. Старые наблюдения сохраняют прежний адрес страницы.')
        return redirect('product_detail', pk=product.pk)
    return render(request, 'prices/form.html', {'form': form, 'title': 'Ссылка на товар', 'hint': f'{product}. Поддерживаются три выбранных магазина. Вставьте прямой HTTPS-адрес карточки без параметров после знака вопроса.'})


@require_POST
def collect_now(request):
    run = collect('manual')
    if run is None:
        messages.warning(request, 'Другой сбор уже выполняется. Дождитесь его завершения.')
    elif run.errors or run.status == 'failed':
        messages.warning(request, f'Сбор #{run.pk}: получено {run.success} из {run.total} цен, ошибок {run.errors}. Подробности в журнале.')
    else:
        messages.success(request, f'Сбор #{run.pk} завершён: получено {run.success} из {run.total} цен.')
    return redirect('dashboard')


@require_GET
def history(request):
    rows = Observation.objects.select_related('offer__product', 'offer__store', 'run')
    product = request.GET.get('product', '')
    status = request.GET.get('status', '')
    if product.isdigit():
        rows = rows.filter(offer__product_id=int(product))
    if status in ('ok', 'error'):
        rows = rows.filter(status=status)
    return render(request, 'prices/history.html', {'page': Paginator(rows, 25).get_page(request.GET.get('page')),
        'products': Product.objects.all(), 'product_filter': product, 'status_filter': status,
        'runs': CollectionRun.objects.all()[:10]})


@require_http_methods(['GET', 'POST'])
def schedule_edit(request):
    schedule, _ = Schedule.objects.get_or_create(pk=1)
    form = ScheduleForm(request.POST if request.method == 'POST' else None, instance=schedule)
    if request.method == 'POST' and form.is_valid():
        values = form.cleaned_data
        next_time = timezone.now()+timedelta(minutes=values['interval_minutes']) if values['enabled'] else None
        # Do not overwrite the heartbeat updated concurrently by the worker.
        Schedule.objects.filter(pk=1).update(enabled=values['enabled'], interval_minutes=values['interval_minutes'], next_run_at=next_time)
        messages.success(request, 'Расписание сохранено. Для немедленного сбора используйте кнопку на главной странице.')
        return redirect('schedule')
    worker_active = bool(schedule.worker_heartbeat_at and schedule.worker_heartbeat_at > timezone.now()-timedelta(minutes=5))
    return render(request, 'prices/schedule.html', {'form': form, 'schedule': schedule, 'worker_active': worker_active})
