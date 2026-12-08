from rest_framework import serializers

from main.models import Profile, WasteReport


class WasteReportSerializer(serializers.ModelSerializer):
    waste_type_label = serializers.CharField(source="get_waste_type_display", read_only=True)
    severity_label = serializers.CharField(source="get_severity_display", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    reporter = serializers.CharField(source="reporter.username", read_only=True)
    is_owner = serializers.SerializerMethodField()
    can_manage = serializers.SerializerMethodField()

    class Meta:
        model = WasteReport
        fields = [
            "id", "title", "description",
            "waste_type", "waste_type_label",
            "severity", "severity_label",
            "status", "status_label",
            "latitude", "longitude", "location_name", "city", "district",
            "reporter", "is_owner", "can_manage", "created_at", "updated_at",
        ]
        # Status follows the collection task, so reporters can't set it.
        read_only_fields = ["id", "status", "created_at", "updated_at"]

    def validate_title(self, value):
        value = value.strip()
        if len(value) < 3:
            raise serializers.ValidationError("Title must be at least 3 characters.")
        return value

    def validate_latitude(self, value):
        return round(value, 6)

    def validate_longitude(self, value):
        return round(value, 6)

    def validate_city(self, value):
        return " ".join(value.split())

    def validate_district(self, value):
        return " ".join(value.split())

    def get_is_owner(self, obj):
        request = self.context.get("request")
        return request is not None and obj.is_owned_by(request.user)

    def get_can_manage(self, obj):
        # Owner or staff: the same rule the edit/delete endpoints enforce.
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return False
        return obj.is_owned_by(user) or user.is_staff


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    role_label = serializers.CharField(source="get_role_display", read_only=True)
    rank_label = serializers.CharField(read_only=True)

    class Meta:
        model = Profile
        fields = ["username", "role", "role_label", "email", "points", "rank_label", "show_rank"]
        # The role is chosen at registration; points only come from activity.
        read_only_fields = ["role", "points"]

    def update(self, instance, validated_data):
        profile = super().update(instance, validated_data)
        if "email" in validated_data:
            instance.user.email = profile.email or ""
            instance.user.save(update_fields=["email"])
        return profile
