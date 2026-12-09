from rest_framework import serializers

from educational_hub.models import Article, Comment


class ArticleSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    author = serializers.CharField(source="author.username", read_only=True)
    author_role_label = serializers.CharField(read_only=True)
    excerpt = serializers.CharField(read_only=True)
    like_count = serializers.SerializerMethodField()
    favorite_count = serializers.SerializerMethodField()
    comment_count = serializers.SerializerMethodField()
    is_liked = serializers.SerializerMethodField()
    is_favorited = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = Article
        fields = [
            "id", "title", "category", "category_label", "summary", "excerpt", "content",
            "author", "author_role_label", "views",
            "like_count", "favorite_count", "comment_count",
            "is_liked", "is_favorited", "can_manage",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "views", "created_at", "updated_at"]

    # The same rules as ArticleForm, because API input does not go through the form.
    def validate_title(self, value):
        title = value.strip()
        if len(title) < 5:
            raise serializers.ValidationError("Title must be at least 5 characters.")
        author = self.instance.author if self.instance else self.context["request"].user
        duplicates = Article.objects.filter(author=author, title__iexact=title)
        if self.instance:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("You already published an article with this title.")
        return title

    def validate_summary(self, value):
        return value.strip()

    def validate_content(self, value):
        content = value.strip()
        if len(content) < 50:
            raise serializers.ValidationError("Article must be at least 50 characters.")
        return content

    # Counts and the user's like/save state come from the annotations in
    # views._articles_for; a freshly created article doesn't have them yet.
    def get_like_count(self, obj) -> int:
        return obj.like_count if hasattr(obj, "like_count") else obj.likes.count()

    def get_favorite_count(self, obj) -> int:
        return obj.favorite_count if hasattr(obj, "favorite_count") else obj.favorites.count()

    def get_comment_count(self, obj) -> int:
        return obj.comment_count if hasattr(obj, "comment_count") else obj.comments.count()

    def _user(self):
        request = self.context.get("request")
        return request.user if request else None

    def get_is_liked(self, obj) -> bool:
        user = self._user()
        if user is None or not user.is_authenticated:
            return False
        return obj.is_liked if hasattr(obj, "is_liked") else obj.likes.filter(user=user).exists()

    def get_is_favorited(self, obj) -> bool:
        user = self._user()
        if user is None or not user.is_authenticated:
            return False
        if hasattr(obj, "is_favorited"):
            return obj.is_favorited
        return obj.favorites.filter(user=user).exists()

    def get_can_manage(self, obj) -> bool:
        user = self._user()
        return user is not None and obj.can_be_managed_by(user)


class CommentSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="author.username", read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "author", "content", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_content(self, value):
        content = value.strip()
        if len(content) < 2:
            raise serializers.ValidationError("Comment is too short.")
        if len(content) > 1000:
            raise serializers.ValidationError("Comment must be 1000 characters or fewer.")
        return content
