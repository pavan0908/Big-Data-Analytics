from django.shortcuts import render, redirect
from django.views.generic import TemplateView, CreateView, UpdateView
from django.contrib.auth.views import LoginView
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.db.models import Q, Count
from django.core.paginator import Paginator
from django.contrib import messages
from .forms import CustomUserCreationForm, UserProfileForm
from django.contrib.auth.models import User
from django.urls import reverse_lazy
from django.contrib.messages.views import SuccessMessageMixin
from .models import UserProfile, ActivityLog
from datasets.models import Dataset, Query, Visualization
from analytics.models import AnalysisResult, Recommendation, DataInsight

class HomeView(TemplateView):
    """Landing page view"""
    template_name = 'core/home.html'
    
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect('core:dashboard')
        return super().dispatch(request, *args, **kwargs)

class CustomLoginView(LoginView):
    """Custom login view with additional functionality"""
    template_name = 'core/login.html'
    
    def form_valid(self, form):
        # Log the login activity
        response = super().form_valid(form)
        ActivityLog.objects.create(
            user=self.request.user,
            action='login',
            description=f'User {self.request.user.username} logged in',
            ip_address=self.get_client_ip(),
            user_agent=self.request.META.get('HTTP_USER_AGENT', '')
        )
        return response
    
    def get_client_ip(self):
        x_forwarded_for = self.request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = self.request.META.get('REMOTE_ADDR')
        return ip

class RegisterView(SuccessMessageMixin, CreateView):
    """User registration view"""
    form_class = CustomUserCreationForm
    template_name = 'core/register.html'
    success_url = reverse_lazy('core:login')
    success_message = "Account created successfully! Please log in."

class DashboardView(LoginRequiredMixin, TemplateView):
    """Main dashboard view"""
    template_name = 'core/dashboard.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Get user statistics
        context.update({
            'total_datasets': Dataset.objects.filter(owner=user).count(),
            'public_datasets': Dataset.objects.filter(is_public=True).count(),
            'total_queries': Query.objects.filter(user=user).count(),
            'total_visualizations': Visualization.objects.filter(user=user).count(),
            'total_analyses': AnalysisResult.objects.filter(user=user).count(),
            
            # Recent items
            'recent_datasets': Dataset.objects.filter(owner=user)[:5],
            'recent_queries': Query.objects.filter(user=user)[:5],
            'recent_visualizations': Visualization.objects.filter(user=user)[:5],
            'recent_analyses': AnalysisResult.objects.filter(user=user)[:5],
            
            # Recommendations
            'pending_recommendations': Recommendation.objects.filter(
                user=user, is_acknowledged=False
            )[:5],
            
            # Activity logs
            'recent_activities': ActivityLog.objects.filter(user=user)[:10],
        })
        
        return context

class ProfileView(LoginRequiredMixin, TemplateView):
    """User profile view"""
    template_name = 'core/profile.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['profile'] = self.request.user.profile
        return context

class ProfileEditView(LoginRequiredMixin, UpdateView):
    """User profile edit view"""
    model = UserProfile
    form_class = UserProfileForm
    template_name = 'core/profile_edit.html'
    success_url = reverse_lazy('core:profile')
    
    def get_object(self):
        return self.request.user.profile

class SearchView(LoginRequiredMixin, TemplateView):
    """Global search functionality"""
    template_name = 'core/search.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query = self.request.GET.get('q', '')
        search_type = self.request.GET.get('type', 'all')
        
        context['query'] = query
        context['search_type'] = search_type
        
        if query:
            user = self.request.user
            
            # Search datasets
            datasets = Dataset.objects.filter(
                Q(owner=user) | Q(is_public=True)
            )
            if query:
                datasets = datasets.filter(
                    Q(name__icontains=query) |
                    Q(description__icontains=query) |
                    Q(tags__icontains=query)
                )
            
            # Search analysis results
            analyses = AnalysisResult.objects.filter(user=user)
            if query:
                analyses = analyses.filter(
                    Q(name__icontains=query) |
                    Q(template__name__icontains=query) |
                    Q(dataset__name__icontains=query)
                )
            
            # Search insights
            insights = DataInsight.objects.filter(
                dataset__in=Dataset.objects.filter(Q(owner=user) | Q(is_public=True))
            )
            if query:
                insights = insights.filter(
                    Q(title__icontains=query) |
                    Q(description__icontains=query) |
                    Q(insight_type__icontains=query)
                )
            
            # Search recommendations
            recommendations = Recommendation.objects.filter(user=user)
            if query:
                recommendations = recommendations.filter(
                    Q(title__icontains=query) |
                    Q(description__icontains=query) |
                    Q(recommendation_type__icontains=query)
                )
            
            # Filter by type
            if search_type == 'datasets':
                analyses = AnalysisResult.objects.none()
                insights = DataInsight.objects.none()
                recommendations = Recommendation.objects.none()
            elif search_type == 'analyses':
                datasets = Dataset.objects.none()
                insights = DataInsight.objects.none()
                recommendations = Recommendation.objects.none()
            elif search_type == 'insights':
                datasets = Dataset.objects.none()
                analyses = AnalysisResult.objects.none()
                recommendations = Recommendation.objects.none()
            elif search_type == 'recommendations':
                datasets = Dataset.objects.none()
                analyses = AnalysisResult.objects.none()
                insights = DataInsight.objects.none()
            
            # Add pagination
            page = self.request.GET.get('page', 1)
            
            datasets_paginator = Paginator(datasets, 10)
            analyses_paginator = Paginator(analyses, 10)
            insights_paginator = Paginator(insights, 10)
            recommendations_paginator = Paginator(recommendations, 10)
            
            context.update({
                'datasets': datasets_paginator.get_page(page),
                'analyses': analyses_paginator.get_page(page),
                'insights': insights_paginator.get_page(page),
                'recommendations': recommendations_paginator.get_page(page),
                'total_results': (
                    datasets.count() + analyses.count() + 
                    insights.count() + recommendations.count()
                ),
                'results_breakdown': {
                    'datasets': datasets.count(),
                    'analyses': analyses.count(),
                    'insights': insights.count(),
                    'recommendations': recommendations.count(),
                }
            })
        else:
            context.update({
                'datasets': Dataset.objects.none(),
                'analyses': AnalysisResult.objects.none(),
                'insights': DataInsight.objects.none(),
                'recommendations': Recommendation.objects.none(),
                'total_results': 0,
                'results_breakdown': {
                    'datasets': 0,
                    'analyses': 0,
                    'insights': 0,
                    'recommendations': 0,
                }
            })
        
        return context

class SettingsView(LoginRequiredMixin, TemplateView):
    """User settings and preferences"""
    template_name = 'core/settings.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user_profile, created = UserProfile.objects.get_or_create(user=self.request.user)
        
        # Ensure preferences has default values
        if not user_profile.preferences:
            user_profile.preferences = {
                'dashboard_layout': 'grid',
                'show_public_datasets': False,
                'default_analysis_type': 'descriptive',
                'email_notifications': True,
                'analysis_complete_notifications': True,
                'insight_notifications': True,
                'items_per_page': 10,
                'theme': 'light'
            }
            user_profile.save()
        
        context['user_profile'] = user_profile
        return context
    
    def post(self, request, *args, **kwargs):
        user_profile, created = UserProfile.objects.get_or_create(user=request.user)
        
        # Update preferences
        preferences = user_profile.preferences or {}
        
        # Dashboard preferences
        preferences['dashboard_layout'] = request.POST.get('dashboard_layout', 'grid')
        preferences['show_public_datasets'] = request.POST.get('show_public_datasets') == 'on'
        preferences['default_analysis_type'] = request.POST.get('default_analysis_type', 'descriptive')
        
        # Notification preferences
        preferences['email_notifications'] = request.POST.get('email_notifications') == 'on'
        preferences['analysis_complete_notifications'] = request.POST.get('analysis_complete_notifications') == 'on'
        preferences['insight_notifications'] = request.POST.get('insight_notifications') == 'on'
        
        # Display preferences
        preferences['items_per_page'] = int(request.POST.get('items_per_page', 10))
        preferences['theme'] = request.POST.get('theme', 'light')
        
        user_profile.preferences = preferences
        user_profile.save()
        
        messages.success(request, 'Settings updated successfully!')
        return redirect('core:settings')

@login_required
def search_suggestions(request):
    """AJAX endpoint for search suggestions"""
    query = request.GET.get('q', '')
    
    if len(query) < 2:
        return JsonResponse({'suggestions': []})
    
    user = request.user
    suggestions = []
    
    # Get dataset suggestions
    datasets = Dataset.objects.filter(
        Q(owner=user) | Q(is_public=True)
    ).filter(
        Q(name__icontains=query) | Q(description__icontains=query)
    )[:5]
    
    for dataset in datasets:
        suggestions.append({
            'type': 'dataset',
            'title': dataset.name,
            'description': dataset.description[:100] if dataset.description else '',
            'url': f'/datasets/{dataset.pk}/',
            'icon': 'fa-database'
        })
    
    # Get analysis suggestions
    analyses = AnalysisResult.objects.filter(user=user).filter(
        Q(name__icontains=query) | Q(template__name__icontains=query)
    )[:3]
    
    for analysis in analyses:
        suggestions.append({
            'type': 'analysis',
            'title': analysis.name,
            'description': f'Analysis of {analysis.dataset.name}',
            'url': f'/analytics/results/{analysis.pk}/',
            'icon': 'fa-chart-line'
        })
    
    # Get insight suggestions
    insights = DataInsight.objects.filter(
        dataset__in=Dataset.objects.filter(Q(owner=user) | Q(is_public=True))
    ).filter(
        Q(title__icontains=query) | Q(description__icontains=query)
    )[:3]
    
    for insight in insights:
        suggestions.append({
            'type': 'insight',
            'title': insight.title,
            'description': insight.description[:100],
            'url': f'/analytics/insights/{insight.pk}/',
            'icon': 'fa-lightbulb'
        })
    
    return JsonResponse({'suggestions': suggestions})

@login_required
def export_data(request):
    """Export user data"""
    if request.method == 'POST':
        export_type = request.POST.get('export_type')
        data_type = request.POST.get('data_type')
        
        user = request.user
        
        if data_type == 'datasets':
            datasets = Dataset.objects.filter(owner=user)
            data = []
            for dataset in datasets:
                data.append({
                    'name': dataset.name,
                    'description': dataset.description,
                    'created_at': dataset.created_at.isoformat(),
                    'is_public': dataset.is_public,
                    'file_size': dataset.file_size,
                    'rows_count': dataset.rows_count,
                })
            
        elif data_type == 'analyses':
            analyses = AnalysisResult.objects.filter(user=user)
            data = []
            for analysis in analyses:
                data.append({
                    'name': analysis.name,
                    'dataset': analysis.dataset.name,
                    'status': analysis.status,
                    'created_at': analysis.created_at.isoformat(),
                    'completed_at': analysis.completed_at.isoformat() if analysis.completed_at else None,
                    'results': analysis.results,
                })
        
        elif data_type == 'insights':
            insights = DataInsight.objects.filter(
                dataset__in=Dataset.objects.filter(owner=user)
            )
            data = []
            for insight in insights:
                data.append({
                    'title': insight.title,
                    'description': insight.description,
                    'dataset': insight.dataset.name,
                    'insight_type': insight.insight_type,
                    'confidence_score': insight.confidence_score,
                    'created_at': insight.created_at.isoformat(),
                })
        
        if export_type == 'json':
            import json
            
            response = HttpResponse(
                json.dumps(data, indent=2),
                content_type='application/json'
            )
            response['Content-Disposition'] = f'attachment; filename="{data_type}_export.json"'
            return response
            
        elif export_type == 'csv':
            import csv
            
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="{data_type}_export.csv"'
            
            if data:
                writer = csv.DictWriter(response, fieldnames=data[0].keys())
                writer.writeheader()
                for row in data:
                    writer.writerow(row)
            
            return response
    
    return JsonResponse({'error': 'Invalid request'}, status=400)
