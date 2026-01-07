from django.urls import path
from . import views

app_name = 'datasets'

urlpatterns = [
    # Dataset management URLs
    path('', views.DatasetListView.as_view(), name='dataset_list'),
    path('upload/', views.DatasetUploadView.as_view(), name='dataset_upload'),
    path('<int:pk>/', views.DatasetDetailView.as_view(), name='dataset_detail'),
    path('<int:pk>/delete/', views.DatasetDeleteView.as_view(), name='dataset_delete'),
    path('<int:pk>/toggle-public/', views.ToggleDatasetPublicView.as_view(), name='toggle_public'),
    
    # Query interface URLs  
    path('query/', views.QueryInterfaceView.as_view(), name='query_interface'),
    path('query/execute/', views.ExecuteQueryView.as_view(), name='execute_query'),
    path('query/translate/', views.TranslateQueryView.as_view(), name='translate_query'),
    path('query/export/', views.ExportQueryResultsView.as_view(), name='export_query_results'),
    path('query/save/', views.SaveQueryView.as_view(), name='save_query'),
    path('query/<int:pk>/', views.QueryDetailView.as_view(), name='query_detail'),
    
    # Visualization URLs
    path('visualize/', views.VisualizationView.as_view(), name='visualization'),
    path('visualize/create/', views.CreateVisualizationView.as_view(), name='create_visualization'),
    path('visualize/<int:pk>/', views.VisualizationDetailView.as_view(), name='visualization_detail'),
    path('visualize/<int:pk>/edit/', views.EditVisualizationView.as_view(), name='edit_visualization'),
    path('visualize/<int:pk>/delete/', views.DeleteVisualizationView.as_view(), name='delete_visualization'),
    
    # Live Data Sources URLs
    path('live-sources/', views.LiveDataSourceListView.as_view(), name='live_sources'),
    path('live-sources/reddit/create/', views.CreateRedditDataSourceView.as_view(), name='create_reddit_source'),
    path('live-sources/user-input/create/', views.CreateUserInputDataSourceView.as_view(), name='create_user_input_source'),
    path('live-sources/<int:pk>/sync/', views.SyncLiveDataSourceView.as_view(), name='sync_live_source'),
    path('live-sources/<int:pk>/delete/', views.DeleteLiveDataSourceView.as_view(), name='delete_live_source'),
    path('form/<int:pk>/', views.UserInputFormView.as_view(), name='user_input_form'),
    
    # API endpoints for AJAX requests
    path('api/dataset/<int:pk>/columns/', views.DatasetColumnsAPIView.as_view(), name='dataset_columns_api'),
    path('api/dataset/<int:pk>/data/', views.DatasetDataAPIView.as_view(), name='dataset_data_api'),
    path('api/visualization/<int:pk>/data/', views.VisualizationDataAPIView.as_view(), name='visualization_data_api'),
]