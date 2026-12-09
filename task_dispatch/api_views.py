from django.shortcuts import get_object_or_404
from rest_framework import status
# Session login for the browsable API, token login for the mobile app.
from rest_framework.authentication import SessionAuthentication, TokenAuthentication
from rest_framework.decorators import (
    api_view, authentication_classes, permission_classes,
)
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from main.models import WasteReport
from main.serializers import WasteReportSerializer
from task_dispatch.models import CollectionTask, is_dispatcher
from task_dispatch.serializers import CollectionTaskSerializer, TaskCloseSerializer
from task_dispatch.views import SORT_ORDERS

CLOSED_MESSAGE = "This task is already closed."


class IsDispatcher(BasePermission):
    message = "Only officials can manage collection tasks."

    def has_permission(self, request, view):
        return is_dispatcher(request.user)


def _get_manageable_task(request, task_id):
    task = get_object_or_404(
        CollectionTask.objects.select_related("report__reporter", "official"), pk=task_id,
    )
    if not task.can_be_managed_by(request.user):
        raise PermissionDenied("You can only change tasks you claimed.")
    return task


@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def pending_reports(request):
    reports = (
        WasteReport.objects.select_related("reporter")
        .filter(status=WasteReport.Status.REPORTED, task__isnull=True)
        .order_by(*SORT_ORDERS["severity"])
    )
    serializer = WasteReportSerializer(reports, many=True, context={"request": request})
    return Response(serializer.data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def claim_report(request, report_id):
    report = get_object_or_404(WasteReport, pk=report_id)
    task = CollectionTask.claim(report, request.user)
    if task is None:
        return Response(
            {"detail": f"“{report.title}” was already claimed or is no longer pending."},
            status=status.HTTP_409_CONFLICT,
        )
    serializer = CollectionTaskSerializer(task, context={"request": request})
    return Response(serializer.data, status=status.HTTP_201_CREATED)


@api_view(["GET", "HEAD"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def my_tasks(request):
    tasks = request.user.collection_tasks.select_related("report__reporter", "official")
    if request.query_params.get("show") == "closed":
        tasks = tasks.filter(status=CollectionTask.Status.CLOSED).order_by("-closed_at")
    else:
        tasks = tasks.exclude(status=CollectionTask.Status.CLOSED).order_by(
            "scheduled_for", "claimed_at"
        )
    serializer = CollectionTaskSerializer(tasks, many=True, context={"request": request})
    return Response(serializer.data)


@api_view(["GET", "HEAD", "PATCH"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def task_detail(request, task_id):
    if request.method in SAFE_METHODS:
        task = get_object_or_404(
            CollectionTask.objects.select_related("report__reporter", "official"), pk=task_id,
        )
        return Response(CollectionTaskSerializer(task, context={"request": request}).data)

    task = _get_manageable_task(request, task_id)
    if not task.is_open:
        return Response({"detail": CLOSED_MESSAGE}, status=status.HTTP_409_CONFLICT)

    serializer = CollectionTaskSerializer(
        task, data=request.data, partial=True, context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def close_task(request, task_id):
    task = _get_manageable_task(request, task_id)
    if not task.is_open:
        return Response({"detail": CLOSED_MESSAGE}, status=status.HTTP_409_CONFLICT)

    serializer = TaskCloseSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    task.close(serializer.validated_data["closing_note"])
    task.refresh_from_db()
    return Response(CollectionTaskSerializer(task, context={"request": request}).data)


@api_view(["POST"])
@authentication_classes([SessionAuthentication, TokenAuthentication])
@permission_classes([IsDispatcher])
def release_task(request, task_id):
    task = _get_manageable_task(request, task_id)
    if not task.is_open:
        return Response({"detail": CLOSED_MESSAGE}, status=status.HTTP_409_CONFLICT)
    task.release()
    return Response(status=status.HTTP_204_NO_CONTENT)
