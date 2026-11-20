from django.urls import path

from main import api_views

app_name = "main_api"

urlpatterns = [
    path("reports/", api_views.report_list, name="report-list"),
    path("reports/<int:report_id>/", api_views.report_detail, name="report-detail"),
    path("profile/", api_views.my_profile, name="profile"),
]
