import re
from django import forms
from .models import Product, Offer, Schedule
from .fetching import validate_url, FetchError


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'sku', 'active']

    def clean_sku(self):
        sku = self.cleaned_data['sku'].strip()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,59}', sku):
            raise forms.ValidationError('Артикул: латинские буквы, цифры, точка, дефис, подчёркивание или /.')
        if self.instance.pk and self.instance.offers.exists():
            old = Product.objects.get(pk=self.instance.pk).sku
            if sku != old:
                raise forms.ValidationError('После добавления ссылок артикул менять нельзя: создайте другой товар, чтобы не смешать историю.')
        return sku


class OfferForm(forms.ModelForm):
    class Meta:
        model = Offer
        fields = ['store', 'url', 'active']
        labels = {'store': 'Интернет-магазин'}

    def __init__(self, *args, product, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.product = product
        if self.instance.pk:
            self.fields['store'].disabled = True

    def clean(self):
        data = super().clean()
        if data.get('store') and data.get('url'):
            try:
                validate_url(data['url'], data['store'].domain)
            except FetchError as error:
                self.add_error('url', str(error))
            duplicate = Offer.objects.filter(product=self.instance.product, store=data['store']).exclude(pk=self.instance.pk)
            if duplicate.exists():
                self.add_error('store', 'Для этого магазина ссылка уже добавлена. Отредактируйте существующую.')
        return data


class ScheduleForm(forms.ModelForm):
    class Meta:
        model = Schedule
        fields = ['enabled', 'interval_minutes']
        help_texts = {'interval_minutes': 'От 60 до 10 080 минут. Планировщик работает, пока открыт start.cmd.'}
