from django.urls import path

from educational_hub import api_views

app_name = "education_api"

urlpatterns = [
    path("articles/", api_views.article_list, name="article-list"),
    path("articles/saved/", api_views.saved_article_list, name="article-saved"),
    path("articles/<int:article_id>/", api_views.article_detail, name="article-detail"),
    path("articles/<int:article_id>/like/", api_views.article_like, name="article-like"),
    path("articles/<int:article_id>/favorite/", api_views.article_favorite, name="article-favorite"),
    path("articles/<int:article_id>/comments/", api_views.article_comments, name="article-comments"),
]
