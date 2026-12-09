from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient, APITestCase

from main.models import POINTS_PER_POST, Profile, WasteReport


class ReportAPITest(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner", password="test-password")
        self.other = User.objects.create_user(username="other", password="test-password")
        Profile.objects.create(user=self.owner)
        self.report = WasteReport.objects.create(
            reporter=self.owner, title="Rice behind canteen", latitude=-6.36, longitude=106.82,
        )
        self.list_url = reverse("main_api:report-list")
        self.detail_url = reverse("main_api:report-detail", args=[self.report.pk])
        self.payload = {
            "title": "Bread near the gate", "waste_type": "FOOD", "severity": "LOW",
            "latitude": -6.123456789, "longitude": 106.1, "city": "  Depok  ",
        }

    def test_public_list_and_detail(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data[0]["title"], "Rice behind canteen")
        self.assertEqual(response.data[0]["reporter"], "owner")
        self.assertFalse(response.data[0]["is_owner"])
        self.assertEqual(self.client.get(self.detail_url).status_code, status.HTTP_200_OK)

    def test_list_filter(self):
        response = self.client.get(self.list_url, {"q": "not-found"})
        self.assertEqual(response.data, [])

    def test_guest_cannot_write(self):
        self.assertEqual(self.client.post(self.list_url, self.payload, format="json").status_code, 403)
        self.assertEqual(self.client.delete(self.detail_url).status_code, 403)

    def test_create_cleans_input_and_awards_points(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(self.list_url, {**self.payload, "status": "RESOLVED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "REPORTED")
        self.assertEqual(response.data["city"], "Depok")
        self.assertEqual(response.data["latitude"], -6.123457)
        self.assertEqual(Profile.objects.get(user=self.owner).points, POINTS_PER_POST)

    def test_validation(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(self.list_url, {**self.payload, "title": "ab"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)

    def test_only_owner_can_change(self):
        self.client.force_authenticate(user=self.other)
        response = self.client.patch(self.detail_url, {"title": "Changed"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=self.owner)
        response = self.client.patch(self.detail_url, {"title": "Changed"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(self.detail_url).status_code, status.HTTP_204_NO_CONTENT)

    def test_session_write_without_csrf_is_rejected(self):
        client = APIClient(enforce_csrf_checks=True)
        client.login(username="owner", password="test-password")
        response = client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ProfileAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="citizen", password="test-password")
        self.url = reverse("main_api:profile")

    def test_requires_login(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_read_and_update(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role"], "USERS")

        response = self.client.patch(
            self.url, {"email": "citizen@example.com", "role": "OFFICIAL", "points": 999}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["role"], "USERS")
        self.assertEqual(response.data["points"], 0)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "citizen@example.com")

    def test_mobile_token_reads_and_updates(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        response = self.client.patch(self.url, {"email": "mobile@example.com"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, "mobile@example.com")

    def test_invalid_email(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.patch(self.url, {"email": "not-an-email"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
