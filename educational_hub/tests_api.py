from django.contrib.auth.models import User
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from educational_hub.models import Article, Favorite
from educational_hub.views import LIKE_RATE_LIMIT

CONTENT = "Sort your scraps into fruit peels, cooked leftovers, and bones before composting."


class ArticleAPITest(APITestCase):
    def setUp(self):
        cache.clear()  # rate limits and the comment cooldown live in the cache
        self.author = User.objects.create_user(username="author", password="test-password")
        self.reader = User.objects.create_user(username="reader", password="test-password")
        self.article = Article.objects.create(
            author=self.author, title="Composting basics", category="COMPOSTING", content=CONTENT,
        )
        self.list_url = reverse("education_api:article-list")
        self.detail_url = reverse("education_api:article-detail", args=[self.article.pk])
        self.like_url = reverse("education_api:article-like", args=[self.article.pk])
        self.comments_url = reverse("education_api:article-comments", args=[self.article.pk])
        self.saved_url = reverse("education_api:article-saved")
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
        # 401 (not 403) tells the app to sign in first.
        self.assertEqual(self.client.post(self.list_url, self.payload, format="json").status_code, 401)
        self.assertEqual(self.client.post(self.like_url).status_code, 401)
        self.assertEqual(self.client.post(self.comments_url, {"content": "Hi"}, format="json").status_code, 401)
        self.assertEqual(self.client.get(self.saved_url).status_code, 401)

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


class ArticleTokenAPITest(APITestCase):
    """The mobile app sends "Authorization: Token <key>" instead of a session cookie."""

    def setUp(self):
        cache.clear()
        self.author = User.objects.create_user(username="author", password="test-password")
        self.reader = User.objects.create_user(username="reader", password="test-password")
        self.article = Article.objects.create(
            author=self.author, title="Composting basics", category="COMPOSTING", content=CONTENT,
        )
        self.other = Article.objects.create(
            author=self.author, title="Sorting packaging", category="SORTING", content=CONTENT,
        )
        self.detail_url = reverse("education_api:article-detail", args=[self.article.pk])
        self.like_url = reverse("education_api:article-like", args=[self.article.pk])
        self.favorite_url = reverse("education_api:article-favorite", args=[self.article.pk])
        self.comments_url = reverse("education_api:article-comments", args=[self.article.pk])
        self.saved_url = reverse("education_api:article-saved")

    def _use_token(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def test_token_user_can_like_save_and_comment(self):
        self._use_token(self.reader)
        response = self.client.post(self.like_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["is_liked"])

        response = self.client.post(self.favorite_url)
        self.assertTrue(response.data["is_favorited"])
        self.assertEqual(response.data["favorite_count"], 1)

        response = self.client.post(self.comments_url, {"content": "Great tips!"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["author"], "reader")

    def test_detail_shows_the_token_users_own_state(self):
        Favorite.objects.create(article=self.article, user=self.reader)
        self._use_token(self.reader)
        response = self.client.get(self.detail_url)
        self.assertTrue(response.data["is_favorited"])
        self.assertFalse(response.data["can_manage"])

        self._use_token(self.author)
        self.assertTrue(self.client.get(self.detail_url).data["can_manage"])

    def test_bad_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        self.assertEqual(self.client.post(self.like_url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_reader_gets_403_when_changing_someone_elses_article(self):
        self._use_token(self.reader)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_opening_an_article_counts_a_view(self):
        self.client.get(self.detail_url)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.data["views"], 2)
        self.article.refresh_from_db()
        self.assertEqual(self.article.views, 2)
        # Listing articles doesn't count as reading them.
        self.client.get(reverse("education_api:article-list"))
        self.article.refresh_from_db()
        self.assertEqual(self.article.views, 2)

    def test_saved_list_has_only_my_saved_articles(self):
        Favorite.objects.create(article=self.article, user=self.reader)
        Favorite.objects.create(article=self.other, user=self.author)
        self._use_token(self.reader)
        response = self.client.get(self.saved_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual([a["id"] for a in response.data], [self.article.pk])
        self.assertTrue(response.data[0]["is_favorited"])
        # The saved list takes the same filters as the main list.
        self.assertEqual(len(self.client.get(self.saved_url, {"category": "SORTING"}).data), 0)

    def test_comment_cooldown_answers_429(self):
        self._use_token(self.reader)
        first = self.client.post(self.comments_url, {"content": "First comment"}, format="json")
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        second = self.client.post(self.comments_url, {"content": "Second comment"}, format="json")
        self.assertEqual(second.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Please wait", second.data["detail"])

    def test_duplicate_comment_is_a_field_error(self):
        self._use_token(self.reader)
        self.client.post(self.comments_url, {"content": "Same text"}, format="json")
        cache.clear()  # skip the cooldown so only the duplicate rule applies
        response = self.client.post(self.comments_url, {"content": "Same text"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("content", response.data)

    def test_reactions_share_the_website_rate_limit(self):
        self._use_token(self.reader)
        limit, _ = LIKE_RATE_LIMIT
        for _ in range(limit):
            self.assertEqual(self.client.post(self.like_url).status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.post(self.like_url).status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class ArticleListQueryTest(APITestCase):
    """The list costs the same number of queries for 1 article or 20."""

    def setUp(self):
        cache.clear()
        self.reader = User.objects.create_user(username="reader", password="test-password")
        token, _ = Token.objects.get_or_create(user=self.reader)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        self.url = reverse("education_api:article-list")

    def _add_articles(self, count):
        from educational_hub.models import Comment, Like

        for i in range(count):
            author = User.objects.create_user(username=f"writer{Article.objects.count()}", password="x")
            article = Article.objects.create(
                author=author, title=f"Guide {Article.objects.count()}", category="BASICS", content=CONTENT,
            )
            Like.objects.create(article=article, user=self.reader)
            Favorite.objects.create(article=article, user=self.reader)
            Comment.objects.create(article=article, author=author, content="Thanks for this.")

    def _queries_for_list(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(a["is_liked"] and a["is_favorited"] for a in response.data))
        return len(queries)

    def test_query_count_does_not_grow_with_articles(self):
        self._add_articles(1)
        one = self._queries_for_list()
        self._add_articles(19)
        twenty = self._queries_for_list()
        self.assertEqual(one, twenty)
