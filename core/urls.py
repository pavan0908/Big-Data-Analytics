from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'core'

urlpatterns = [
    # Authentication URLs
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('register/', views.RegisterView.as_view(), name='register'),
    
    # Main application URLs
    path('', views.HomeView.as_view(), name='home'),
    path('dashboard/', views.DashboardView.as_view(), name='dashboard'),
    path('profile/', views.ProfileView.as_view(), name='profile'),
    path('profile/edit/', views.ProfileEditView.as_view(), name='profile_edit'),
    
    # Advanced Features
    path('search/', views.SearchView.as_view(), name='search'),
    path('search/suggestions/', views.search_suggestions, name='search_suggestions'),
    path('settings/', views.SettingsView.as_view(), name='settings'),
    path('export/', views.export_data, name='export_data'),
]
