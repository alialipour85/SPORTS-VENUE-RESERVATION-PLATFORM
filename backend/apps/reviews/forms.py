from django import forms


class ReviewForm(forms.Form):
    rating = forms.TypedChoiceField(label="امتیاز از ۵", choices=[(i, str(i)) for i in range(1, 6)], coerce=int)
    comment = forms.CharField(label="متن نظر", max_length=1500, widget=forms.Textarea(attrs={"rows": 4}))


class ReplyForm(forms.Form):
    reply = forms.CharField(label="پاسخ مجموعه", max_length=1000, widget=forms.Textarea(attrs={"rows": 4}))


class HideForm(forms.Form):
    reason = forms.CharField(label="دلیل پنهان‌سازی", max_length=250, widget=forms.Textarea(attrs={"rows": 3}))
