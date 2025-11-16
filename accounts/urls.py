from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.register_view, name='register'),
    path('resend-verification-code/', views.resend_verification_code_view, name='resend_verification_code'),
    path('login/', views.login_view, name='login'),
    path('login-with-code/', views.login_with_code_view, name='login_with_code'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('', views.dashboard_view, name='home'),
    # 添加验证码路由
    path('captcha/', views.captcha_view, name='captcha'),
]