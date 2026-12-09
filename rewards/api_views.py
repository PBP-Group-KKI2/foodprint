from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from main.models import Profile
from rewards.serializers import RewardSerializer


@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticated])
def my_rewards(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    return Response(RewardSerializer(profile).data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticated])
def toggle_rank(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    profile.show_rank = not profile.show_rank
    profile.save(update_fields=["show_rank"])
    return Response(RewardSerializer(profile).data)
