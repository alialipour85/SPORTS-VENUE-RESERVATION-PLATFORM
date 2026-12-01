from datetime import timedelta

from django.contrib.auth.models import Group, Permission
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.authtoken.models import Token

from apps.bookings.models import Reservation
from apps.payments.models import PaymentAttempt, Refund
from apps.venues.models import Complex, Facility
from apps.schedules.models import TimeSlot

from .models import User

PASSWORD = "Biking-Lantern-Green-492"
NEW_PASSWORD = "Cedar-Trail-Violet-615"
ESCALATION = {
    "id": "999", "role": "administrator", "groups": ["Complex Managers"],
    "user_permissions": ["access_manager_dashboard"], "is_staff": True,
    "is_superuser": True, "owner": "999", "owner_id": "999", "complex": "999",
}


def credentials(username="new-customer", password=PASSWORD):
    return {"username": username, "password": password}


def token_headers(token):
    return {"Authorization": f"Token {token}"}


class BrowserAccountTests(TestCase):
    def setUp(self):
        self.browser = Client(enforce_csrf_checks=True)

    def post(self, name, data, *, next_url=None):
        url = reverse(name)
        self.browser.get(reverse("home") if name == "logout" else url)
        if next_url:
            data = {**data, "next": next_url}
        csrf = self.browser.cookies["csrftoken"].value
        return self.browser.post(url, data, headers={"X-CSRFToken": csrf})

    def test_registration_live_password_checks_match_the_password_policy(self):
        page = self.browser.get(reverse("register"))
        self.assertContains(page, "data-rule-icon", count=3)
        self.assertContains(page, "password-checks.js")
        self.assertContains(page, 'class="venue-required"', count=3)
        self.assertContains(self.browser.get(reverse("login")), 'class="venue-required"', count=2)
        url = reverse("registration-password-checks")
        weak = {"username": "12345678", "password1": "12345678"}
        self.assertEqual(self.browser.post(url, weak).status_code, 403)
        csrf = self.browser.cookies["csrftoken"].value
        headers = {"X-CSRFToken": csrf}
        response = self.browser.post(url, weak, headers=headers)
        self.assertEqual(response.json()["checks"], [True, False, False])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertNotContains(response, weak["password1"])
        strong = self.browser.post(url, {"username": PASSWORD, "password1": PASSWORD}, headers=headers)
        self.assertEqual(strong.json()["checks"], [True, True, True])

    def test_csrf_protects_all_account_forms_with_valid_requests_also_working(self):
        web_registration = {
            "username": "browser-customer", "password1": PASSWORD, "password2": PASSWORD,
            "first_name": "سارا", **ESCALATION,
        }
        for name in ("register", "login", "profile", "change-password", "logout"):
            with self.subTest(name=name):
                result = self.browser.post(reverse(name), {})
                self.assertContains(result, "درخواست پذیرفته نشد", status_code=403)

        invalid = self.post("register", {**web_registration, "password2": "wrong confirmation"})
        self.assertContains(invalid, "گذرواژه و تکرار آن یکسان نیستند.")
        self.assertFalse(User.objects.filter(username="browser-customer").exists())
        registration = self.post("register", web_registration)
        self.assertRedirects(registration, reverse("login"))
        user = User.objects.get(username="browser-customer")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual(list(user.groups.values_list("name", flat=True)), ["Customers"])
        self.assertFalse(user.user_permissions.exists())

        bad_login = self.post("login", credentials(user.username, "wrong"))
        self.assertContains(bad_login, "نام کاربری یا گذرواژه درست نیست.")
        self.assertRedirects(
            self.post("login", credentials(user.username), next_url="//evil.example/"), reverse("directory"),
        )
        update = self.post("profile", {
            "first_name": "باران", "last_name": "رضایی", "phone": "۰۹۱۲۳۴۵۶۷۸۹",
            "email": "baran@example.test", "username": "changed", **ESCALATION,
        })
        self.assertRedirects(update, reverse("profile"))
        user.refresh_from_db()
        self.assertEqual((user.username, user.email, user.role), ("browser-customer", "baran@example.test", "customer"))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertContains(self.browser.get(reverse("profile")), "باران")
        self.assertEqual(self.browser.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.post("logout", {}), reverse("home"))
        self.assertRedirects(
            self.post("login", credentials(user.username), next_url=reverse("my-bookings")), reverse("my-bookings"),
        )

    def test_web_password_change_keeps_current_session_revokes_token_and_old_sessions(self):
        user = User.objects.create_user("password-browser", password=PASSWORD)
        self.browser.force_login(user)
        other_browser = Client()
        other_browser.force_login(user)
        token = self.client.post(
            reverse("api-login"), credentials(user.username), secure=True, content_type="application/json",
        ).json()["token"]
        incorrect = self.post("change-password", {
            "old_password": "incorrect", "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        })
        self.assertContains(incorrect, "گذرواژهٔ فعلی درست نیست.")
        weak = self.post("change-password", {
            "old_password": PASSWORD, "new_password1": "123", "new_password2": "123",
        })
        self.assertContains(weak, "این رمز عبور خیلی کوتاه است.")
        self.assertRedirects(self.post("change-password", {
            "old_password": PASSWORD, "new_password1": NEW_PASSWORD, "new_password2": NEW_PASSWORD,
        }), reverse("profile"))
        self.assertEqual(self.browser.get(reverse("profile")).status_code, 200)
        self.assertEqual(other_browser.get(reverse("profile")).status_code, 302)
        self.assertEqual(
            self.client.get(reverse("api-me"), secure=True, headers=token_headers(token)).json()["code"],
            "invalid_token",
        )
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))

    def test_website_logout_revokes_account_mobile_token(self):
        user = User.objects.create_user("logout-browser", password=PASSWORD)
        self.browser.force_login(user)
        token = self.client.post(
            reverse("api-login"), credentials(user.username), secure=True, content_type="application/json",
        ).json()["token"]
        self.assertRedirects(self.post("logout", {}), reverse("home"))
        self.assertEqual(
            self.client.get(reverse("api-me"), secure=True, headers=token_headers(token)).status_code, 401,
        )

    def test_anonymous_private_pages_and_manager_dashboard_require_login(self):
        for name in ("profile", "change-password", "my-bookings", "manager-dashboard"):
            with self.subTest(name=name):
                target = reverse(name)
                self.assertRedirects(self.browser.get(target), f"{reverse('login')}?next={target}")

    def test_admin_password_reset_revokes_token(self):
        user = User.objects.create_user("admin-resets-password", password=PASSWORD)
        token = self.client.post(
            reverse("api-login"), credentials(user.username), secure=True, content_type="application/json",
        ).json()["token"]
        admin = User.objects.create_superuser("admin-reset-operator", password=PASSWORD)
        self.client.force_login(admin)
        response = self.client.post(reverse("admin:auth_user_password_change", args=[user.pk]), {
            "password1": NEW_PASSWORD, "password2": NEW_PASSWORD, "usable_password": "true",
        })
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password(NEW_PASSWORD))
        self.assertEqual(
            self.client.get(reverse("api-me"), secure=True, headers=token_headers(token)).status_code, 401,
        )


class MobileAccountTests(TestCase):
    def api(self, method, name, data=None, *, token=None, secure=True, **extra):
        headers = token_headers(token) if token else {}
        return getattr(self.client, method)(
            reverse(name), data=data, content_type="application/json",
            headers=headers, secure=secure, **extra,
        )

    @override_settings(DEBUG=False)
    def test_production_blocks_public_demo_registration_and_existing_demo_credentials(self):
        name = "_varzeshyar_demo_customer"
        values = credentials(name)
        registration = self.api("post", "api-register", {**values, "password_confirm": PASSWORD})
        self.assertEqual(registration.status_code, 400)
        self.assertIn("username", registration.json()["fields"])
        user = User.objects.create_user(name, password=PASSWORD)
        self.assertEqual(self.api("post", "api-login", values).status_code, 401)
        token = Token.objects.create(user=user)
        self.assertEqual(self.api("get", "api-me", token=token.key).status_code, 401)

    def test_create_invalid_and_privileged_registration(self):
        registration = {**credentials(), "password_confirm": PASSWORD, "first_name": "سارا", "email": "sara@example.test"}
        denied = self.api("post", "api-register", {**registration, **ESCALATION})
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(set(denied.json()["fields"]), set(ESCALATION))
        self.assertFalse(User.objects.filter(username=registration["username"]).exists())
        malformed = self.api("post", "api-register", [registration])
        self.assertEqual(malformed.status_code, 400)
        weak = self.api("post", "api-register", {**registration, "password": "123", "password_confirm": "123"})
        self.assertEqual(weak.status_code, 400)
        self.assertIn("خیلی کوتاه", " ".join(weak.json()["fields"]["password_confirm"]))
        result = self.api("post", "api-register", registration)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["role"], "customer")
        self.assertNotIn("password", result.json())
        self.assertEqual(self.api("post", "api-register", registration).status_code, 400)

    def test_login_scoped_profile_patch_and_logout(self):
        user = User.objects.create_user("api-customer", password=PASSWORD, phone="0999", email="api@example.test")
        other = User.objects.create_user("other", email="private@example.test")
        self.assertEqual(self.api("get", "api-me").json()["code"], "authentication_required")
        self.client.force_login(user)
        self.assertEqual(self.api("get", "api-me").status_code, 401)
        bad_login = self.api("post", "api-login", credentials(user.username, "invalid"))
        self.assertEqual((bad_login.status_code, bad_login.json()["code"]), (401, "invalid_credentials"))
        self.assertNotIn("password", bad_login.json())
        result = self.api("post", "api-login", credentials(user.username))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result["Cache-Control"], "no-store")
        token = result.json()["token"]
        self.assertEqual(self.api("post", "api-login", credentials(user.username)).json()["token"], token)
        self.assertEqual(self.api("get", "api-me", token=token).json()["id"], user.pk)
        denied = self.api("patch", "api-me", {**ESCALATION, "id": str(other.pk), "first_name": "تغییر"}, token=token)
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(self.api("patch", "api-me", {"email": "invalid"}, token=token).status_code, 400)
        saved = self.api("patch", "api-me", {"first_name": "سارا"}, token=token)
        self.assertEqual((saved.json()["first_name"], saved.json()["phone"], saved.json()["email"]), ("سارا", "0999", "api@example.test"))
        other.refresh_from_db()
        self.assertEqual(other.email, "private@example.test")
        self.assertEqual(self.api("get", "api-logout", token=token).status_code, 405)
        self.assertEqual(self.api("post", "api-logout", token=token).status_code, 204)
        self.assertEqual(self.api("get", "api-me", token=token).json()["code"], "invalid_token")
        self.assertNotEqual(self.api("post", "api-login", credentials(user.username)).json()["token"], token)

    def test_mobile_password_change_revokes_token_and_session(self):
        user = User.objects.create_user("api-password", password=PASSWORD)
        self.client.force_login(user)
        token = self.api("post", "api-login", credentials(user.username)).json()["token"]
        payload = {"old_password": PASSWORD, "new_password": NEW_PASSWORD, "new_password_confirm": NEW_PASSWORD}
        incorrect = self.api("post", "api-change-password", {**payload, "old_password": "bad"}, token=token)
        self.assertIn("گذرواژهٔ فعلی درست نیست.", incorrect.json()["fields"]["old_password"])
        unmatched = self.api("post", "api-change-password", {**payload, "new_password_confirm": "mismatch"}, token=token)
        self.assertEqual(unmatched.status_code, 400)
        self.assertIn("new_password_confirm", unmatched.json()["fields"])
        self.assertEqual(self.api("post", "api-change-password", payload, token=token).status_code, 204)
        self.assertEqual(self.api("get", "api-me", token=token).status_code, 401)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 302)
        self.assertEqual(self.api("post", "api-login", credentials(user.username)).status_code, 401)
        self.assertEqual(self.api("post", "api-login", credentials(user.username, NEW_PASSWORD)).status_code, 200)

    @override_settings(DEBUG=False, MOBILE_AUTH_ALLOW_HTTP=True, SECURE_SSL_REDIRECT=False)
    def test_account_http_is_rejected_outside_development(self):
        for endpoint, method in (("api-login", "post"), ("api-register", "post"), ("api-me", "get")):
            with self.subTest(endpoint=endpoint):
                result = self.api(method, endpoint, secure=False)
                self.assertEqual((result.status_code, result.json()["code"]), (403, "https_required"))

    @override_settings(DEBUG=True, MOBILE_AUTH_ALLOW_HTTP=True)
    def test_explicit_development_http_opt_in(self):
        result = self.api("post", "api-login", credentials("unknown"), secure=False)
        self.assertEqual(result.json()["code"], "invalid_credentials")

    @override_settings(ACCOUNT_RATE_LIMITS={"login": (1, 300), "register": (1, 300)})
    def test_login_and_registration_throttles_are_shared_with_website_and_ignore_untrusted_forwarding(self):
        for action in ("register", "login"):
            with self.subTest(action=action):
                self.assertEqual(self.client.post(reverse(action), {}).status_code, 200)
                response = self.api(
                    "post", f"api-{action}", {}, HTTP_X_FORWARDED_FOR="198.51.100.50",
                )
                self.assertEqual((response.status_code, response.json()["code"]), (429, "throttled"))
                self.assertGreater(int(response["Retry-After"]), 0)
                blocked_website = self.client.post(reverse(action), {})
                self.assertEqual(blocked_website.status_code, 429)
                self.assertGreater(int(blocked_website["Retry-After"]), 0)
                other_client = self.api("post", f"api-{action}", {}, REMOTE_ADDR="198.51.100.50")
                self.assertEqual(other_client.status_code, 400)


class ObjectScopeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("manager-a", password=PASSWORD, role=User.Role.MANAGER)
        cls.other_manager = User.objects.create_user("manager-b", password=PASSWORD, role=User.Role.MANAGER)
        cls.customer = User.objects.create_user("customer-a", password=PASSWORD, email="private-a@example.test")
        cls.other_customer = User.objects.create_user("customer-b", password=PASSWORD, email="private-b@example.test")
        cls.suspended = Complex.objects.create(owner=cls.manager, name="مجموعه معلق", status=Complex.Status.SUSPENDED)
        cls.second_complex = Complex.objects.create(owner=cls.manager, name="مجموعه دوم")
        cls.foreign_complex = Complex.objects.create(
            owner=cls.other_manager, name="مجموعه خصوصی دیگر", status=Complex.Status.APPROVED,
        )
        cls.facility, cls.booking = cls.make_booking(cls.customer, cls.suspended, "زمین الف")
        cls.second_facility, cls.second_booking = cls.make_booking(cls.other_customer, cls.second_complex, "زمین دوم")
        cls.foreign_facility, cls.foreign_booking = cls.make_booking(cls.other_customer, cls.foreign_complex, "زمین دیگر")
        cls.payment = PaymentAttempt.objects.create(
            reservation=cls.booking, amount=cls.booking.amount, state=PaymentAttempt.State.SUCCEEDED,
        )
        Refund.objects.create(attempt=cls.payment, amount=cls.payment.amount)
        cls.foreign_payment = PaymentAttempt.objects.create(
            reservation=cls.foreign_booking, amount=cls.foreign_booking.amount,
        )

    @classmethod
    def make_booking(cls, customer, complex_, name):
        facility = Facility.objects.create(complex=complex_, name=name, capacity=4)
        start = timezone.now() - timedelta(days=2)
        end = start + timedelta(hours=1)
        slot = TimeSlot.objects.create(facility=facility, starts_at=start, ends_at=end, price=100_000)
        booking = Reservation.objects.create(
            customer=customer, slot=slot, state=Reservation.State.CANCELLED,
            payment_method=Reservation.PaymentMethod.DEMO, idempotency_key=name,
            checkout_fingerprint="a" * 64, complex_id_snapshot=complex_.pk, complex_name=complex_.name,
            facility_id_snapshot=facility.pk, facility_name=facility.name, address="نشانی نمونه",
            starts_at=start, ends_at=end, amount=slot.price, cancellation_cutoff_at=start - timedelta(hours=2),
        )
        return facility, booking

    def login_token(self, user):
        return self.client.post(
            reverse("api-login"), credentials(user.username), secure=True, content_type="application/json",
        ).json()["token"]

    def assert_private(self, web_name, api_name, args, token, status):
        self.assertEqual(self.client.get(reverse(web_name, args=args)).status_code, status)
        self.assertEqual(
            self.client.get(reverse(api_name, args=args), secure=True, headers=token_headers(token)).status_code,
            status,
        )

    def test_manager_reads_two_owned_complexes_and_cannot_cross_owner_or_parent(self):
        self.client.force_login(self.manager)
        self.assertFalse(self.manager.is_staff)
        token = self.login_token(self.manager)
        page = self.client.get(reverse("manager-dashboard"), {"owner": self.other_manager.pk})
        self.assertContains(page, self.suspended.name)
        self.assertContains(page, self.second_complex.name)
        self.assertNotContains(page, self.foreign_complex.name)
        self.assertNotContains(page, self.other_customer.email)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        for web, api, args, expected in (
            ("manager-complex", "api-manager-complex", [self.suspended.pk], 200),
            ("manager-complex", "api-manager-complex", [self.second_complex.pk], 200),
            ("manager-complex", "api-manager-complex", [self.foreign_complex.pk], 404),
            ("manager-facility", "api-manager-facility", [self.suspended.pk, self.facility.pk], 200),
            ("manager-facility", "api-manager-facility", [self.suspended.pk, self.second_facility.pk], 404),
            ("manager-facility", "api-manager-facility", [self.foreign_complex.pk, self.foreign_facility.pk], 404),
            ("manager-reservation", "api-manager-reservation", [self.second_booking.pk], 200),
            ("manager-reservation", "api-manager-reservation", [self.foreign_booking.pk], 404),
        ):
            with self.subTest(web=web, args=args):
                self.assert_private(web, api, args, token, expected)
        result = self.client.get(reverse("api-manager-reservations"), secure=True, headers=token_headers(token)).json()
        self.assertEqual({item["id"] for item in result["results"]}, {str(self.booking.pk), str(self.second_booking.pk)})

    def test_customer_history_is_retained_after_suspension_and_payments_are_scoped(self):
        token = self.login_token(self.customer)
        self.client.force_login(self.customer)
        self.assert_private("booking-detail", "api-my-reservation", [self.booking.pk], token, 200)
        self.assert_private("booking-detail", "api-my-reservation", [self.foreign_booking.pk], token, 404)
        self.assert_private("manager-dashboard", "api-manager-complexes", [], token, 403)
        page = self.client.get(reverse("booking-detail", args=[self.booking.pk]))
        self.assertContains(page, "بازپرداخت آزمایشی")
        detail = self.client.get(
            reverse("api-my-reservation", args=[self.booking.pk]), secure=True, headers=token_headers(token),
        ).json()
        self.assertEqual([payment["id"] for payment in detail["payments"]], [str(self.payment.pk)])
        self.assertEqual(detail["payments"][0]["refund"]["amount"], self.payment.amount)
        self.assertEqual(self.client.get(reverse("complex-detail", args=[self.suspended.pk])).status_code, 404)
        public = self.client.get(reverse("api-complex-detail", args=[self.foreign_complex.pk]))
        self.assertNotContains(public, self.other_customer.email)
        self.assertNotIn("owner", public.json())

    def test_groups_shift_with_role_and_admin_has_explicit_read_only_oversight(self):
        group_names = set(Group.objects.values_list("name", flat=True))
        self.assertTrue({"Customers", "Complex Managers"}.issubset(group_names))
        self.customer.role = User.Role.MANAGER
        self.customer.save(update_fields=["role"])
        self.assertEqual(list(self.customer.groups.values_list("name", flat=True)), ["Complex Managers"])

        admin = User.objects.create_user("oversight", role=User.Role.ADMINISTRATOR, is_staff=True)
        admin.user_permissions.add(Permission.objects.get(content_type__app_label="accounts", codename="change_user"))
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse("admin:bookings_reservation_changelist")).status_code, 403)
        admin.user_permissions.add(Permission.objects.get(content_type__app_label="bookings", codename="view_reservation"))
        self.client.force_login(admin)
        reservations = self.client.get(reverse("admin:bookings_reservation_changelist"))
        self.assertContains(reservations, self.foreign_booking.facility_name)
        self.assertEqual(self.client.get(reverse("admin:payments_paymentattempt_changelist")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("admin:accounts_user_change", args=[admin.pk]), {"is_superuser": True}).status_code,
            403,
        )
