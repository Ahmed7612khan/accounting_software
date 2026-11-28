from django import template
from num2words import num2words

register = template.Library()


@register.filter
def amount_in_words(value):
    try:
        amount = float(value or 0)
        whole = int(amount)
        return num2words(whole, lang='en').title()
    except (ValueError, TypeError):
        return ''