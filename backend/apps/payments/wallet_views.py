import re
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.core.persian_dates import ASCII_DIGITS

from .models import WalletEntry
from .wallets import MAX_MANUAL_AMOUNT, post_entry, wallet_balance


class TomanAmountField(forms.IntegerField):
    widget = forms.TextInput

    def to_python(self, value):
        if isinstance(value, str):
            value = value.strip()
            if value:
                value = value.translate(ASCII_DIGITS).replace("٬", ",")
                if not re.fullmatch(r"[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+", value):
                    raise ValidationError("مبلغ را به صورت عدد صحیح به تومان وارد کنید.", code="invalid")
                value = value.replace(",", "")
        return super().to_python(value)


class WalletTopUpForm(forms.Form):
    amount = TomanAmountField(
        label="مبلغ (تومان)", min_value=1, max_value=MAX_MANUAL_AMOUNT,
        widget=forms.TextInput(attrs={"inputmode": "numeric", "dir": "ltr", "maxlength": 18}),
    )
    key = forms.UUIDField(widget=forms.HiddenInput)


class WalletAdjustmentForm(WalletTopUpForm):
    direction = forms.ChoiceField(label="نوع اصلاح", choices=(("credit", "افزایش موجودی"), ("debit", "کاهش موجودی")))
    reason = forms.CharField(label="دلیل اصلاح", max_length=250)


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def wallet(request):
    demo = settings.DEBUG and settings.BOOKING_DEMO_ENABLED
    if request.method == "POST" and not demo:
        raise Http404
    form = WalletTopUpForm(request.POST if request.method == "POST" else None, initial={"key": uuid4()})
    form.fields["amount"].widget.attrs.update({
        "data-wallet-amount": "", "data-max-amount": MAX_MANUAL_AMOUNT, "aria-describedby": "amount-words",
    })
    if form.is_valid():
        try:
            post_entry(request.user, kind=WalletEntry.Kind.DEMO_TOPUP, delta=form.cleaned_data["amount"],
                       reference=f"demo:{form.cleaned_data['key']}", actor=request.user)
        except ValidationError as error:
            form.add_error(None, error)
        else:
            messages.success(request, "شارژ آزمایشی کیف پول ثبت شد.")
            return redirect("wallet")
    return render(request, "accounts/wallet.html", {
        "balance": wallet_balance(request.user), "form": form if demo else None,
        "page": wallet_entries(request, request.user),
    })


def wallet_entries(request, user):
    entries = WalletEntry.objects.filter(wallet__user=user).select_related("reservation", "actor")
    return Paginator(entries, 15).get_page(request.GET.get("page"))
