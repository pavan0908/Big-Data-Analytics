from django.urls import path
from . import views

app_name = 'analytics'

urlpatterns = [
    # Analysis URLs
    path('', views.AnalysisView.as_view(), name='analysis'),
    path('run/', views.RunAnalysisView.as_view(), name='run_analysis'),
    path('results/', views.AnalysisResultsView.as_view(), name='analysis_results'),
    path('results/<int:pk>/', views.AnalysisResultDetailView.as_view(), name='analysis_result_detail'),
    
    # Recommendations URLs
    path('recommendations/', views.RecommendationsView.as_view(), name='recommendations'),
    path('recommendations/<int:pk>/acknowledge/', views.AcknowledgeRecommendationView.as_view(), name='acknowledge_recommendation'),
    path('recommendations/<int:pk>/implement/', views.ImplementRecommendationView.as_view(), name='implement_recommendation'),
    
    # Insights URLs
    path('insights/', views.InsightsView.as_view(), name='insights'),
    path('insights/<int:pk>/', views.InsightDetailView.as_view(), name='insight_detail'),
    path('insights/generate/<int:dataset_pk>/', views.GenerateInsightsView.as_view(), name='generate_insights'),
    path('ai-analysis/<int:dataset_pk>/', views.AIAnalysisView.as_view(), name='ai_analysis'),
    path('ai-analysis/<int:dataset_pk>/cleaning-plan/', views.GenerateCleaningPlanView.as_view(), name='generate_cleaning_plan'),
    path('ai-analysis/<int:dataset_pk>/apply-cleaning/', views.ApplyCleaningView.as_view(), name='apply_cleaning'),
    
    # API endpoints
    path('api/analysis/templates/', views.AnalysisTemplatesAPIView.as_view(), name='analysis_templates_api'),
    path('api/analysis/run/', views.RunAnalysisAPIView.as_view(), name='run_analysis_api'),
    
    # AI Test endpoint
    path('api/ai-test/', lambda request: __import__('analytics.ai_test_view', fromlist=['AITestView']).AITestView.as_view()(request), name='ai_test'),
]