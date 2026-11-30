from io import BytesIO
from pathlib import Path
from uuid import uuid4

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

from .models import Complex, Facility


def clean_photo(upload):
    formats = {"JPEG": (".jpg", ".jpeg"), "PNG": (".png",), "WEBP": (".webp",)}
    if upload.size > 5 * 1024 * 1024:
        raise forms.ValidationError("حداکثر حجم هر تصویر ۵ مگابایت است.")
    try:
        with Image.open(upload) as photo:
            kind = photo.format
            if (kind not in formats or Path(upload.name).suffix.lower() not in formats[kind]
                    or photo.width * photo.height > 12_000_000):
                raise ValueError
            photo.verify()
        upload.seek(0)
        with Image.open(upload) as photo:
            output = BytesIO()
            pixels = photo.convert("RGB" if kind == "JPEG" else "RGBA")
            pixels.save(output, format=kind)
        return ContentFile(output.getvalue(), name=uuid4().hex + formats[kind][0])
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError):
        raise forms.ValidationError("تصویر معتبر JPEG، PNG یا WebP تا ۱۲ مگاپیکسل انتخاب کنید.") from None


class MultiplePhotos(forms.ClearableFileInput):
    allow_multiple_selected = True


class PhotoField(forms.FileField):
    widget = MultiplePhotos

    def clean(self, data, initial=None):
        if len(data or []) > 8:
            raise forms.ValidationError("در هر بار حداکثر ۸ تصویر انتخاب کنید.")
        return [clean_photo(upload) for upload in data or []]


class ApplicationForm(forms.ModelForm):
    photos = PhotoField(label="تصاویر مجموعه", required=False)

    class Meta:
        model = Complex
        fields = ("name", "description", "phone", "city", "area", "address", "rules")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("description", "phone", "area"):
            self.fields[name].required = True


class FacilityForm(forms.ModelForm):
    photos = PhotoField(label="تصاویر فضا", required=False)

    class Meta:
        model = Facility
        fields = ("name", "sports", "description", "capacity", "amenities", "active")
        widgets = {
            "sports": forms.CheckboxSelectMultiple(attrs={"class": "choice-tiles"}),
            "amenities": forms.CheckboxSelectMultiple(attrs={"class": "choice-tiles"}),
        }
        help_texts = {
            "capacity": "گنجایش فقط برای اطلاع است. هر رزرو کل فضای ورزشی را در اختیار گروه قرار می‌دهد.",
            "active": "غیرفعال‌سازی رزرو جدید را متوقف می‌کند. رزروهای تأییدشدهٔ آینده همچنان معتبرند.",
        }

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Facility.objects.filter(complex=self.instance.complex, name=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("فضایی با این نام در مجموعه ثبت شده است.")
        return name
