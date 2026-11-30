from django.urls import path

from integrations import views

webhooks_list = views.WebhookViewSet.as_view({'get': 'list', 'post': 'create'})
webhooks_detail = views.WebhookViewSet.as_view({'patch': 'partial_update', 'delete': 'destroy'})

urlpatterns = [
    path('me/calendar/', views.CalendarFeedView.as_view(), name='my-calendar-feed'),
    path('calendar/<str:token>.ics', views.PublicCalendarView.as_view(), name='calendar-feed'),
    path('organizations/<int:org_pk>/webhooks/', webhooks_list, name='org-webhooks'),
    path('organizations/<int:org_pk>/webhooks/<int:pk>/', webhooks_detail, name='org-webhook-detail'),
    path('organizations/<int:org_pk>/webhooks/<int:pk>/test/', views.WebhookViewSet.as_view({'post': 'test'}), name='org-webhook-test'),
]
