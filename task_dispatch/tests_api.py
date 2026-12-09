from datetime import timedelta

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from main.models import Profile, WasteReport
from task_dispatch.models import CollectionTask


class TaskAPITest(APITestCase):
    def setUp(self):
        self.official = User.objects.create_user(username="official", password="test-password")
        self.second_official = User.objects.create_user(username="official2", password="test-password")
        self.citizen = User.objects.create_user(username="citizen", password="test-password")
        Profile.objects.create(user=self.official, role="OFFICIAL")
        Profile.objects.create(user=self.second_official, role="OFFICIAL")
        Profile.objects.create(user=self.citizen, role="USERS")
        self.report = WasteReport.objects.create(
            reporter=self.citizen, title="Pile of fruit peels", latitude=0, longitude=0,
        )
        self.claim_url = reverse("dispatch_api:claim-report", args=[self.report.pk])

    def _claim(self, user):
        self.client.force_authenticate(user=user)
        return self.client.post(self.claim_url)

    def test_citizens_are_rejected(self):
        self.client.force_authenticate(user=self.citizen)
        self.assertEqual(self.client.get(reverse("dispatch_api:pending-reports")).status_code, 403)
        self.assertEqual(self.client.post(self.claim_url).status_code, 403)

    def test_pending_and_claim(self):
        self.client.force_authenticate(user=self.official)
        response = self.client.get(reverse("dispatch_api:pending-reports"))
        self.assertEqual([r["id"] for r in response.data], [self.report.pk])

        response = self._claim(self.official)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["report"]["status"], "IN_PROGRESS")
        self.assertEqual(self._claim(self.second_official).status_code, status.HTTP_409_CONFLICT)
        self.client.force_authenticate(user=self.official)
        self.assertEqual(len(self.client.get(reverse("dispatch_api:task-list")).data), 1)

    def test_update_close_and_permissions(self):
        task_id = self._claim(self.official).data["id"]
        detail_url = reverse("dispatch_api:task-detail", args=[task_id])
        close_url = reverse("dispatch_api:task-close", args=[task_id])

        self.client.force_authenticate(user=self.second_official)
        self.assertEqual(self.client.patch(detail_url, {"notes": "Mine now"}, format="json").status_code, 403)

        self.client.force_authenticate(user=self.official)
        response = self.client.patch(detail_url, {"status": "CLOSED"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.patch(detail_url, {"status": "IN_PROGRESS", "notes": "Truck B"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(self.client.post(close_url, {"closing_note": "ok"}, format="json").status_code, 400)
        response = self.client.post(close_url, {"closing_note": "Collected 3 bags"}, format="json")
        self.assertEqual(response.data["status"], "CLOSED")
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, WasteReport.Status.RESOLVED)
        self.assertEqual(self.client.post(close_url, {"closing_note": "Again please"}, format="json").status_code, 409)

    def test_pickup_date_today_or_later(self):
        task_id = self._claim(self.official).data["id"]
        detail_url = reverse("dispatch_api:task-detail", args=[task_id])
        today = timezone.localdate()

        yesterday = (today - timedelta(days=1)).isoformat()
        response = self.client.patch(detail_url, {"scheduled_for": yesterday}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("scheduled_for", response.data)

        response = self.client.patch(detail_url, {"scheduled_for": today.isoformat()}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["scheduled_for"], today.isoformat())

    def test_release(self):
        task_id = self._claim(self.official).data["id"]
        response = self.client.post(reverse("dispatch_api:task-release", args=[task_id]))
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(CollectionTask.objects.exists())
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, WasteReport.Status.REPORTED)


class TaskTokenAPITest(APITestCase):
    """The mobile app signs in with a token instead of the session cookie."""

    def setUp(self):
        self.official = User.objects.create_user(username="official", password="test-password")
        self.citizen = User.objects.create_user(username="citizen", password="test-password")
        Profile.objects.create(user=self.official, role="OFFICIAL")
        Profile.objects.create(user=self.citizen, role="USERS")
        self.report = WasteReport.objects.create(
            reporter=self.citizen, title="Pile of fruit peels", latitude=0, longitude=0,
        )

    def _login(self, username):
        response = self.client.post(
            reverse("main_api:login"), {"username": username, "password": "test-password"}, format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return response.data

    def test_login_says_who_can_dispatch(self):
        self.assertTrue(self._login("official")["is_dispatcher"])
        self.assertFalse(self._login("citizen")["is_dispatcher"])

    def test_official_works_on_a_task_with_a_token(self):
        token = self._login("official")["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")

        pending = self.client.get(reverse("dispatch_api:pending-reports"))
        self.assertEqual([r["id"] for r in pending.data], [self.report.pk])

        claimed = self.client.post(reverse("dispatch_api:claim-report", args=[self.report.pk]))
        self.assertEqual(claimed.status_code, status.HTTP_201_CREATED)
        task_id = claimed.data["id"]

        pickup = (timezone.localdate() + timedelta(days=1)).isoformat()
        updated = self.client.patch(
            reverse("dispatch_api:task-detail", args=[task_id]),
            {"status": "IN_PROGRESS", "scheduled_for": pickup}, format="json",
        )
        self.assertEqual(updated.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.client.get(reverse("dispatch_api:task-list")).data), 1)

        closed = self.client.post(
            reverse("dispatch_api:task-close", args=[task_id]), {"closing_note": "Collected 3 bags"}, format="json",
        )
        self.assertEqual(closed.data["status"], "CLOSED")

    def test_citizen_token_is_rejected(self):
        token = self._login("citizen")["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get(reverse("dispatch_api:pending-reports")).status_code, 403)

    def test_bad_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        response = self.client.get(reverse("dispatch_api:task-list"))
        self.assertEqual(response.status_code, 403)
        self.assertIn("token", response.data["detail"].lower())
