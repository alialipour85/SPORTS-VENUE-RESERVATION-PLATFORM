from django.forms.renderers import DjangoTemplates
from django.template.loader import get_template


class SiteFormRenderer(DjangoTemplates):
    def get_template(self, template_name):
        if template_name == "django/forms/label.html":
            return get_template("forms/field_label.html", using="django")
        return super().get_template(template_name)
