# app/templatetags/sc_extras.py
from django import template

register = template.Library()

@register.filter
def lookup(d, key):
    if d is None:
        return None
    try:
        return d.get(key) or d.get(str(key)) or d.get(int(key))
    except (TypeError, ValueError):
        return None