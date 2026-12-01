from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.schedules.models import TimeSlot

from .models import Complex, Facility


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        owner = User.objects.create_user("catalog-owner", role=User.Role.MANAGER)
        cls.public = Complex.objects.create(owner=owner, name="مجموعه عمومی", city="تهران", status=Complex.Status.APPROVED)
        cls.pending = Complex.objects.create(owner=owner, name="مجموعه خصوصی", city="کرج")
        cls.public_facility = Facility.objects.create(complex=cls.public, name="زمین تنیس", capacity=4)
        cls.hidden_facility = Facility.objects.create(complex=cls.pending, name="زمین خصوصی", capacity=4)
        cls.inactive_facility = Facility.objects.create(complex=cls.public, name="غیرفعال", capacity=4, active=False)

    def test_home_directory_and_facility_pages(self):
        home = self.client.get(reverse("home"))
        self.assertContains(home, 'dir="rtl"')
        self.assertContains(home, self.public.name)
        self.assertNotContains(home, self.pending.name)
        self.assertContains(self.client.get(reverse("directory"), {"q": "تنیس", "city": "تهران"}), self.public.name)
        self.assertNotContains(self.client.get(reverse("directory"), {"city": "کرج"}), self.public.name)
        detail = self.client.get(reverse("complex-detail", args=[self.public.pk]))
        self.assertContains(detail, self.public_facility.name)
        self.assertNotContains(detail, self.inactive_facility.name)
        start = timezone.now() + timedelta(days=1)
        TimeSlot.objects.create(
            facility=self.public_facility, starts_at=start, ends_at=start + timedelta(hours=1), price=200_000,
        )
        facility_page = self.client.get(reverse("facility-detail", args=[self.public_facility.pk]), {"date": timezone.localdate(start).isoformat()})
        self.assertContains(facility_page, "ساعت‌های آزاد پیش رو")
        self.assertContains(facility_page, "<bdi>200,000</bdi> تومان")
        self.assertEqual(self.client.get(reverse("facility-detail", args=[self.hidden_facility.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("health")).json(), {"status": "ok"})

    def test_api_lists_and_details_only_expose_public_catalog(self):
        complexes = self.client.get(reverse("api-complex-list")).json()
        self.assertEqual(complexes["count"], 1)
        facilities = self.client.get(reverse("api-facility-list")).json()
        self.assertEqual(facilities["count"], 1)
        public = self.client.get(reverse("api-complex-detail", args=[self.public.pk])).json()
        self.assertEqual([item["id"] for item in public["facilities"]], [str(self.public_facility.pk)])
        hidden = self.client.get(reverse("api-complex-detail", args=[self.pending.pk]))
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.json()["code"], "not_found")
        self.assertEqual(self.client.get(reverse("api-facility-detail", args=[self.inactive_facility.pk])).status_code, 404)
        post = self.client.post(reverse("api-complex-list"))
        self.assertEqual(post.status_code, 405)
        self.assertEqual(post.json()["code"], "method_not_allowed")

    @override_settings(DEBUG=True)
    def test_seed_twice_does_not_duplicate_or_overwrite(self):
        call_command("seed_demo", stdout=StringIO())
        counts = (Complex.objects.count(), Facility.objects.count(), TimeSlot.objects.count())
        self.public.description = "Existing data"
        self.public.save(update_fields=["description"])
        call_command("seed_demo", stdout=StringIO())
        self.assertEqual(counts, (Complex.objects.count(), Facility.objects.count(), TimeSlot.objects.count()))
        self.public.refresh_from_db()
        self.assertEqual(self.public.description, "Existing data")
        sample_owner = User.objects.get(username="_varzeshyar_demo_owner")
        self.assertFalse(sample_owner.has_usable_password())
        self.assertFalse(sample_owner.is_active)


class AccountsTests(TestCase):
    def test_admin_requires_platform_role_as_well_as_staff(self):
        manager = User.objects.create_user("manager-staff", role=User.Role.MANAGER, is_staff=True)
        self.client.force_login(manager)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        admin = User.objects.create_superuser("platform-admin", password="A-Sample-Admin-129")
        self.assertEqual(admin.role, User.Role.ADMINISTRATOR)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_registration_and_post_only_logout(self):
        anonymous = self.client.get(reverse("my-bookings"))
        self.assertRedirects(anonymous, f"{reverse('login')}?next={reverse('my-bookings')}")
        data = {
            "username": "new-customer", "first_name": "سارا", "phone": "09120000000",
            "password1": "Saran-Lifts-Strong-805", "password2": "Saran-Lifts-Strong-805",
            "role": User.Role.ADMINISTRATOR, "is_staff": True,
        }
        self.assertRedirects(self.client.post(reverse("register"), data), reverse("login"))
        user = User.objects.get(username="new-customer")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff)
        self.assertRedirects(self.client.post(reverse("login"), {
            "username": user.username, "password": data["password1"], "next": "https://example.invalid/",
        }), reverse("directory"))
        self.assertContains(self.client.get(reverse("profile")), "سارا")
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("home"))
        self.assertEqual(Client(enforce_csrf_checks=True).post(reverse("register"), data).status_code, 403)
