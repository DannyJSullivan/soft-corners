from django.contrib import admin
from django.urls import path

admin.site.site_header = admin.site.site_title = "Soft Corners admin"
admin.site.site_url = None

urlpatterns = [path("", admin.site.urls)]
