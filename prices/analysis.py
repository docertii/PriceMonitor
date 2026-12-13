from .models import Observation


def historical_minimum(product):
    """All successful observations, including old URLs. Errors never become zero."""
    rows = Observation.objects.filter(offer__product=product, status='ok').select_related('offer__store').order_by('price', 'collected_at', 'id')
    first = rows.first()
    if first is None:
        return None
    ties = rows.filter(price=first.price)
    stores = sorted(set(item.offer.store.name for item in ties))
    return {'price': first.price, 'stores': ', '.join(stores), 'date': first.collected_at, 'availability': first.availability_label}


def product_summary(product):
    offers = list(product.offers.select_related('store'))
    for offer in offers:
        offer.latest = offer.observations.first()
        offer.last_success = offer.observations.filter(status='ok').first()
    return {'product': product, 'offers': offers, 'minimum': historical_minimum(product)}
