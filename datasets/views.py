from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, DetailView, CreateView, DeleteView, TemplateView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse, Http404
from django.urls import reverse_lazy
from django.contrib import messages
from django.db import connection, transaction
from django.core.paginator import Paginator
from django.db.models import Q
from django.utils import timezone
import pandas as pd
import json
import os
from .models import Dataset, DatasetColumn, Query, Visualization
from .forms import DatasetUploadForm, QueryForm, VisualizationForm
from core.models import ActivityLog
from .utils import get_table_data
import plotly.graph_objects as go
import plotly.express as px
from plotly.offline import plot
import plotly

class DatasetListView(LoginRequiredMixin, ListView):
    """View to list user's datasets and public datasets"""
    model = Dataset
    template_name = 'datasets/dataset_list.html'
    context_object_name = 'datasets'
    paginate_by = 10
    
    def get_queryset(self):
        user = self.request.user
        show_public = self.request.GET.get('public', False)
        search = self.request.GET.get('search', '')
        
        if show_public:
            queryset = Dataset.objects.filter(is_public=True)
        else:
            queryset = Dataset.objects.filter(
                Q(owner=user) | Q(is_public=True)
            )
        
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )
        
        return queryset.order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('search', '')
        context['show_public'] = self.request.GET.get('public', False)
        return context

class DatasetDetailView(LoginRequiredMixin, DetailView):
    """View to show dataset details"""
    model = Dataset
    template_name = 'datasets/dataset_detail.html'
    context_object_name = 'dataset'
    
    def get_queryset(self):
        user = self.request.user
        return Dataset.objects.filter(
            Q(owner=user) | Q(is_public=True)
        )

class DatasetUploadView(LoginRequiredMixin, TemplateView):
    """View to handle dataset upload"""
    template_name = 'datasets/dataset_upload.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['form'] = DatasetUploadForm()
        return context
    
    def post(self, request, *args, **kwargs):
        form = DatasetUploadForm(request.POST, request.FILES)
        
        if form.is_valid():
            try:
                # Process the uploaded file
                uploaded_file = form.cleaned_data['file']
                dataset_name = form.cleaned_data['name']
                
                # Process file and extract metadata
                from .utils import process_uploaded_file, save_dataset_file, create_dynamic_table
                
                file_info = process_uploaded_file(uploaded_file, dataset_name, request.user)
                
                # Save the file
                file_path = save_dataset_file(uploaded_file, dataset_name)
                
                # Create dataset record
                with transaction.atomic():
                    dataset = Dataset.objects.create(
                        name=dataset_name,
                        description=form.cleaned_data.get('description', ''),
                        owner=request.user,
                        file_path=file_path,
                        file_type=file_info['file_type'],
                        is_public=form.cleaned_data.get('is_public', False),
                        row_count=file_info['row_count'],
                        column_count=file_info['column_count']
                    )
                    
                    # Create column records
                    for col_info in file_info['columns']:
                        DatasetColumn.objects.create(
                            dataset=dataset,
                            name=col_info['name'],
                            data_type=col_info['data_type'],
                            order=col_info['order']
                        )
                    
                    # Create dynamic table and insert data
                    create_dynamic_table(dataset, file_info['dataframe'])
                    
                    # Log activity
                    ActivityLog.objects.create(
                        user=request.user,
                        action='dataset_upload',
                        description=f'Uploaded dataset: {dataset_name}'
                    )
                
                messages.success(request, f'Dataset "{dataset_name}" uploaded successfully!')
                return redirect('datasets:dataset_detail', pk=dataset.pk)
                
            except Exception as e:
                messages.error(request, f'Error uploading dataset: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))

class DatasetDeleteView(LoginRequiredMixin, DeleteView):
    """View to delete a dataset"""
    model = Dataset
    template_name = 'datasets/dataset_confirm_delete.html'
    success_url = reverse_lazy('datasets:dataset_list')
    
    def get_queryset(self):
        return Dataset.objects.filter(owner=self.request.user)

class ToggleDatasetPublicView(LoginRequiredMixin, View):
    """View to toggle dataset public status"""
    
    def post(self, request, pk):
        dataset = get_object_or_404(Dataset, pk=pk, owner=request.user)
        dataset.is_public = not dataset.is_public
        dataset.save()
        
        status = 'public' if dataset.is_public else 'private'
        messages.success(request, f'Dataset "{dataset.name}" is now {status}.')
        
        return JsonResponse({'success': True, 'is_public': dataset.is_public})

class QueryInterfaceView(LoginRequiredMixin, TemplateView):
    """View for the SQL query interface"""
    template_name = 'datasets/query_interface.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['datasets'] = Dataset.objects.filter(
            Q(owner=user) | Q(is_public=True)
        )
        context['recent_queries'] = Query.objects.filter(user=user)[:10]
        return context

class ExecuteQueryView(LoginRequiredMixin, View):
    """View to execute SQL queries"""
    
    def post(self, request):
        try:
            import json
            from .utils import execute_sql_query
            
            data = json.loads(request.body)
            sql_query = data.get('sql_query', '').strip()
            
            if not sql_query:
                return JsonResponse({
                    'success': False, 
                    'error': 'SQL query is required'
                })
            
            # Get user's accessible datasets for security
            user_datasets = Dataset.objects.filter(
                Q(owner=request.user) | Q(is_public=True)
            )
            
            # Execute the query
            result = execute_sql_query(sql_query, user_datasets)
            
            if result['success']:
                # Log the query execution
                ActivityLog.objects.create(
                    user=request.user,
                    action='query_execute',
                    description=f'Executed SQL query: {sql_query[:100]}...'
                )
            
            return JsonResponse(result)
            
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Unexpected error: {str(e)}'
            })

class SaveQueryView(LoginRequiredMixin, View):
    """View to save SQL queries"""
    
    def post(self, request):
        # This will be implemented when we create the query save functionality
        return JsonResponse({
            'success': False, 
            'error': 'Query save functionality will be implemented shortly.'
        })

class QueryDetailView(LoginRequiredMixin, DetailView):
    """View to show query details"""
    model = Query
    template_name = 'datasets/query_detail.html'
    context_object_name = 'query'
    
    def get_queryset(self):
        return Query.objects.filter(user=self.request.user)

class VisualizationView(LoginRequiredMixin, TemplateView):
    """View for data visualization"""
    template_name = 'datasets/visualization.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['datasets'] = Dataset.objects.filter(
            Q(owner=user) | Q(is_public=True)
        )
        context['visualizations'] = Visualization.objects.filter(user=user)[:10]
        return context

class CreateVisualizationView(LoginRequiredMixin, View):
    """View to create visualizations"""
    
    def post(self, request):
        try:
            import json
            from .utils import get_table_data, create_plotly_chart
            
            data = json.loads(request.body)
            dataset_id = data.get('dataset_id')
            chart_type = data.get('chart_type')
            x_column = data.get('x_column')
            y_column = data.get('y_column')
            chart_name = data.get('name', f'{chart_type} Chart')
            
            # Validate required fields
            if not all([dataset_id, chart_type, x_column]):
                return JsonResponse({
                    'success': False,
                    'error': 'Missing required fields: dataset_id, chart_type, x_column'
                })
            
            # Get dataset
            dataset = get_object_or_404(Dataset, 
                pk=dataset_id,
                **({} if Dataset.objects.filter(pk=dataset_id, is_public=True).exists() 
                   else {'owner': request.user})
            )
            
            # Get data for visualization
            table_data = get_table_data(dataset, limit=1000)
            
            # Debug: Check if table_data has errors or is empty
            if 'error' in table_data:
                return JsonResponse({
                    'success': False,
                    'error': f'Error loading dataset: {table_data["error"]}'
                })
            
            if not table_data.get('data') or len(table_data.get('data', [])) == 0:
                return JsonResponse({
                    'success': False,
                    'error': f'No data found in dataset. Columns: {table_data.get("columns", [])}, Rows: {len(table_data.get("data", []))}'
                })
            
            # Create plotly chart
            chart_config = create_plotly_chart(
                table_data, chart_type, x_column, y_column
            )
            
            if chart_config['success']:
                # Save visualization
                visualization = Visualization.objects.create(
                    user=request.user,
                    dataset=dataset,
                    name=chart_name,
                    chart_type=chart_type,
                    config=chart_config['config']
                )
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='visualization_create',
                    description=f'Created {chart_type} visualization: {chart_name}'
                )
                
                return JsonResponse({
                    'success': True,
                    'chart_data': chart_config['chart_data'],
                    'chart_config': chart_config['config'],
                    'visualization_id': visualization.pk
                })
            else:
                return JsonResponse(chart_config)
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error creating visualization: {str(e)}'
            })

class VisualizationDetailView(LoginRequiredMixin, DetailView):
    """View to show visualization details"""
    model = Visualization
    template_name = 'datasets/visualization_detail.html'
    context_object_name = 'visualization'
    
    def get_queryset(self):
        return Visualization.objects.filter(user=self.request.user)

class EditVisualizationView(LoginRequiredMixin, View):
    """API view to edit a visualization"""
    
    def post(self, request, pk):
        try:
            import json
            from .utils import get_table_data, create_plotly_chart
            
            visualization = get_object_or_404(Visualization, 
                pk=pk, 
                user=request.user
            )
            
            data = json.loads(request.body)
            chart_type = data.get('chart_type', visualization.chart_type)
            x_column = data.get('x_column')
            y_column = data.get('y_column')
            chart_name = data.get('name', visualization.name)
            
            # Validate required fields
            if not x_column:
                return JsonResponse({
                    'success': False,
                    'error': 'X-axis column is required'
                })
            
            # Get data for visualization
            table_data = get_table_data(visualization.dataset, limit=1000)
            
            if 'error' in table_data:
                return JsonResponse({
                    'success': False,
                    'error': f'Error loading dataset: {table_data["error"]}'
                })
            
            # Create updated chart
            chart_config = create_plotly_chart(
                table_data, chart_type, x_column, y_column
            )
            
            if chart_config['success']:
                # Update visualization
                visualization.name = chart_name
                visualization.chart_type = chart_type
                visualization.config = chart_config['config']
                visualization.save()
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='visualization_edit',
                    description=f'Updated {chart_type} visualization: {chart_name}'
                )
                
                return JsonResponse({
                    'success': True,
                    'chart_data': chart_config['chart_data'],
                    'chart_config': chart_config['config'],
                    'message': 'Visualization updated successfully'
                })
            else:
                return JsonResponse(chart_config)
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error updating visualization: {str(e)}'
            })

class DeleteVisualizationView(LoginRequiredMixin, View):
    """API view to delete visualizations"""
    
    def post(self, request, pk):
        try:
            visualization = get_object_or_404(Visualization, 
                pk=pk, 
                user=request.user
            )
            
            viz_name = visualization.name
            visualization.delete()
            
            # Log activity
            ActivityLog.objects.create(
                user=request.user,
                action='visualization_delete',
                description=f'Deleted visualization: {viz_name}'
            )
            
            return JsonResponse({
                'success': True,
                'message': f'Visualization "{viz_name}" deleted successfully'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error deleting visualization: {str(e)}'
            })

# API Views
class DatasetColumnsAPIView(LoginRequiredMixin, View):
    """API view to get dataset columns"""
    
    def get(self, request, pk):
        dataset = get_object_or_404(Dataset, 
            pk=pk, 
            **({} if Dataset.objects.filter(pk=pk, is_public=True).exists() 
               else {'owner': request.user})
        )
        
        columns = list(dataset.columns.values('name', 'data_type', 'order'))
        return JsonResponse({'columns': columns})

class VisualizationDataAPIView(LoginRequiredMixin, View):
    """API view to get visualization data for preview"""
    
    def get(self, request, pk):
        try:
            visualization = get_object_or_404(Visualization, 
                pk=pk, 
                user=request.user
            )
            
            # Get the dataset data to recreate the chart
            from .utils import get_table_data, create_plotly_chart
            
            table_data = get_table_data(visualization.dataset, limit=1000)
            
            if 'error' in table_data:
                return JsonResponse({
                    'success': False,
                    'error': table_data['error']
                })
            
            # Recreate the chart using stored configuration
            config = visualization.config
            chart_result = create_plotly_chart(
                table_data,
                config.get('chart_type', 'bar'),
                config.get('x_column'),
                config.get('y_column')
            )
            
            if chart_result.get('success'):
                return JsonResponse({
                    'success': True,
                    'chart_data': chart_result['chart_data'],
                    'chart_config': chart_result['config'],
                    'visualization': {
                        'id': visualization.pk,
                        'name': visualization.name,
                        'chart_type': visualization.chart_type,
                        'created_at': visualization.created_at.strftime('%Y-%m-%d %H:%M:%S'),
                        'dataset_name': visualization.dataset.name
                    }
                })
            else:
                return JsonResponse(chart_result)
                
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error loading visualization: {str(e)}'
            })

class DatasetDataAPIView(LoginRequiredMixin, View):
    """API view to get dataset data"""
    
    def get(self, request, pk):
        try:
            dataset = get_object_or_404(Dataset, 
                pk=pk, 
                **({} if Dataset.objects.filter(pk=pk, is_public=True).exists() 
                   else {'owner': request.user})
            )
            
            from .utils import get_table_data
            
            # Get pagination parameters
            limit = int(request.GET.get('limit', 100))
            offset = int(request.GET.get('offset', 0))
            
            # Limit the maximum number of rows to prevent memory issues
            limit = min(limit, 1000)
            
            data = get_table_data(dataset, limit=limit, offset=offset)
            
            # Check if there was an error in get_table_data
            if 'error' in data:
                return JsonResponse({
                    'success': False,
                    'error': data['error']
                })
            
            return JsonResponse({
                'success': True,
                'columns': data['columns'],
                'data': data['data'],
                'total_rows': data['total_rows'],
                'showing_rows': len(data['data']),
                'offset': offset
            })
            
        except ValueError as e:
            return JsonResponse({
                'success': False,
                'error': f'Invalid parameters: {str(e)}'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error loading data: {str(e)}'
            })

class TranslateQueryView(LoginRequiredMixin, View):
    """View to translate natural language to SQL"""
    
    def post(self, request):
        try:
            import json
            from .utils import translate_natural_language_to_sql
            from django.db.models import Q
            
            data = json.loads(request.body)
            natural_query = data.get('natural_query', '').strip()
            
            if not natural_query:
                return JsonResponse({
                    'success': False,
                    'error': 'Natural language query is required'
                })
            
            # Get user's accessible datasets for context
            user_datasets = Dataset.objects.filter(
                Q(owner=request.user) | Q(is_public=True)
            ).prefetch_related('columns')
            
            # Translate natural language to SQL
            translation_result = translate_natural_language_to_sql(natural_query, user_datasets)
            
            if translation_result['success']:
                # Log the translation activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='query_translate',
                    description=f'Translated natural language query: {natural_query[:100]}...'
                )
            
            return JsonResponse(translation_result)
            
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Unexpected error in translation: {str(e)}'
            })

class ExportQueryResultsView(LoginRequiredMixin, View):
    """View to export query results in various formats"""
    
    def post(self, request):
        try:
            import json
            import csv
            from io import StringIO
            from django.http import HttpResponse
            from .utils import execute_sql_query
            from django.db.models import Q
            
            data = json.loads(request.body)
            sql_query = data.get('sql_query', '').strip()
            export_format = data.get('format', 'csv').lower()
            filename = data.get('filename', 'query_results')
            
            if not sql_query:
                return JsonResponse({
                    'success': False,
                    'error': 'SQL query is required for export'
                })
            
            # Get user's accessible datasets for security
            user_datasets = Dataset.objects.filter(
                Q(owner=request.user) | Q(is_public=True)
            )
            
            # Execute the query (with higher limit for export)
            result = execute_sql_query(sql_query, user_datasets, limit=50000)
            
            if not result['success']:
                return JsonResponse({
                    'success': False,
                    'error': f'Query execution failed: {result["error"]}'
                })
            
            if not result['data']:
                return JsonResponse({
                    'success': False,
                    'error': 'No data to export'
                })
            
            # Prepare the response based on format
            if export_format == 'csv':
                return self._export_csv(result, filename)
            elif export_format == 'json':
                return self._export_json(result, filename)
            elif export_format == 'excel':
                return self._export_excel(result, filename)
            else:
                return JsonResponse({
                    'success': False,
                    'error': f'Unsupported export format: {export_format}'
                })
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Export error: {str(e)}'
            })
    
    def _export_csv(self, result, filename):
        """Export results as CSV"""
        from io import StringIO
        import csv
        
        output = StringIO()
        writer = csv.writer(output)
        
        # Write headers
        writer.writerow(result['columns'])
        
        # Write data rows
        for row in result['data']:
            # Handle None values and convert all to strings
            clean_row = [str(cell) if cell is not None else '' for cell in row]
            writer.writerow(clean_row)
        
        # Create HTTP response
        response = HttpResponse(
            output.getvalue(),
            content_type='text/csv'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}.csv"'
        
        # Log the export
        ActivityLog.objects.create(
            user=self.request.user,
            action='data_export',
            description=f'Exported query results as CSV: {filename}.csv ({result["row_count"]} rows)'
        )
        
        return response
    
    def _export_json(self, result, filename):
        """Export results as JSON"""
        import json
        
        # Convert data to list of dictionaries
        json_data = []
        for row in result['data']:
            row_dict = {}
            for i, column in enumerate(result['columns']):
                row_dict[column] = row[i]
            json_data.append(row_dict)
        
        # Create the export object
        export_data = {
            'metadata': {
                'exported_at': timezone.now().isoformat(),
                'total_rows': result['row_count'],
                'columns': result['columns'],
                'exported_by': self.request.user.username
            },
            'data': json_data
        }
        
        # Create HTTP response
        response = HttpResponse(
            json.dumps(export_data, indent=2, default=str),
            content_type='application/json'
        )
        response['Content-Disposition'] = f'attachment; filename="{filename}.json"'
        
        # Log the export
        ActivityLog.objects.create(
            user=self.request.user,
            action='data_export',
            description=f'Exported query results as JSON: {filename}.json ({result["row_count"]} rows)'
        )
        
        return response
    
    def _export_excel(self, result, filename):
        """Export results as Excel file"""
        try:
            import pandas as pd
            from io import BytesIO
            
            # Create DataFrame
            df = pd.DataFrame(result['data'], columns=result['columns'])
            
            # Create Excel file in memory
            output = BytesIO()
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, sheet_name='Query Results', index=False)
            
            # Create HTTP response
            response = HttpResponse(
                output.getvalue(),
                content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            )
            response['Content-Disposition'] = f'attachment; filename="{filename}.xlsx"'
            
            # Log the export
            ActivityLog.objects.create(
                user=self.request.user,
                action='data_export',
                description=f'Exported query results as Excel: {filename}.xlsx ({result["row_count"]} rows)'
            )
            
            return response
            
        except ImportError:
            return JsonResponse({
                'success': False,
                'error': 'Excel export requires pandas and openpyxl packages'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Excel export error: {str(e)}'
            })


# Live Data Integration Views
class LiveDataSourceListView(LoginRequiredMixin, ListView):
    """View to list live data sources"""
    template_name = 'datasets/live_sources.html'
    context_object_name = 'live_sources'
    paginate_by = 10
    
    def get_queryset(self):
        from .models import LiveDataSource
        return LiveDataSource.objects.filter(owner=self.request.user).order_by('-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['page_title'] = 'Live Data Sources'
        return context


class CreateRedditDataSourceView(LoginRequiredMixin, TemplateView):
    """View to create Reddit data source"""
    template_name = 'datasets/create_reddit_source.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .forms import RedditDataSourceForm
        context['form'] = RedditDataSourceForm()
        context['page_title'] = 'Create Reddit Data Source'
        
        # Check Reddit credentials
        from django.conf import settings
        import os
        
        reddit_client_id = getattr(settings, 'REDDIT_CLIENT_ID', os.getenv('REDDIT_CLIENT_ID'))
        reddit_client_secret = getattr(settings, 'REDDIT_CLIENT_SECRET', os.getenv('REDDIT_CLIENT_SECRET'))
        
        context['reddit_configured'] = bool(reddit_client_id and reddit_client_secret)
        if not context['reddit_configured']:
            messages.warning(self.request, 'Reddit API credentials are not configured. Please check your environment variables.')
        
        return context
    
    def get(self, request, *args, **kwargs):
        # Test Reddit connection if requested
        if request.GET.get('test_connection'):
            try:
                from .live_sources import RedditDataSource
                test_config = {
                    'subreddit': 'test',
                    'limit': 1,
                    'sort': 'hot',
                    'time_filter': 'day'
                }
                reddit_source = RedditDataSource(test_config)
                messages.success(request, 'Reddit API connection successful!')
            except Exception as e:
                messages.error(request, f'Reddit API connection failed: {str(e)}')
            
            return redirect('datasets:create_reddit_source')
        
        return super().get(request, *args, **kwargs)
    
    def post(self, request, *args, **kwargs):
        from .forms import RedditDataSourceForm
        from .models import LiveDataSource
        from .live_sources import sync_live_data_source
        from .utils import create_dataset_from_dataframe
        
        form = RedditDataSourceForm(request.POST)
        
        if form.is_valid():
            try:
                # Create Reddit configuration
                config = {
                    'subreddit': form.cleaned_data['subreddit'],
                    'search_query': form.cleaned_data.get('search_query', ''),
                    'sort': form.cleaned_data['sort'],
                    'time_filter': form.cleaned_data['time_filter'],
                    'limit': form.cleaned_data['limit']
                }
                
                # Test the connection and fetch initial data
                from .live_sources import RedditDataSource
                reddit_source = RedditDataSource(config)
                result = reddit_source.fetch_data()
                
                if not result['success']:
                    messages.error(request, f'Failed to connect to Reddit: {result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))
                
                # Create dataset from the fetched data
                dataset_result = create_dataset_from_dataframe(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    dataframe=result['data'],
                    source_type='reddit',
                    source_config=config,
                    is_public=form.cleaned_data.get('is_public', False),
                    is_live=True
                )
                
                if not dataset_result['success']:
                    messages.error(request, f'Failed to create dataset: {dataset_result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))
                
                # Create live data source
                live_source = LiveDataSource.objects.create(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    source_type='reddit',
                    config=config,
                    dataset=dataset_result['dataset'],
                    sync_interval=form.cleaned_data['sync_interval'],
                    status='active',
                    last_sync=timezone.now()
                )
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='live_source_create',
                    description=f'Created Reddit data source: {live_source.name}'
                )
                
                messages.success(request, f'Reddit data source "{live_source.name}" created successfully with {result["row_count"]} initial records!')
                return redirect('datasets:live_sources')
                
            except Exception as e:
                messages.error(request, f'Error creating Reddit data source: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))


class CreateAmazonDataSourceView(LoginRequiredMixin, TemplateView):
    template_name = 'datasets/create_amazon_source.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .forms import AmazonDataSourceForm
        context['form'] = AmazonDataSourceForm()
        context['page_title'] = 'Create Amazon Dataset'
        return context

    def post(self, request, *args, **kwargs):
        from .forms import AmazonDataSourceForm
        from .models import LiveDataSource
        from .utils import create_dataset_from_dataframe
        from .live_sources import WebScrapeDataSource

        form = AmazonDataSourceForm(request.POST)
        if form.is_valid():
            try:
                product = form.cleaned_data['product_name']
                pages = form.cleaned_data['num_pages']
                # Configure web scraper in Amazon mode (URL optional)
                config = {
                    'url': '',
                    'search_query': product,
                    'num_pages': pages,
                }
                scraper = WebScrapeDataSource(config)
                result = scraper.fetch_data()
                if not result.get('success'):
                    dbg = result.get('debug', {}) or {}
                    pages = dbg.get('pages', []) if isinstance(dbg.get('pages', []), list) else []
                    total_found = sum(int(p.get('products_found', 0) or 0) for p in pages)
                    captcha_pages = sum(1 for p in pages if p.get('captcha'))
                    statuses = sorted({p.get('status') for p in pages if p.get('status')})
                    extra = f" (pages={len(pages)}, found={total_found}, captcha_pages={captcha_pages}, statuses={statuses})" if pages else ''
                    messages.error(request, f'Failed to scrape Amazon: {result.get("error", "Unknown error")}'+extra)
                    return self.render_to_response(self.get_context_data(form=form))

                dataset_result = create_dataset_from_dataframe(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    dataframe=result['data'],
                    source_type='web_scrape',
                    source_config=config,
                    is_public=form.cleaned_data.get('is_public', False),
                    is_live=True
                )
                if not dataset_result.get('success'):
                    messages.error(request, f'Failed to create dataset: {dataset_result.get("error")}')
                    return self.render_to_response(self.get_context_data(form=form))

                live_source = LiveDataSource.objects.create(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    source_type='web_scrape',
                    config=config,
                    dataset=dataset_result['dataset'],
                    sync_interval=form.cleaned_data['sync_interval'],
                    status='active',
                    last_sync=timezone.now()
                )

                ActivityLog.objects.create(
                    user=request.user,
                    action='live_source_create',
                    description=f'Created Amazon data source: {live_source.name}'
                )

                messages.success(request, f'Amazon dataset "{live_source.name}" created with {result["row_count"]} products!')
                return redirect('datasets:live_sources')
            except Exception as e:
                messages.error(request, f'Error creating Amazon data source: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))

class CreateWebScrapeDataSourceView(LoginRequiredMixin, TemplateView):
    template_name = 'datasets/create_web_scrape_source.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .forms import WebScrapeDataSourceForm
        context['form'] = WebScrapeDataSourceForm()
        context['page_title'] = 'Create Web Scrape Data Source'
        return context

    def post(self, request, *args, **kwargs):
        from .forms import WebScrapeDataSourceForm
        from .models import LiveDataSource
        from .utils import create_dataset_from_dataframe
        from .live_sources import WebScrapeDataSource

        form = WebScrapeDataSourceForm(request.POST)

        if form.is_valid():
            try:
                config = {
                    'url': form.cleaned_data['url'],
                    'query': form.cleaned_data.get('query', ''),
                    'search_query': form.cleaned_data.get('search_query', ''),
                    'max_pages': form.cleaned_data.get('max_pages', 1),
                    'num_pages': form.cleaned_data.get('num_pages') or form.cleaned_data.get('max_pages', 1),
                    'follow_links': form.cleaned_data.get('follow_links', False),
                }

                scraper = WebScrapeDataSource(config)
                result = scraper.fetch_data()
                if not result['success']:
                    messages.error(request, f'Failed to scrape: {result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))

                dataset_result = create_dataset_from_dataframe(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    dataframe=result['data'],
                    source_type='web_scrape',
                    source_config=config,
                    is_public=form.cleaned_data.get('is_public', False),
                    is_live=True
                )

                if not dataset_result['success']:
                    messages.error(request, f'Failed to create dataset: {dataset_result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))

                live_source = LiveDataSource.objects.create(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    source_type='web_scrape',
                    config=config,
                    dataset=dataset_result['dataset'],
                    sync_interval=form.cleaned_data['sync_interval'],
                    status='active',
                    last_sync=timezone.now()
                )

                ActivityLog.objects.create(
                    user=request.user,
                    action='live_source_create',
                    description=f'Created Web Scrape data source: {live_source.name}'
                )

                messages.success(request, f'Web Scrape data source "{live_source.name}" created successfully with {result["row_count"]} initial records!')
                return redirect('datasets:live_sources')

            except Exception as e:
                messages.error(request, f'Error creating Web Scrape data source: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))


class CreateAmazonDataSourceView(LoginRequiredMixin, TemplateView):
    """View to create Amazon data source"""
    template_name = 'datasets/create_amazon_source.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .forms import AmazonDataSourceForm
        context['form'] = AmazonDataSourceForm()
        context['page_title'] = 'Create Amazon Data Source'
        return context
    
    def post(self, request, *args, **kwargs):
        from .forms import AmazonDataSourceForm
        from .models import LiveDataSource
        from .utils import create_dataset_from_dataframe
        
        form = AmazonDataSourceForm(request.POST)
        
        if form.is_valid():
            try:
                # Create Amazon configuration
                config = {
                    'search_query': form.cleaned_data['search_query'],
                    'category': form.cleaned_data.get('category', ''),
                    'max_pages': form.cleaned_data['max_pages']
                }
                
                # Test the connection and fetch initial data
                from .live_sources import AmazonDataSource
                amazon_source = AmazonDataSource(config)
                result = amazon_source.fetch_data()
                
                if not result['success']:
                    messages.error(request, f'Failed to scrape Amazon: {result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))
                
                # Create dataset from the fetched data
                dataset_result = create_dataset_from_dataframe(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    dataframe=result['data'],
                    source_type='amazon',
                    source_config=config,
                    is_public=form.cleaned_data.get('is_public', False),
                    is_live=True
                )
                
                if not dataset_result['success']:
                    messages.error(request, f'Failed to create dataset: {dataset_result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))
                
                # Create live data source
                live_source = LiveDataSource.objects.create(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    source_type='amazon',
                    config=config,
                    dataset=dataset_result['dataset'],
                    sync_interval=form.cleaned_data['sync_interval'],
                    status='active',
                    last_sync=timezone.now()
                )
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='live_source_create',
                    description=f'Created Amazon data source: {live_source.name}'
                )
                
                messages.success(request, f'Amazon data source "{live_source.name}" created successfully with {result["row_count"]} initial products!')
                return redirect('datasets:live_sources')
                
            except Exception as e:
                messages.error(request, f'Error creating Amazon data source: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))


class CreateUserInputDataSourceView(LoginRequiredMixin, TemplateView):
    """View to create user input data source"""
    template_name = 'datasets/create_user_input_source.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        from .forms import UserInputDataSourceForm
        context['form'] = UserInputDataSourceForm()
        context['page_title'] = 'Create User Input Data Source'
        return context
    
    def post(self, request, *args, **kwargs):
        from .forms import UserInputDataSourceForm
        from .models import LiveDataSource
        from .utils import create_dataset_from_dataframe
        import pandas as pd
        
        form = UserInputDataSourceForm(request.POST)
        
        if form.is_valid():
            try:
                # Create user input configuration
                config = {
                    'title': form.cleaned_data['form_title'],
                    'description': form.cleaned_data.get('form_description', ''),
                    'fields': form.cleaned_data['fields_config']
                }
                
                # Create empty dataset with the defined structure
                columns = [field['name'] for field in config['fields']]
                empty_df = pd.DataFrame(columns=columns)
                
                # Create dataset from the empty structure
                dataset_result = create_dataset_from_dataframe(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    dataframe=empty_df,
                    source_type='user_input',
                    source_config=config,
                    is_public=form.cleaned_data.get('is_public', False),
                    is_live=True
                )
                
                if not dataset_result['success']:
                    messages.error(request, f'Failed to create dataset: {dataset_result["error"]}')
                    return self.render_to_response(self.get_context_data(form=form))
                
                # Create live data source
                live_source = LiveDataSource.objects.create(
                    name=form.cleaned_data['name'],
                    description=form.cleaned_data.get('description', ''),
                    owner=request.user,
                    source_type='user_input',
                    config=config,
                    dataset=dataset_result['dataset'],
                    sync_interval=86400,  # Daily sync for user input
                    status='active'
                )
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='live_source_create',
                    description=f'Created user input data source: {live_source.name}'
                )
                
                messages.success(request, f'User input data source "{live_source.name}" created successfully!')
                return redirect('datasets:live_sources')
                
            except Exception as e:
                messages.error(request, f'Error creating user input data source: {str(e)}')
                return self.render_to_response(self.get_context_data(form=form))
        else:
            return self.render_to_response(self.get_context_data(form=form))


class SyncLiveDataSourceView(LoginRequiredMixin, View):
    """View to manually sync a live data source"""
    
    def post(self, request, pk):
        try:
            from .models import LiveDataSource
            from .live_sources import sync_live_data_source
            
            live_source = get_object_or_404(LiveDataSource, pk=pk, owner=request.user)
            
            # Perform sync
            result = sync_live_data_source(live_source)
            
            if result['success']:
                messages.success(request, f'Successfully synced "{live_source.name}": {result["message"]}')
            else:
                messages.error(request, f'Sync failed for "{live_source.name}": {result["error"]}')
            
            return JsonResponse(result)
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Sync error: {str(e)}'
            })


class DeleteLiveDataSourceView(LoginRequiredMixin, View):
    """View to delete a live data source"""
    
    def post(self, request, pk):
        try:
            from .models import LiveDataSource
            
            live_source = get_object_or_404(LiveDataSource, pk=pk, owner=request.user)
            source_name = live_source.name
            dataset = live_source.dataset
            
            # Delete the live source and associated dataset
            live_source.delete()
            dataset.delete()
            
            # Log activity
            ActivityLog.objects.create(
                user=request.user,
                action='live_source_delete',
                description=f'Deleted live data source: {source_name}'
            )
            
            messages.success(request, f'Live data source "{source_name}" deleted successfully.')
            return JsonResponse({'success': True})
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Delete error: {str(e)}'
            })


class UserInputFormView(TemplateView):
    """Public view for user input forms"""
    template_name = 'datasets/user_input_form.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        try:
            from .models import LiveDataSource
            live_source = get_object_or_404(LiveDataSource, pk=kwargs['pk'], source_type='user_input')
            
            # Check if dataset is public or user has access
            if not live_source.dataset.is_public and (not self.request.user.is_authenticated or live_source.owner != self.request.user):
                raise Http404("Form not found or access denied")
            
            context['live_source'] = live_source
            context['form_config'] = live_source.config
            context['page_title'] = live_source.config.get('title', 'Data Entry Form')
            
        except Exception as e:
            raise Http404("Form not found")
        
        return context
    
    def post(self, request, pk):
        try:
            from .models import LiveDataSource
            from .live_sources import UserInputDataSource
            import json
            
            live_source = get_object_or_404(LiveDataSource, pk=pk, source_type='user_input')
            
            # Check access
            if not live_source.dataset.is_public and (not request.user.is_authenticated or live_source.owner != request.user):
                return JsonResponse({'success': False, 'error': 'Access denied'})
            
            # Process form data
            form_data = request.POST.dict()
            form_data.pop('csrfmiddlewaretoken', None)  # Remove CSRF token
            
            # Create user input data source instance
            user_input_source = UserInputDataSource(live_source.config)
            
            # Process the data
            result = user_input_source.process_user_data([form_data])
            
            if result['success']:
                # Update the dataset with new data
                from .utils import update_dataset_with_dataframe
                import pandas as pd
                
                # Get existing data
                existing_data = get_table_data(live_source.dataset, limit=10000)
                existing_df = pd.DataFrame(existing_data['data'], columns=existing_data['columns']) if existing_data['data'] else pd.DataFrame()
                
                # Append new data
                new_df = result['data']
                if not existing_df.empty:
                    combined_df = pd.concat([existing_df, new_df], ignore_index=True)
                else:
                    combined_df = new_df
                
                # Update dataset
                update_result = update_dataset_with_dataframe(live_source.dataset, combined_df)
                
                if update_result['success']:
                    # Update dataset metadata
                    live_source.dataset.row_count = len(combined_df)
                    live_source.dataset.last_refreshed = timezone.now()
                    live_source.dataset.save()
                    
                    live_source.last_sync = timezone.now()
                    live_source.save()
                    
                    return JsonResponse({
                        'success': True,
                        'message': 'Data submitted successfully!'
                    })
                else:
                    return JsonResponse({
                        'success': False,
                        'error': f'Failed to save data: {update_result["error"]}'
                    })
            else:
                return JsonResponse({
                    'success': False,
                    'error': result['error']
                })
                
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Submission error: {str(e)}'
            })


