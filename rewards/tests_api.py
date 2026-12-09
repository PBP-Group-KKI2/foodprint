from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from main.models import CIVIC_THRESHOLD, Profile


class RewardAPITest(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="citizen", password="test-password")
        Profile.objects.create(user=self.user, points=40)
        self.url = reverse("rewards_api:rewards")
        self.toggle_url = reverse("rewards_api:toggle-rank")

    def test_requires_login(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post(self.toggle_url).status_code, status.HTTP_403_FORBIDDEN)

    def test_shows_points_and_next_rank(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["rank_label"], "Common")
        self.assertEqual(response.data["next_rank"], "Civic")
        self.assertEqual(response.data["points_to_next_rank"], CIVIC_THRESHOLD - 40)

    def test_toggle_rank(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.post(self.toggle_url)
        self.assertFalse(response.data["show_rank"])
        response = self.client.post(self.toggle_url)
        self.assertTrue(response.data["show_rank"])

    def test_wrong_method(self):
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.get(self.toggle_url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_mobile_token_reads_and_toggles(self):
        token = Token.objects.create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["points"], 40)
        response = self.client.post(self.toggle_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertFalse(response.data["show_rank"])
