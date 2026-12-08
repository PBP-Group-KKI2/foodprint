from django.contrib.auth.models import User
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from educational_hub.models import Article

CONTENT = "Sort your scraps into fruit peels, cooked leftovers, and bones before composting."


class ArticleAPITest(APITestCase):
    def setUp(self):
        self.author = User.objects.create_user(username="author", password="test-password")
        self.reader = User.objects.create_user(username="reader", password="test-password")
        self.article = Article.objects.create(
            author=self.author, title="Composting basics", category="COMPOSTING", content=CONTENT,
        )
        self.list_url = reverse("education_api:article-list")
        self.detail_url = reverse("education_api:article-detail", args=[self.article.pk])
        self.like_url = reverse("education_api:article-like", args=[self.article.pk])
        self.comments_url = reverse("education_api:article-comments", args=[self.article.pk])
        self.payload = {"title": "Reducing waste at home", "category": "REDUCING", "content": CONTENT}

    def test_public_list_detail_and_filter(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data[0]["author"], "author")
        self.assertEqual(response.data[0]["like_count"], 0)
        self.assertFalse(response.data[0]["is_liked"])
        self.assertEqual(len(self.client.get(self.list_url, {"category": "SORTING"}).data), 0)
        self.assertEqual(len(self.client.get(self.list_url, {"q": "compost"}).data), 1)
        self.assertEqual(self.client.get(self.detail_url).status_code, status.HTTP_200_OK)

    def test_guest_cannot_write(self):
        self.assertEqual(self.client.post(self.list_url, self.payload, format="json").status_code, 403)
        self.assertEqual(self.client.post(self.like_url).status_code, 403)
        self.assertEqual(self.client.post(self.comments_url, {"content": "Hi"}, format="json").status_code, 403)

    def test_create_and_validation(self):
        self.client.force_authenticate(user=self.author)
        response = self.client.post(self.list_url, self.payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["can_manage"])

        for changes, field in [
            ({"content": "Too short"}, "content"),
            ({"title": "COMPOSTING BASICS"}, "title"),
        ]:
            response = self.client.post(self.list_url, {**self.payload, **changes}, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
            self.assertIn(field, response.data)

    def test_only_author_can_change(self):
        self.client.force_authenticate(user=self.reader)
        self.assertEqual(self.client.patch(self.detail_url, {"title": "Changed title"}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(self.detail_url).status_code, 403)

        self.client.force_authenticate(user=self.author)
        response = self.client.patch(self.detail_url, {"title": "Changed title"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.delete(self.detail_url).status_code, status.HTTP_204_NO_CONTENT)

    def test_like_toggles(self):
        self.client.force_authenticate(user=self.reader)
        response = self.client.post(self.like_url)
        self.assertTrue(response.data["is_liked"])
        self.assertEqual(response.data["like_count"], 1)
        response = self.client.post(self.like_url)
        self.assertFalse(response.data["is_liked"])
        self.assertEqual(response.data["like_count"], 0)

    def test_comments(self):
        self.client.force_authenticate(user=self.reader)
        response = self.client.post(self.comments_url, {"content": "Great tips!"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        response = self.client.post(self.comments_url, {"content": " "}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.comments_url).data[0]["author"], "reader")
