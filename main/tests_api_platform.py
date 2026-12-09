"""API-wide behaviour: sign-up from the app, the error format, rate limits
and the generated documentation."""
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework.throttling import AnonRateThrottle

from foodprint.api_errors import SERVER_ERROR_MESSAGE, api_exception_handler
from main.models import Profile

STRONG_PASSWORD = "compost-bin-2026"


class RegisterAPITest(APITestCase):
    def setUp(self):
        cache.clear()  # rate limits live in the cache
        self.url = reverse("main_api:register")

    def register(self, **changes):
        data = {
            "username": "new_reader",
            "email": "reader@example.com",
            "password": STRONG_PASSWORD,
            "role": "ORGANIZATION",
            **changes,
        }
        return self.client.post(self.url, data, format="json")

    def test_creates_the_account_and_profile_then_login_works(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data, {"username": "new_reader", "role": "ORGANIZATION"})
        profile = Profile.objects.get(user__username="new_reader")
        self.assertEqual(profile.role, "ORGANIZATION")
        self.assertEqual(profile.email, "reader@example.com")

        login = self.client.post(
            reverse("main_api:login"),
            {"username": "new_reader", "password": STRONG_PASSWORD},
            format="json",
        )
        self.assertEqual(login.status_code, 200)
        self.assertIn("token", login.data)

    def test_uses_the_website_rules(self):
        User.objects.create_user(username="taken", password=STRONG_PASSWORD)

        taken = self.register(username="taken")
        self.assertEqual(taken.status_code, 400)
        self.assertIn("username", taken.data)
        # The app can show "detail" as it is.
        self.assertEqual(taken.data["detail"], taken.data["username"][0])

        weak = self.register(password="123")
        self.assertEqual(weak.status_code, 400)
        self.assertIn("password", weak.data)
        self.assertNotIn("password1", weak.data)

        self.assertIn("email", self.register(email="not-an-email").data)
        self.assertIn("role", self.register(role="ADMIN").data)
        self.assertFalse(User.objects.filter(username="new_reader").exists())

    def test_limits_sign_ups_per_hour(self):
        with mock.patch("main.api_auth.RegisterThrottle.rate", "2/hour", create=True):
            self.assertEqual(self.register(username="one").status_code, 201)
            self.assertEqual(self.register(username="two").status_code, 201)
            third = self.register(username="three")
        self.assertEqual(third.status_code, 429)
        self.assertIn("detail", third.data)


class ErrorFormatTest(APITestCase):
    def setUp(self):
        cache.clear()

    def test_not_found_has_detail(self):
        response = self.client.get(reverse("education_api:article-detail", args=[999]))
        self.assertEqual(response.status_code, 404)
        self.assertIn("detail", response.data)

    def test_field_errors_keep_their_shape_and_gain_detail(self):
        response = self.client.post(reverse("main_api:register"), {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIsInstance(response.data["username"], list)
        self.assertEqual(response.data["detail"], response.data["username"][0])

    @override_settings(DEBUG=False)
    def test_unexpected_errors_answer_in_json(self):
        with self.assertLogs("foodprint.api_errors", level="ERROR"):
            response = api_exception_handler(RuntimeError("boom"), {"view": None})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.data, {"detail": SERVER_ERROR_MESSAGE})


class RateLimitTest(APITestCase):
    def setUp(self):
        cache.clear()

    def test_guests_are_limited(self):
        url = reverse("education_api:article-list")
        with mock.patch.object(AnonRateThrottle, "rate", "3/min", create=True):
            codes = [self.client.get(url).status_code for _ in range(4)]
        self.assertEqual(codes, [200, 200, 200, 429])


class APIDocsTest(APITestCase):
    def test_schema_and_docs_pages(self):
        schema = self.client.get(reverse("api-schema"), {"format": "json"})
        self.assertEqual(schema.status_code, 200)
        paths = schema.json()["paths"]
        self.assertIn("/api/v1/auth/register/", paths)
        self.assertIn("/api/v1/learn/articles/", paths)
        self.assertEqual(self.client.get(reverse("api-docs")).status_code, 200)
        self.assertEqual(self.client.get(reverse("api-redoc")).status_code, 200)
