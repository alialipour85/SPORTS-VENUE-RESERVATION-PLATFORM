from datetime import date, datetime, timezone

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .persian_dates import PersianDateField, PersianSplitDateTimeField, persian_date


class PersianDateTests(SimpleTestCase):
    def test_weekday_month_and_tehran_midnight(self):
        instant = datetime(2022, 10, 29, 22, tzinfo=timezone.utc)
        self.assertEqual(persian_date(instant, "day"), "یکشنبه ۸ آبان")
        self.assertEqual(persian_date(instant), "یکشنبه ۸ آبان ۱۴۰۱، ۰۱:۳۰")

    def test_persian_input_and_invalid_date(self):
        field = PersianDateField()
        self.assertEqual(field.clean("۱۴۰۱/۸/۸"), date(2022, 10, 30))
        self.assertEqual(field.clean("2022-10-30"), date(2022, 10, 30))
        with self.assertRaises(ValidationError):
            field.clean("۱۴۰۱/۱۲/۳۰")
        result = PersianSplitDateTimeField().clean(["۱۴۰۱/۰۸/۰۸", "08:00"])
        self.assertEqual((result.date(), result.hour), (date(2022, 10, 30), 8))
