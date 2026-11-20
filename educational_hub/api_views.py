from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import (
    SAFE_METHODS, IsAuthenticated, IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response

from educational_hub.forms import ArticleFilterForm
from educational_hub.models import Article, Favorite, Like
from educational_hub.serializers import ArticleSerializer, CommentSerializer
from educational_hub.views import _articles_for, filter_articles


@api_view(["GET", "HEAD", "POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticatedOrReadOnly])
def article_list(request):
    if request.method in ("GET", "HEAD"):
        filter_form = ArticleFilterForm(request.query_params or None)
        articles, _ = filter_articles(_articles_for(request.user), filter_form)
        serializer = ArticleSerializer(articles, many=True, context={"request": request})
        return Response(serializer.data)

    serializer = ArticleSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    article = serializer.save(author=request.user)
    article = _articles_for(request.user).get(pk=article.pk)
    serializer = ArticleSerializer(article, context={"request": request})
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticatedOrReadOnly])
def article_detail(request, article_id):
    article = get_object_or_404(_articles_for(request.user), pk=article_id)

    if request.method in SAFE_METHODS:
        serializer = ArticleSerializer(article, context={"request": request})
        return Response(serializer.data)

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
    # The unique constraint keeps this to one row per user.
    reaction, created = model.objects.get_or_create(article=article, user=request.user)
    if not created:
        reaction.delete()
    article = _articles_for(request.user).get(pk=article_id)
    return Response(ArticleSerializer(article, context={"request": request}).data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def article_like(request, article_id):
    return _toggle_reaction(request, article_id, Like)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticated])
def article_favorite(request, article_id):
    return _toggle_reaction(request, article_id, Favorite)


@api_view(["GET", "HEAD", "POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([IsAuthenticatedOrReadOnly])
def article_comments(request, article_id):
    article = get_object_or_404(Article, pk=article_id)

    if request.method in ("GET", "HEAD"):
        comments = article.comments.select_related("author")
        return Response(CommentSerializer(comments, many=True).data)

    serializer = CommentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save(article=article, author=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)
