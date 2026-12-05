"""
URL configuration for knova_backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/4.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic.base import RedirectView
from core.views import index
from core import public_views, dashboard_views

from django.http import HttpResponse

def robots_txt(request):
    sitemap_url = request.build_absolute_uri('/sitemap.xml')
    lines = [
        "User-agent: *",
        "Allow: /$",
        "Allow: /static/",
        "Allow: /media/",
        "Allow: /sitemap.xml",
        "Disallow: /",
        f"Sitemap: {sitemap_url}",
    ]
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")


def sitemap_xml(request):
    home_url = request.build_absolute_uri('/')
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        '  <url>\n'
        f'    <loc>{home_url}</loc>\n'
        '    <changefreq>daily</changefreq>\n'
        '    <priority>1.0</priority>\n'
        '  </url>\n'
        '</urlset>\n'
    )
    return HttpResponse(xml, content_type="application/xml")

urlpatterns = [
    path('favicon.ico', RedirectView.as_view(url='/static/assets/favicon.ico', permanent=True)),
    path('robots.txt', robots_txt, name='robots_txt'),
    path('robots.txt/', robots_txt),
    path('sitemap.xml', sitemap_xml, name='sitemap_xml'),
    path('sitemap.xml/', sitemap_xml),
    path('admin/', admin.site.urls),
    path('', index, name='index'),
    path('register/', public_views.public_register, name='public_register'),
    path('events/', public_views.public_events, name='public_events'),
    path('exhibitors/', public_views.public_exhibitors, name='public_exhibitors'),
    path('universities/', public_views.public_exhibitors, name='public_universities'),
    path('universities', RedirectView.as_view(url='/universities/', permanent=True)),
    path('map/', public_views.public_expo_map, name='public_expo_map'),
    path('scholarships/', public_views.public_scholarships, name='public_scholarships'),
    path('scholarships/exam-booking/', public_views.scholarship_exam_booking, name='scholarship_exam_booking'),
    path('exam/', dashboard_views.dashboard_online_exam_portal, name='root_online_exam_portal'),
    path('exam/portal/', dashboard_views.dashboard_online_exam_portal, name='root_online_exam_portal_direct'),
    path('exam/<int:exam_id>/take/', dashboard_views.dashboard_take_exam, name='root_dashboard_take_exam'),
    path('exam/<int:exam_id>/register/', dashboard_views.dashboard_exam_register, name='root_dashboard_exam_register'),
    path('speakers/', public_views.public_speakers, name='public_speakers'),
    path('programme/', public_views.public_programme, name='public_programme'),
    path('sponsors/', public_views.public_sponsors, name='public_sponsors'),
    path('about/', public_views.public_about, name='public_about'),
    path('university/<slug:slug>/', public_views.university_detail, name='university_detail'),
    path('university/save/<int:pk>/', public_views.save_university, name='save_university'),
    path('university/enquire/<int:pk>/', public_views.university_enquire_callback, name='university_enquire_callback'),
    path('portal/login/', public_views.portal_login, name='portal_login'),
    path('portal/forgot-password/', public_views.portal_forgot_password, name='portal_forgot_password'),
    path('portal/reset-password/<uidb64>/<token>/', public_views.portal_reset_password, name='portal_reset_password'),
    path('portal/register/', public_views.portal_register, name='portal_register'),
    path('portal/register/student/', public_views.portal_register_student, name='portal_register_student'),
    path('portal/register/parent/', public_views.portal_register_parent, name='portal_register_parent'),
    path('portal/register/exhibitor/', public_views.portal_register_exhibitor, name='portal_register_exhibitor'),
    path('courses/', public_views.courses_list, name='courses_list'),
    path('programs/', public_views.courses_list, name='programs_list'),
    path('programs', RedirectView.as_view(url='/courses/', permanent=True)),
    path('course/', RedirectView.as_view(url='/courses/', permanent=True)),
    path('academic-programs/', RedirectView.as_view(url='/courses/', permanent=True)),
    path('register/success/<int:pk>/', public_views.register_success, name='register_success'),
    path('register/success/<int:reg_pk>/connect/', public_views.connect_family, name='connect_family'),
    path('game/', public_views.game_puzzle, name='game_puzzle'),
    path('challenge/', public_views.knova_challenge, name='knova_challenge'),
    path('my-expo/', public_views.my_expo_hub, name='my_expo'),
    path('api/challenge/action/', public_views.challenge_action_api, name='challenge_action_api'),

    path('register/badge/<int:pk>/', public_views.digital_badge, name='digital_badge'),
    path('chat/lead/', public_views.capture_chat_lead, name='capture_chat_lead'),
    path('api/check-in/', public_views.check_in_api, name='check_in_api'),
    path('api/mobile-checkin/', public_views.mobile_checkin_api, name='mobile_checkin_api'),
    path('api/mobile-login/', public_views.mobile_login_api, name='mobile_login_api'),
    path('api/mobile-logout/', public_views.mobile_logout_api, name='mobile_logout_api'),
    path('api/mobile-auth-check/', public_views.mobile_auth_check_api, name='mobile_auth_check_api'),
    path('api/mobile-checkin/stats/', public_views.mobile_checkin_stats_api, name='mobile_checkin_stats_api'),
    path('api/mobile-stats/', public_views.mobile_checkin_stats_api, name='mobile_stats_api_alias'),
    path('api/mobile-checkin/recent/', public_views.mobile_checkin_recent_api, name='mobile_checkin_recent_api'),
    path('api/mobile-recent/', public_views.mobile_checkin_recent_api, name='mobile_recent_api_alias'),
    path('api/mobile-student-profile/', public_views.mobile_student_profile_api, name='mobile_student_profile_api'),
    path('api/mobile-checkin/student-profile/', public_views.mobile_student_profile_api, name='mobile_checkin_student_profile_api'),
    path('scanner/', public_views.mobile_scanner_view, name='mobile_scanner'),
    path('checkin/', public_views.mobile_scanner_view, name='mobile_checkin_alias'),
    path('scanner/manifest.json', public_views.scanner_manifest_view, name='scanner_manifest'),
    path('scanner/sw.js', public_views.scanner_sw_view, name='scanner_sw'),
    path('api/scan-booth/', public_views.scan_booth_api, name='scan_booth_api'),
    path('api/search/', public_views.global_search, name='global_search'),
    path('privacy-policy/', public_views.privacy_policy, name='privacy_policy'),
    path('terms/', public_views.terms_conditions, name='terms_conditions'),
    path('logout/', dashboard_views.dashboard_logout_view, name='root_logout'),
    path('dashboard/', include('core.urls')),
]


if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
