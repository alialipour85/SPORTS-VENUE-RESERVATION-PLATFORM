from django import template

from apps.core.persian_dates import persian_date

register = template.Library()
register.filter("persian_date", persian_date)
