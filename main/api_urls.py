from django.urls import path

from main import api_auth, api_views

app_name = "main_api"

urlpatterns = [
    path("auth/login/", api_auth.api_login, name="login"),
    path("auth/register/", api_auth.api_register, name="register"),
    path("auth/logout/", api_auth.api_logout, name="logout"),
    path("reports/", api_views.report_list, name="report-list"),
    path("reports/<int:report_id>/", api_views.report_detail, name="report-detail"),
    path("profile/", api_views.my_profile, name="profile"),
]
