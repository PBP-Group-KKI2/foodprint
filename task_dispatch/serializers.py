from django.utils import timezone
from rest_framework import serializers

from main.serializers import WasteReportSerializer
from task_dispatch.models import CollectionTask


class CollectionTaskSerializer(serializers.ModelSerializer):
    # Closing has its own endpoint, so it isn't offered here (same as TaskUpdateForm).
    status = serializers.ChoiceField(
        choices=[
            (CollectionTask.Status.CLAIMED, CollectionTask.Status.CLAIMED.label),
            (CollectionTask.Status.IN_PROGRESS, CollectionTask.Status.IN_PROGRESS.label),
        ],
        required=False,
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    official = serializers.CharField(source="official.username", read_only=True)
    report = WasteReportSerializer(read_only=True)

    class Meta:
        model = CollectionTask
        fields = [
            "id", "report", "official", "status", "status_label", "is_open",
            "scheduled_for", "notes", "closing_note",
            "claimed_at", "updated_at", "closed_at",
        ]
        read_only_fields = ["id", "closing_note", "claimed_at", "updated_at", "closed_at"]

    def validate_scheduled_for(self, value):
        # Same rule as TaskUpdateForm: pickup can be today or later, never in the past.
        if value and value < timezone.localdate():
            raise serializers.ValidationError("The pickup date can't be in the past.")
        return value


class TaskCloseSerializer(serializers.Serializer):
    closing_note = serializers.CharField()

    def validate_closing_note(self, value):
        note = value.strip()
        if len(note) < 5:
            raise serializers.ValidationError("Please describe what was done (at least 5 characters).")
        return note
