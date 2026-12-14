from django.urls import path

from copilot.views import AskView, HealthCheckView, HistoryListView

urlpatterns = [
    path("ask/", AskView.as_view(), name="ask"),
    path("history/", HistoryListView.as_view(), name="history"),
    path("health/", HealthCheckView.as_view(), name="health"),
]
