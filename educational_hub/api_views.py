from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import (
    SAFE_METHODS, IsAuthenticated, IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response

from educational_hub.decorators import RATE_LIMIT_MESSAGE, is_rate_limited
from educational_hub.forms import ArticleFilterForm
from educational_hub.models import Article, Favorite, Like
from educational_hub.serializers import ArticleSerializer, CommentSerializer
from educational_hub.views import (
    ARTICLE_RATE_LIMIT, COMMENT_COOLDOWN_MESSAGE, COMMENT_RATE_LIMIT,
    DUPLICATE_COMMENT_MESSAGE, LIKE_RATE_LIMIT, _articles_for, count_view,
    filter_articles, is_duplicate_comment, start_comment_cooldown,
)

# The mobile app signs in with a token (POST /api/v1/auth/login/); the website's
# browsable API keeps using the session. Token goes first so a request without
# credentials gets 401 Unauthorized ("sign in first") instead of 403 Forbidden,
# which the app keeps for "signed in, but not allowed" (e.g. editing someone
# else's article).
AUTHENTICATION = [TokenAuthentication, SessionAuthentication]


def _check_rate_limit(request, scope, limits):
    """Share the website's per-user limits; over the limit answers 429."""
    if is_rate_limited(request, scope, *limits):
        raise Throttled(detail=RATE_LIMIT_MESSAGE)


def _serialize(request, articles, many=False):
    return ArticleSerializer(articles, many=many, context={"request": request}).data


# Shown in the API docs (/api/docs/).
FILTERS = [
    OpenApiParameter("q", str, description="Search in the title, summary and text."),
    OpenApiParameter("category", str, description="BASICS, SORTING, COMPOSTING, REDUCING or COMMUNITY."),
]


@extend_schema(methods=["GET"], parameters=FILTERS, responses=ArticleSerializer(many=True),
               summary="List articles, newest first")
@extend_schema(methods=["POST"], request=ArticleSerializer, responses={201: ArticleSerializer},
               summary="Publish an article")
@api_view(["GET", "HEAD", "POST"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticatedOrReadOnly])
def article_list(request):
    if request.method in ("GET", "HEAD"):
        filter_form = ArticleFilterForm(request.query_params or None)
        articles, _ = filter_articles(_articles_for(request.user), filter_form)
        return Response(_serialize(request, articles, many=True))

    _check_rate_limit(request, "article", ARTICLE_RATE_LIMIT)
    serializer = ArticleSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    article = serializer.save(author=request.user)
    article = _articles_for(request.user).get(pk=article.pk)
    return Response(_serialize(request, article), status=status.HTTP_201_CREATED)


@extend_schema(parameters=FILTERS, responses=ArticleSerializer(many=True),
               summary="The signed-in user's saved articles")
@api_view(["GET", "HEAD"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticated])
def saved_article_list(request):
    """The signed-in user's saved (favorited) articles, with the same filters as the list."""
    filter_form = ArticleFilterForm(request.query_params or None)
    saved = _articles_for(request.user).filter(is_favorited=True)
    articles, _ = filter_articles(saved, filter_form)
    return Response(_serialize(request, articles, many=True))


@extend_schema(methods=["GET"], responses=ArticleSerializer,
               summary="One article (counts a view)")
@extend_schema(methods=["PUT", "PATCH"], request=ArticleSerializer, responses=ArticleSerializer,
               summary="Edit an article (author or staff)")
@extend_schema(methods=["DELETE"], responses={204: None}, summary="Delete an article (author or staff)")
@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticatedOrReadOnly])
def article_detail(request, article_id):
    article = get_object_or_404(_articles_for(request.user), pk=article_id)

    if request.method in SAFE_METHODS:
        if request.method == "GET":
            count_view(article)
        return Response(_serialize(request, article))

    if not article.can_be_managed_by(request.user):
        raise PermissionDenied("You can only change your own articles.")

    if request.method == "DELETE":
        article.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = ArticleSerializer(
        article, data=request.data, partial=request.method == "PATCH",
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


def _toggle_reaction(request, article_id, model):
    article = get_object_or_404(Article, pk=article_id)
    _check_rate_limit(request, "reaction", LIKE_RATE_LIMIT)
    # The unique constraint keeps this to one row per user.
    reaction, created = model.objects.get_or_create(article=article, user=request.user)
    if not created:
        reaction.delete()
    article = _articles_for(request.user).get(pk=article_id)
    return Response(_serialize(request, article))


@extend_schema(request=None, responses=ArticleSerializer,
               summary="Like or un-like; answers with the updated article")
@api_view(["POST"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticated])
def article_like(request, article_id):
    return _toggle_reaction(request, article_id, Like)


@extend_schema(request=None, responses=ArticleSerializer,
               summary="Save or un-save; answers with the updated article")
@api_view(["POST"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticated])
def article_favorite(request, article_id):
    return _toggle_reaction(request, article_id, Favorite)


@extend_schema(methods=["GET"], responses=CommentSerializer(many=True), summary="An article's comments")
@extend_schema(methods=["POST"], request=CommentSerializer, responses={201: CommentSerializer},
               summary="Post a comment (30 s cooldown)")
@api_view(["GET", "HEAD", "POST"])
@authentication_classes(AUTHENTICATION)
@permission_classes([IsAuthenticatedOrReadOnly])
def article_comments(request, article_id):
    article = get_object_or_404(Article, pk=article_id)

    if request.method in ("GET", "HEAD"):
        comments = article.comments.select_related("author")
        return Response(CommentSerializer(comments, many=True).data)

    _check_rate_limit(request, "comment", COMMENT_RATE_LIMIT)
    serializer = CommentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)

    # Same rules as the website's comment form.
    if is_duplicate_comment(request.user, article, serializer.validated_data["content"]):
        raise ValidationError({"content": [DUPLICATE_COMMENT_MESSAGE]})
    if not start_comment_cooldown(request.user):
        raise Throttled(detail=COMMENT_COOLDOWN_MESSAGE)

    serializer.save(article=article, author=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)
