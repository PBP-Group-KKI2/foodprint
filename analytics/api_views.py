from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.permissions import SAFE_METHODS, AllowAny, IsAuthenticated
from rest_framework.response import Response

from analytics.models import DashboardPreset
from analytics.serializers import DashboardPresetSerializer
from main.models import WasteReport


def _count_by(reports, field, labels=None, order=None):
    rows = reports.exclude(**{field: ""}).values(field).annotate(total=Count("id"))
    labels = labels or {}
    if order is not None:
        counts = {row[field]: row["total"] for row in rows}
        return [{"label": labels.get(key, key), "total": counts.get(key, 0)} for key in order]
    rows = rows.order_by("-total")
    return [{"label": labels.get(row[field], row[field]), "total": row["total"]} for row in rows]


@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([AllowAny])
def summary(request):
    reports = WasteReport.objects.all()

    preset_id = request.query_params.get("preset", "")
    if preset_id.isdigit() and request.user.is_authenticated:
        preset = get_object_or_404(DashboardPreset, pk=preset_id, user=request.user)
        reports = preset.apply_to(reports)
    else:
        if city := request.query_params.get("city", "").strip():
            reports = reports.filter(city__iexact=city)
        if district := request.query_params.get("district", "").strip():
            reports = reports.filter(district__iexact=district)
        if waste_type := request.query_params.get("waste_type", "").strip():
            reports = reports.filter(waste_type=waste_type)
        if severity := request.query_params.get("severity", "").strip():
            reports = reports.filter(severity=severity)
        
    return Response({
        "total_reports": reports.count(),
        "resolved_reports": reports.filter(status=WasteReport.Status.RESOLVED).count(),
        "by_waste_type": _count_by(
            reports, "waste_type", dict(WasteReport.WasteType.choices),
            order=["FOOD", "PACKAGING", "MIXED", "OTHER"],
        ),
        "by_severity": _count_by(
            reports, "severity", dict(WasteReport.Severity.choices),
            order=["LOW", "MEDIUM", "HIGH"],
        ),
        "by_city": _count_by(reports, "city"),
        "by_district": _count_by(reports, "district"),
    })


@api_view(["GET", "HEAD", "POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticated])
def preset_list(request):
    if request.method in ("GET", "HEAD"):
        presets = DashboardPreset.objects.filter(user=request.user)
        return Response(DashboardPresetSerializer(presets, many=True).data)

    serializer = DashboardPresetSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    serializer.save(user=request.user)
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD", "PUT", "PATCH", "DELETE"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsAuthenticated])
def preset_detail(request, preset_id):
    # Other users' presets answer 404, like delete_preset on the website.
    preset = get_object_or_404(DashboardPreset, pk=preset_id, user=request.user)

    if request.method in SAFE_METHODS:
        return Response(DashboardPresetSerializer(preset).data)

    if request.method == "DELETE":
        preset.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    serializer = DashboardPresetSerializer(
        preset, data=request.data, partial=request.method == "PATCH",
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)
