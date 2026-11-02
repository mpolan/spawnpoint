from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView

urlpatterns = [
    path("", TemplateView.as_view(template_name="home.html"), name="home"),

    path('admin/', admin.site.urls),
    path('accounts/', include('apps.accounts.urls')),
    path('achievements/', include('apps.achievements.urls')),
    path('community/', include('apps.community.urls')),
    path('events/', include('apps.events.urls')),
    path('games/', include('apps.games.urls')),
    path('news/', include('apps.news.urls')),
    path('notifications/', include('apps.notifications.urls')),
    path('recommendations/', include('apps.recommendations.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT) #? tylko wtedy jak DEBUG = True

if settings.DEBUG:
    import debug_toolbar
    urlpatterns += [path('__debug__/', include(debug_toolbar.urls))]