from rest_framework import serializers

from analytics.models import DashboardPreset
from main.models import WasteReport


class DashboardPresetSerializer(serializers.ModelSerializer):
    waste_type = serializers.ChoiceField(
        choices=WasteReport.WasteType.choices, required=False, allow_blank=True, allow_null=True,
    )
    severity = serializers.ChoiceField(
        choices=WasteReport.Severity.choices, required=False, allow_blank=True, allow_null=True,
    )

    class Meta:
        model = DashboardPreset
        fields = ["id", "name", "city", "district", "waste_type", "severity", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_name(self, value):
        name = value.strip()
        if not name:
            raise serializers.ValidationError("Name cannot be empty.")
        return name
