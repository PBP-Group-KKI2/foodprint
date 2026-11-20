from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from analytics.models import DashboardPreset
from main.models import WasteReport


class AnalyticsAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="org", password="test-password")
        self.other = User.objects.create_user(username="other", password="test-password")
        for city, severity in [("Depok", "HIGH"), ("Depok", "LOW"), ("Bogor", "HIGH")]:
            WasteReport.objects.create(
                reporter=self.user, title="Report", latitude=0, longitude=0,
                city=city, severity=severity,
            )
        self.preset = DashboardPreset.objects.create(user=self.user, name="Depok only", city="Depok")
        self.summary_url = reverse("analytics_api:summary")
        self.list_url = reverse("analytics_api:preset-list")
        self.detail_url = reverse("analytics_api:preset-detail", args=[self.preset.pk])

    def test_public_summary(self):
        response = self.client.get(self.summary_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_reports"], 3)
        self.assertEqual(response.data["by_city"][0], {"label": "Depok", "total": 2})
        self.assertIn({"label": "High", "total": 2}, response.data["by_severity"])

    def test_summary_with_preset(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.summary_url, {"preset": self.preset.pk})
        self.assertEqual(response.data["total_reports"], 2)

    def test_presets_require_login(self):
        self.assertEqual(self.client.get(self.list_url).status_code, status.HTTP_403_FORBIDDEN)

    def test_create_and_validate_preset(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(self.list_url, {"name": "High only", "severity": "HIGH"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.post(self.list_url, {"name": "Bad", "severity": "HUGE"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("severity", response.data)

    def test_other_users_preset_is_hidden(self):
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(self.list_url).data, [])
        self.assertEqual(self.client.delete(self.detail_url).status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.delete(self.detail_url).status_code, status.HTTP_204_NO_CONTENT)
