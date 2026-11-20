from rest_framework import serializers

from main.models import (
    CIVIC_THRESHOLD, CONCISE_THRESHOLD, CRITICAL_THRESHOLD, POINTS_PER_POST, Profile,
)

RANK_THRESHOLDS = [
    ("COMMON", 0),
    ("CIVIC", CIVIC_THRESHOLD),
    ("CRITICAL", CRITICAL_THRESHOLD),
    ("CONCISE", CONCISE_THRESHOLD),
]


class RewardSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    rank = serializers.CharField(read_only=True)
    rank_label = serializers.CharField(read_only=True)
    points_per_report = serializers.SerializerMethodField()
    next_rank = serializers.SerializerMethodField()
    points_to_next_rank = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = [
            "username", "points", "rank", "rank_label", "show_rank",
            "points_per_report", "next_rank", "points_to_next_rank",
        ]
        read_only_fields = fields

    def get_points_per_report(self, obj):
        return POINTS_PER_POST

    def _next_threshold(self, obj):
        for rank, threshold in RANK_THRESHOLDS:
            if obj.points < threshold:
                return rank, threshold
        return None, None

    def get_next_rank(self, obj):
        rank, _ = self._next_threshold(obj)
        return Profile.RANK_LABELS[rank] if rank else None

    def get_points_to_next_rank(self, obj):
        _, threshold = self._next_threshold(obj)
        return threshold - obj.points if threshold is not None else 0
