from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from main.models import POINTS_PER_POST, Profile, WasteReport


class MobileAuthAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="citizen", password="test-password")
        Profile.objects.create(user=self.user)
        self.login_url = reverse("main_api:login")
        self.logout_url = reverse("main_api:logout")
        self.reports_url = reverse("main_api:report-list")
        self.payload = {
            "title": "Bread near the gate", "waste_type": "FOOD", "severity": "LOW",
            "latitude": -6.36, "longitude": 106.82, "city": "Depok", "district": "Beji",
        }

    def _login(self):
        response = self.client.post(
            self.login_url, {"username": "citizen", "password": "test-password"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data["token"]

    def test_login_returns_token(self):
        response = self.client.post(
            self.login_url, {"username": " citizen ", "password": "test-password"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["username"], "citizen")
        self.assertEqual(response.data["token"], Token.objects.get(user=self.user).key)

    def test_login_reuses_the_same_token(self):
        self.assertEqual(self._login(), self._login())

    def test_wrong_password(self):
        response = self.client.post(
            self.login_url, {"username": "citizen", "password": "nope"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data["detail"], "Wrong username or password.")

    def test_missing_fields(self):
        response = self.client.post(self.login_url, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_can_create_report_without_csrf(self):
        token = self._login()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        response = self.client.post(self.reports_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["reporter"], "citizen")
        self.assertTrue(response.data["is_owner"])
        self.assertEqual(WasteReport.objects.get().reporter, self.user)
        self.assertEqual(Profile.objects.get(user=self.user).points, POINTS_PER_POST)

    def test_token_marks_own_reports(self):
        WasteReport.objects.create(reporter=self.user, title="Mine", latitude=-6.3, longitude=106.8)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self._login()}")
        response = self.client.get(self.reports_url)
        self.assertTrue(response.data[0]["is_owner"])

    def test_bad_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        response = self.client.post(self.reports_url, self.payload, format="json")
        self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))
        self.assertFalse(WasteReport.objects.exists())

    def test_logout_deletes_token(self):
        token = self._login()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.post(self.logout_url).status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Token.objects.filter(key=token).exists())
        response = self.client.post(self.reports_url, self.payload, format="json")
        self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_can_manage_flag(self):
        mine = WasteReport.objects.create(reporter=self.user, title="Mine", latitude=-6.3, longitude=106.8)
        other_user = User.objects.create_user(username="other", password="x-password")
        WasteReport.objects.create(reporter=other_user, title="Theirs", latitude=-6.3, longitude=106.8)
        # Guests can't manage anything.
        self.assertFalse(any(r["can_manage"] for r in self.client.get(self.reports_url).data))
        # The owner manages only their own report.
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self._login()}")
        flags = {r["title"]: r["can_manage"] for r in self.client.get(self.reports_url).data}
        self.assertEqual(flags, {"Mine": True, "Theirs": False})
        # Staff manage every report.
        self.user.is_staff = True
        self.user.save()
        flags = {r["title"]: r["can_manage"] for r in self.client.get(self.reports_url).data}
        self.assertEqual(flags, {"Mine": True, "Theirs": True})
        self.assertEqual(mine.pk, WasteReport.objects.get(title="Mine").pk)

    def test_token_owner_can_edit_and_delete(self):
        token = self._login()
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        created = self.client.post(self.reports_url, self.payload, format="json").data
        detail_url = reverse("main_api:report-detail", args=[created["id"]])
        response = self.client.patch(detail_url, {"severity": "HIGH"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["severity"], "HIGH")
        self.assertEqual(self.client.delete(detail_url).status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(WasteReport.objects.exists())

    def test_token_cannot_edit_someone_elses_report(self):
        other_user = User.objects.create_user(username="other", password="x-password")
        report = WasteReport.objects.create(reporter=other_user, title="Theirs", latitude=-6.3, longitude=106.8)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self._login()}")
        detail_url = reverse("main_api:report-detail", args=[report.pk])
        response = self.client.patch(detail_url, {"title": "Hacked"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete(detail_url).status_code, status.HTTP_403_FORBIDDEN)
