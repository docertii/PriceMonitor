"""Extract the main product offer, never an old price or a number from page text."""
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import json
import re


class ParseError(ValueError):
    pass


class ProductHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.documents = []
        self.meta = {}
        self.headings = []
        self.in_h1 = False
        self.in_json = False
        self.buffer = ''

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'h1':
            self.in_h1 = True
            self.headings.append('')
        if tag == 'script' and attrs.get('type', '').lower() == 'application/ld+json':
            self.in_json = True
            self.buffer = ''
        prop = attrs.get('itemprop')
        value = attrs.get('content') or attrs.get('href')
        if prop and value:
            self.meta.setdefault(prop, []).append(value)

    def handle_data(self, data):
        if self.in_h1:
            self.headings[-1] += data
        if self.in_json:
            self.buffer += data

    def handle_endtag(self, tag):
        if tag == 'h1':
            self.in_h1 = False
        if tag == 'script' and self.in_json:
            self.in_json = False
            try:
                self.documents.append(json.loads(self.buffer))
            except ValueError:
                pass


def normalize_price(value):
    text = re.sub(r'[\s\u00a0\u202f\u2009]', '', str(value)).replace(',', '.')
    if not re.fullmatch(r'\d+(?:\.\d+)?', text):
        raise ParseError('Цена не является однозначным числом.')
    try:
        price = Decimal(text)
        if not price.is_finite() or not 0 < price < Decimal('1000000000') or price != price.quantize(Decimal('.01')):
            raise InvalidOperation()
        return price.quantize(Decimal('.01'))
    except InvalidOperation:
        raise ParseError('Цена вне допустимого диапазона или содержит доли копейки.') from None


def walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def sku_in_text(sku, text):
    return bool(re.search(r'(?<![\w/])' + re.escape(sku) + r'(?![\w/])', text, re.I))


def extract_price(html, sku):
    parser = ProductHTML()
    parser.feed(html)
    title = ' '.join((parser.headings[0] if parser.headings else '').split())
    if not sku_in_text(sku, title):
        raise ParseError('Артикул не подтверждён в заголовке товара: другая модель или страница проверки браузера.')
    offers = []
    for doc in parser.documents:
        for obj in walk_json(doc):
            types = obj.get('@type', [])
            if isinstance(types, str):
                types = [types]
            if 'Product' not in types:
                continue
            identity = str(obj.get('sku') or obj.get('mpn') or '')
            if identity and identity.casefold() != sku.casefold():
                continue
            if not identity and not sku_in_text(sku, str(obj.get('name', ''))):
                continue
            raw = obj.get('offers', [])
            for offer in raw if isinstance(raw, list) else [raw]:
                if isinstance(offer, dict) and 'price' in offer:
                    offers.append((offer['price'], offer.get('priceCurrency'), offer.get('availability', '')))
    method = 'JSON-LD Product/Offer'
    if not offers:
        prices = parser.meta.get('price', [])
        currencies = set(parser.meta.get('priceCurrency', []))
        if not prices or currencies != {'RUB'}:
            raise ParseError('Не найдена однозначная цена товара в рублях в структурированной разметке.')
        availability = parser.meta.get('availability', [''])[0]
        offers = [(p, 'RUB', availability) for p in prices]
        method = 'Schema.org microdata'
    if any(currency != 'RUB' for _, currency, _ in offers):
        raise ParseError('Валюта цены отличается от RUB или не указана.')
    normalized = {normalize_price(price) for price, _, _ in offers}
    if len(normalized) != 1:
        raise ParseError('Найдено несколько разных цен: требуется уточнить разметку товара.')
    return {'price': normalized.pop(), 'currency': 'RUB', 'page_title': title[:300],
            'availability': str(offers[0][2]).rstrip('/').rsplit('/', 1)[-1][:50], 'method': method}
