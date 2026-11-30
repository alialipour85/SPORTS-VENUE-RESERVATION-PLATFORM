from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.accounts.models import User
from apps.schedules.models import TimeSlot

from .models import Amenity, Complex, Facility, SportType


class OnboardingTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("applicant")
        self.admin = User.objects.create_superuser("moderator")
        self.client.force_login(self.owner)
        self.application = dict(name="مجموعه", description="سالن ورزشی", city="تهران", area="ونک",
                                phone="02100000000", address="خیابان ونک")

    def test_application_approval_edit_discovery_and_suspension(self):
        other = User.objects.create_user("other")
        response = self.client.post(reverse("complex-apply"), {
            **self.application, "status": "approved", "owner": other.pk,
        })
        venue = Complex.objects.get()
        self.assertRedirects(response, reverse("manager-complex", args=[venue.pk]))
        self.assertEqual((venue.owner, venue.status), (self.owner, "pending"))
        public = reverse("complex-detail", args=[venue.pk])
        self.assertEqual(self.client.get(public).status_code, 404)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        moderation = reverse("admin:venue-moderate", args=[venue.pk])
        self.client.force_login(self.admin)
        self.client.post(moderation, {"status": "rejected"})
        venue.refresh_from_db()
        self.assertEqual(venue.status, "pending")
        for status in ("rejected", "approved"):
            self.assertEqual(self.client.post(moderation, {"status": status, "reason": "بررسی شد"}).status_code, 302)
        self.assertContains(self.client.get(public), venue.name)
        self.client.force_login(self.owner)
        sport = SportType.objects.create(name="تنیس")
        amenity = Amenity.objects.create(name="دوش")
        data = dict(name="زمین الف", sports=[sport.pk], amenities=[amenity.pk], capacity=4, active="on")
        self.client.post(reverse("facility-create", args=[venue.pk]), data)
        facility = Facility.objects.get()
        edit = reverse("facility-edit", args=[venue.pk, facility.pk])
        self.client.force_login(other)
        self.assertEqual(self.client.post(edit, data).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(edit, {**data, "name": "زمین ب"}).status_code, 302)
        start = timezone.now() + timedelta(days=1)
        TimeSlot.objects.create(facility=facility, starts_at=start, ends_at=start + timedelta(hours=1), price=120)
        route = reverse("api-complex-list")
        filters = {"area": "ونک", "sport": "تنیس", "amenity": "دوش", "min_price": "100", "max_price": "120"}
        self.assertEqual(self.client.get(route, filters).json()["results"][0]["starting_price"], 120)
        for key, value in (("max_price", "110"), ("amenity", "پارکینگ"), ("min_price", "bad")):
            self.assertEqual(self.client.get(route, {**filters, key: value}).json()["count"], 0)
        del data["active"]
        self.client.post(edit, data)
        self.assertTrue(Facility.objects.filter(pk=facility.pk, active=False).exists())
        self.assertEqual(self.client.get(reverse("facility-detail", args=[facility.pk])).status_code, 404)
        self.client.force_login(self.admin)
        self.client.post(moderation, {"status": "suspended", "reason": "تعمیرات"})
        self.assertEqual(self.client.get(public).status_code, 404)
        self.client.post(moderation, {"status": "approved"})
        self.assertContains(self.client.get(public), venue.name)
        self.assertEqual(LogEntry.objects.filter(object_id=str(venue.pk), user=self.admin).count(), 4)

    def test_application_labels_and_self_approval_is_limited_to_platform_superusers(self):
        response = self.client.get(reverse("complex-apply"))
        self.assertContains(response, 'class="venue-required"', count=6)
        self.assertContains(response, "اختیاری", count=2)
        venue = Complex.objects.create(owner=self.admin, name="درخواست مدیر")
        self.client.force_login(self.admin)
        endpoint = reverse("admin:venue-moderate", args=[venue.pk])
        self.client.post(reverse("switch-role"), {"role": "manager"})
        self.assertEqual(self.client.post(endpoint, {"status": "approved"}).status_code, 403)
        venue.refresh_from_db()
        self.assertEqual(venue.status, Complex.Status.PENDING)
        self.client.post(reverse("switch-role"), {"role": "administrator"})
        self.assertRedirects(self.client.post(endpoint, {"status": "approved"}),
                             reverse("admin:venues_complex_change", args=[venue.pk]))
        venue.refresh_from_db()
        self.assertEqual(venue.status, Complex.Status.APPROVED)
        self.assertTrue(LogEntry.objects.filter(user=self.admin, object_id=str(venue.pk),
                                               change_message__contains="approved").exists())

        staff = User.objects.create_user("review-staff", role=User.Role.ADMINISTRATOR, is_staff=True)
        staff.user_permissions.add(Permission.objects.get(content_type__app_label="venues", codename="change_complex"))
        owned = Complex.objects.create(owner=staff, name="درخواست مدیر عادی")
        self.client.force_login(staff)
        response = self.client.post(reverse("admin:venue-moderate", args=[owned.pk]), {"status": "approved"})
        self.assertContains(response, "این درخواست متعلق به حساب خودت است", status_code=403)

    def test_upload_content_format_size_and_storage_name(self):
        photo = BytesIO()
        Image.new("RGB", (12, 12)).save(photo, "PNG")
        for name, content in (("bad.png", b"<svg onload='x'/>"), ("bad.jpg", photo.getvalue()),
                              ("big.png", bytes(5 * 1024 * 1024 + 1))):
            self.client.post(reverse("complex-apply"), {**self.application, "photos": SimpleUploadedFile(name, content)})
            self.assertFalse(Complex.objects.exists())
        with TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            self.client.post(reverse("complex-apply"), {
                **self.application, "photos": SimpleUploadedFile("sample.png", photo.getvalue()+b"<script>"),
            })
            saved = Complex.objects.get().images.get().image
            self.assertRegex(saved.name, r"/[a-f0-9]{32}\.png$")
            with saved.open("rb") as stream:
                self.assertNotIn(b"<script>", stream.read())
