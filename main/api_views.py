from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import (
    SAFE_METHODS, IsAuthenticated, IsAuthenticatedOrReadOnly,
)
from rest_framework.response import Response

from main.models import Profile, WasteReport
from main.serializers import ProfileSerializer, WasteReportSerializer
from main.views import MAX_PINS, _can_manage, _filtered_reports
from rewards.views import award_points


# ============================================================
# Reporting & Mapping
# ============================================================

# Session login for the website's browsable API, token login for the mobile app.
@api_view(["GET", "HEAD", "POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticatedOrReadOnly])
def report_list(request):
    if request.method in ("GET", "HEAD"):
        reports, _ = _filtered_reports(request)
        serializer = WasteReportSerializer(
            reports[:MAX_PINS], many=True, context={"request": request},
        )
        return Response(serializer.data)

    serializer = WasteReportSerializer(data=request.data, context={"request": request})
    serializer.is_valid(raise_exception=True)
    serializer.save(reporter=request.user)
    award_points(request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticatedOrReadOnly])
def report_detail(request, report_id):
    report = get_object_or_404(WasteReport.objects.select_related("reporter"), pk=report_id)

    if request.method in SAFE_METHODS:
        serializer = WasteReportSerializer(report, context={"request": request})
        return Response(serializer.data)

    if not _can_manage(request.user, report):
        raise PermissionDenied("You can only change your own reports.")

    if request.method == "DELETE":
        report.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = WasteReportSerializer(
        report, data=request.data, partial=request.method == "PATCH",
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


# ============================================================
# Profile
# ============================================================

@api_view(["GET", "HEAD", "PATCH"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticated])
def my_profile(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)

    if request.method in SAFE_METHODS:
        return Response(ProfileSerializer(profile).data)

    serializer = ProfileSerializer(profile, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)
