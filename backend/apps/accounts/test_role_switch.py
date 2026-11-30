from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.authtoken.models import Token

from apps.venues.models import Complex

from .models import User
from .roles import ROLE_SESSION_KEY


class RoleSwitchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser("switch-admin")
        cls.manager = User.objects.create_user("switch-manager", role=User.Role.MANAGER)
        cls.customer = User.objects.create_user("switch-customer")
        cls.complex = Complex.objects.create(owner=cls.manager, name="مجموعهٔ خصوصی مدیر")
        cls.admin_complex = Complex.objects.create(owner=cls.admin, name="مجموعهٔ مدیر سامانه")

    def setUp(self):
        self.browser = Client(enforce_csrf_checks=True)
        self.switch = reverse("switch-role")

    def select(self, role, next_url="//example.invalid/"):
        self.browser.get(reverse("home"))
        token = self.browser.cookies["csrftoken"].value
        return self.browser.post(self.switch, {"role": role, "next": next_url},
                                 headers={"X-CSRFToken": token})

    def test_superuser_can_switch_between_all_three_role_contexts(self):
        self.browser.force_login(self.admin)
        admin = reverse("admin:index")
        manager = reverse("manager-dashboard")
        customer = reverse("my-bookings")
        self.assertContains(self.browser.get(admin), "role-switch-menu")
        directory = reverse("directory") + "?sport=tennis"
        self.assertContains(self.browser.get(directory), 'name="next" value="' + directory + '"')
        self.assertRedirects(self.select("manager", directory), directory)
        self.assertContains(self.browser.get(manager), self.admin_complex.name)
        self.assertNotContains(self.browser.get(manager), self.complex.name)
        self.assertEqual(self.browser.get(admin).status_code, 403)
        self.assertEqual(self.browser.get(customer).status_code, 403)
        self.assertEqual(self.browser.get(reverse("manager-complex", args=[self.complex.pk])).status_code, 404)
        self.assertRedirects(self.select("customer"), reverse("home"))
        self.assertEqual(self.browser.get(customer).status_code, 200)
        self.assertEqual(self.browser.get(manager).status_code, 403)
        self.assertEqual(self.browser.get(reverse("admin:platform-report")).status_code, 403)
        profile = reverse("profile")
        self.assertRedirects(self.select("administrator", profile), profile)
        self.assertEqual(self.browser.get(admin).status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMINISTRATOR)
        self.assertTrue(self.admin.is_superuser)

    def test_manager_can_be_customer_in_web_session_only(self):
        self.browser.force_login(self.manager)
        token = Token.objects.create(user=self.manager)
        self.assertContains(self.browser.get(reverse("home")), "role-switch-menu")
        self.assertEqual(self.select("administrator").status_code, 403)
        self.assertRedirects(self.select("customer"), reverse("home"))
        self.assertEqual(self.browser.get(reverse("my-bookings")).status_code, 200)
        self.assertEqual(self.browser.get(reverse("manager-dashboard")).status_code, 403)
        response = self.browser.get(reverse("api-manager-complexes"), secure=True,
                                    headers={"Authorization": f"Token {token.key}"})
        self.assertEqual(response.status_code, 200)
        self.assertRedirects(self.select("manager"), reverse("home"))
        self.assertEqual(self.browser.get(reverse("my-bookings")).status_code, 403)

    def test_ordinary_customer_has_no_switch_and_post_requires_csrf(self):
        self.browser.force_login(self.customer)
        self.assertNotContains(self.browser.get(reverse("home")), "role-switch-menu")
        self.assertEqual(self.select("manager").status_code, 403)
        self.assertNotIn(ROLE_SESSION_KEY, self.browser.session)
        self.browser.force_login(self.manager)
        self.assertEqual(self.browser.get(self.switch).status_code, 405)
        self.assertEqual(self.browser.post(self.switch, {"role": "customer"}).status_code, 403)

    def test_customer_who_owns_a_complex_can_switch(self):
        venue = Complex.objects.create(owner=self.customer, name="مجموعهٔ مشتری")
        self.browser.force_login(self.customer)
        self.assertRedirects(self.select("manager"), reverse("home"))
        self.assertContains(self.browser.get(reverse("manager-dashboard")), venue.name)
        self.assertRedirects(self.select("customer"), reverse("home"))
        self.assertEqual(self.browser.get(reverse("manager-complex", args=[venue.pk])).status_code, 403)
