from django.urls import path

from task_dispatch import api_views

app_name = "dispatch_api"

urlpatterns = [
    path("", api_views.my_tasks, name="task-list"),
    path("pending/", api_views.pending_reports, name="pending-reports"),
    path("claim/<int:report_id>/", api_views.claim_report, name="claim-report"),
    path("<int:task_id>/", api_views.task_detail, name="task-detail"),
    path("<int:task_id>/close/", api_views.close_task, name="task-close"),
    path("<int:task_id>/release/", api_views.release_task, name="task-release"),
]
