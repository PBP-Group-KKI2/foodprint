from django.urls import path

from rewards import api_views

app_name = "rewards_api"

urlpatterns = [
    path("", api_views.my_rewards, name="rewards"),
    path("toggle-rank/", api_views.toggle_rank, name="toggle-rank"),
]
