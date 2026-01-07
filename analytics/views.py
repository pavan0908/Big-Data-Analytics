from django.shortcuts import render, redirect, get_object_or_404
from django.views.generic import ListView, DetailView, TemplateView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import JsonResponse
from django.contrib import messages
from django.db.models import Q
from .models import AnalysisTemplate, AnalysisResult, Recommendation, DataInsight
from datasets.models import Dataset
from core.models import ActivityLog
from core.gemini_ai import gemini_service
from django.utils import timezone

class AnalysisView(LoginRequiredMixin, TemplateView):
    """Main analysis interface"""
    template_name = 'analytics/analysis.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        context.update({
            'datasets': Dataset.objects.filter(
                Q(owner=user) | Q(is_public=True)
            ),
            'analysis_templates': AnalysisTemplate.objects.filter(is_active=True),
            'recent_results': AnalysisResult.objects.filter(user=user)[:5],
        })
        
        return context

class RunAnalysisView(LoginRequiredMixin, View):
    """View to run analysis on datasets"""
    
    def post(self, request):
        try:
            import json
            from .utils import perform_descriptive_analysis, detect_outliers, perform_correlation_analysis, perform_distribution_analysis
            from datasets.models import Dataset
            
            data = json.loads(request.body)
            dataset_id = data.get('dataset_id')
            analysis_type = data.get('analysis_type')
            
            if not dataset_id or not analysis_type:
                return JsonResponse({
                    'success': False,
                    'error': 'Missing required fields: dataset_id, analysis_type'
                })
            
            # Get dataset
            dataset = get_object_or_404(Dataset, 
                pk=dataset_id,
                **({} if Dataset.objects.filter(pk=dataset_id, is_public=True).exists() 
                   else {'owner': request.user})
            )
            
            # Run analysis based on type
            if analysis_type == 'descriptive':
                result = perform_descriptive_analysis(dataset)
                analysis_name = f'Descriptive Statistics - {dataset.name}'
            elif analysis_type == 'outlier':
                result = detect_outliers(dataset)
                analysis_name = f'Outlier Detection - {dataset.name}'
            elif analysis_type == 'correlation':
                result = perform_correlation_analysis(dataset)
                analysis_name = f'Correlation Analysis - {dataset.name}'
            elif analysis_type == 'distribution':
                from .utils import perform_distribution_analysis
                result = perform_distribution_analysis(dataset)
                analysis_name = f'Distribution Analysis - {dataset.name}'
            else:
                return JsonResponse({
                    'success': False,
                    'error': f'Unsupported analysis type: {analysis_type}'
                })
            
            if result['success']:
                # Save analysis result
                from .models import AnalysisTemplate, AnalysisResult
                import datetime
                
                # Get or create analysis template
                template, created = AnalysisTemplate.objects.get_or_create(
                    name=analysis_type.title() + ' Analysis',
                    defaults={
                        'category': 'statistical',
                        'description': f'Automated {analysis_type} analysis',
                        'parameters': {},
                        'code_template': f'{analysis_type}_analysis'
                    }
                )
                
                # Create analysis result
                analysis_result = AnalysisResult.objects.create(
                    user=request.user,
                    dataset=dataset,
                    template=template,
                    name=analysis_name,
                    status='completed',
                    parameters_used={'analysis_type': analysis_type},
                    results=result['results'],
                    recommendations='\n'.join([f"• {rec['title']}: {rec['description']}" for rec in result['results'].get('recommendations', [])]),
                    completed_at=datetime.datetime.now()
                )
                
                # Generate recommendations
                from .models import Recommendation
                for rec in result['results'].get('recommendations', []):
                    Recommendation.objects.create(
                        user=request.user,
                        dataset=dataset,
                        recommendation_type=rec.get('type', 'analysis'),
                        title=rec['title'],
                        description=rec['description'],
                        priority=rec.get('priority', 'medium'),
                        action_items=rec.get('action_items', []),
                        confidence_score=0.8
                    )
                
                # Generate AI insights using Gemini
                try:
                    ai_insights = gemini_service.generate_insights(result['results'])
                    
                    # Create AI-generated recommendations
                    for insight in ai_insights.get('recommendations', []):
                        Recommendation.objects.create(
                            user=request.user,
                            dataset=dataset,
                            recommendation_type='ai_insight',
                            title=f"AI Insight: {insight[:50]}...",
                            description=insight,
                            priority='medium',
                            action_items=[],
                            confidence_score=0.7
                        )
                except Exception as ai_error:
                    # Don't fail the entire analysis if AI fails
                    print(f"AI insights generation failed: {ai_error}")
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='analysis_run',
                    description=f'Ran {analysis_type} analysis on {dataset.name}'
                )
                
                return JsonResponse({
                    'success': True,
                    'analysis_id': analysis_result.pk,
                    'results': result['results']
                })
            else:
                return JsonResponse(result)
                
        except json.JSONDecodeError:
            return JsonResponse({
                'success': False,
                'error': 'Invalid JSON data'
            })
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error running analysis: {str(e)}'
            })

class AnalysisResultsView(LoginRequiredMixin, ListView):
    """View to list analysis results"""
    model = AnalysisResult
    template_name = 'analytics/analysis_results.html'
    context_object_name = 'results'
    paginate_by = 10
    
    def get_queryset(self):
        return AnalysisResult.objects.filter(user=self.request.user).order_by('-created_at')

class AnalysisResultDetailView(LoginRequiredMixin, DetailView):
    """View to show detailed analysis results"""
    model = AnalysisResult
    template_name = 'analytics/analysis_result_detail.html'
    context_object_name = 'result'
    
    def get_queryset(self):
        return AnalysisResult.objects.filter(user=self.request.user)

class RecommendationsView(LoginRequiredMixin, ListView):
    """View to list AI recommendations"""
    model = Recommendation
    template_name = 'analytics/recommendations.html'
    context_object_name = 'recommendations'
    paginate_by = 15
    
    def get_queryset(self):
        return Recommendation.objects.filter(user=self.request.user).order_by('-created_at')

class AcknowledgeRecommendationView(LoginRequiredMixin, View):
    """View to acknowledge a recommendation"""
    
    def post(self, request, pk):
        recommendation = get_object_or_404(
            Recommendation, 
            pk=pk, 
            user=request.user
        )
        
        recommendation.is_acknowledged = True
        recommendation.save()
        
        messages.success(request, 'Recommendation acknowledged.')
        return JsonResponse({'success': True})

class ImplementRecommendationView(LoginRequiredMixin, View):
    """View to mark a recommendation as implemented"""
    
    def post(self, request, pk):
        recommendation = get_object_or_404(
            Recommendation, 
            pk=pk, 
            user=request.user
        )
        
        recommendation.is_implemented = True
        recommendation.save()
        
        messages.success(request, 'Recommendation marked as implemented.')
        return JsonResponse({'success': True})

class InsightsView(LoginRequiredMixin, ListView):
    """View to list data insights"""
    model = DataInsight
    template_name = 'analytics/insights.html'
    context_object_name = 'insights'
    paginate_by = 15
    
    def get_queryset(self):
        user = self.request.user
        return DataInsight.objects.filter(
            dataset__in=Dataset.objects.filter(
                Q(owner=user) | Q(is_public=True)
            )
        ).order_by('-confidence_score', '-created_at')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        
        # Add datasets for insight generation
        context['datasets'] = Dataset.objects.filter(
            Q(owner=user) | Q(is_public=True)
        ).order_by('-created_at')
        
        return context

class InsightDetailView(LoginRequiredMixin, DetailView):
    """View to show detailed insight information"""
    model = DataInsight
    template_name = 'analytics/insight_detail.html'
    context_object_name = 'insight'
    
    def get_queryset(self):
        user = self.request.user
        return DataInsight.objects.filter(
            dataset__in=Dataset.objects.filter(
                Q(owner=user) | Q(is_public=True)
            )
        )

class GenerateInsightsView(LoginRequiredMixin, View):
    """View to generate insights for a dataset"""
    
    def post(self, request, dataset_pk):
        dataset = get_object_or_404(
            Dataset, 
            pk=dataset_pk,
            **({} if Dataset.objects.filter(pk=dataset_pk, is_public=True).exists() 
               else {'owner': request.user})
        )
        
        try:
            from .utils import generate_insights
            
            # Generate insights for the dataset
            insights_result = generate_insights(dataset)
            
            if insights_result['success']:
                insights_count = 0
                for insight_data in insights_result['insights']:
                    insight, created = DataInsight.objects.get_or_create(
                        dataset=dataset,
                        insight_type=insight_data['type'],
                        title=insight_data['title'],
                        defaults={
                            'description': insight_data['description'],
                            'confidence_score': insight_data.get('confidence_score', 0.7),
                            'statistical_evidence': insight_data.get('statistical_evidence', {}),
                            'columns_involved': insight_data.get('columns_involved', [])
                        }
                    )
                    if created:
                        insights_count += 1
                
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='insights_generated',
                    description=f'Generated {insights_count} insights for {dataset.name}'
                )
                
                messages.success(request, f'Generated {insights_count} new insights for {dataset.name}.')
                return JsonResponse({
                    'success': True,
                    'insights_count': insights_count,
                    'message': f'Generated {insights_count} new insights'
                })
            else:
                return JsonResponse(insights_result)
                
        except Exception as e:
            messages.error(request, f'Error generating insights: {str(e)}')
            return JsonResponse({
                'success': False,
                'error': f'Error generating insights: {str(e)}'
            })


class AIAnalysisView(LoginRequiredMixin, View):
    """AI-powered dataset analysis using Gemini"""
    
    def post(self, request, dataset_pk):
        dataset = get_object_or_404(
            Dataset, 
            pk=dataset_pk,
            **({} if Dataset.objects.filter(pk=dataset_pk, is_public=True).exists() 
               else {'owner': request.user})
        )
        
        try:
            from datasets.utils import get_table_data
            
            # Prepare dataset information for AI analysis
            dataset_info = {
                'id': dataset.pk,
                'name': dataset.name,
                'description': dataset.description,
                'row_count': dataset.row_count,
                'column_count': dataset.column_count,
                'columns': [
                    {
                        'name': col.name,
                        'data_type': col.data_type,
                        'is_nullable': col.is_nullable
                    }
                    for col in dataset.columns.all()
                ]
            }
            
            # Get sample data for AI analysis
            sample_data_result = get_table_data(dataset, limit=10)
            sample_data = sample_data_result.get('data', [])
            
            # Get AI analysis
            ai_analysis = gemini_service.analyze_dataset(dataset_info, sample_data)
            
            # Save insights as DataInsight objects
            insights_created = 0
            for insight in ai_analysis.get('key_insights', []):
                insight_obj, created = DataInsight.objects.get_or_create(
                    dataset=dataset,
                    title=f"AI Analysis: {insight[:50]}...",
                    defaults={
                        'description': insight,
                        'insight_type': 'pattern',  # Use valid choice from model
                        'confidence_score': 0.8,
                        'statistical_evidence': ai_analysis  # Use correct field name
                    }
                )
                if created:
                    insights_created += 1
            
            # Create recommendations from AI analysis
            for rec in ai_analysis.get('data_quality', {}).get('recommendations', []):
                Recommendation.objects.get_or_create(
                    user=request.user,
                    dataset=dataset,
                    title=f"Data Quality: {rec[:50]}...",
                    defaults={
                        'description': rec,
                        'recommendation_type': 'data_quality',
                        'priority': 'high',
                        'confidence_score': 0.8
                    }
                )
            
            # Log activity
            ActivityLog.objects.create(
                user=request.user,
                action='ai_analysis',
                description=f'AI analysis completed for {dataset.name}'
            )
            
            return JsonResponse({
                'success': True,
                'analysis': ai_analysis,
                'insights_created': insights_created,
                'message': f'AI analysis completed. {insights_created} insights generated.'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': f'Error running AI analysis: {str(e)}'
            })
    
    def get(self, request, dataset_pk):
        """Display AI analysis page"""
        dataset = get_object_or_404(
            Dataset, 
            pk=dataset_pk,
            **({} if Dataset.objects.filter(pk=dataset_pk, is_public=True).exists() 
               else {'owner': request.user})
        )
        
        return render(request, 'analytics/ai_analysis.html', {
            'dataset': dataset
        })


class GenerateCleaningPlanView(LoginRequiredMixin, View):
    """Generate cleaning plan for a dataset"""
    def post(self, request, dataset_pk):
        dataset = get_object_or_404(
            Dataset,
            pk=dataset_pk,
            **({} if Dataset.objects.filter(pk=dataset_pk, is_public=True).exists()
               else {'owner': request.user})
        )
        try:
            from .utils import generate_cleaning_plan
            result = generate_cleaning_plan(dataset)
            if result.get('success'):
                return JsonResponse({'success': True, 'plan': result['plan']})
            return JsonResponse({'success': False, 'error': result.get('error', 'Failed to generate cleaning plan')})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})


class ApplyCleaningView(LoginRequiredMixin, View):
    """Apply cleaning operations to a dataset based on a submitted plan"""
    def post(self, request, dataset_pk):
        dataset = get_object_or_404(
            Dataset,
            pk=dataset_pk,
            **({} if Dataset.objects.filter(pk=dataset_pk, is_public=True).exists()
               else {'owner': request.user})
        )
        try:
            import json
            payload = json.loads(request.body or '{}')
            plan = payload.get('plan', {})
            if not plan:
                return JsonResponse({'success': False, 'error': 'Missing cleaning plan'})
            from .utils import apply_cleaning
            result = apply_cleaning(dataset, plan)
            if result.get('success'):
                # Update dataset metadata
                dataset.row_count = result.get('rows_after', dataset.row_count)
                dataset.last_refreshed = timezone.now()
                dataset.save(update_fields=['row_count', 'last_refreshed'])
                ActivityLog.objects.create(
                    user=request.user,
                    action='dataset_cleaned',
                    description=f'Applied cleaning to {dataset.name}'
                )
                return JsonResponse({'success': True, **result})
            return JsonResponse({'success': False, 'error': result.get('error', 'Failed to apply cleaning')})
        except json.JSONDecodeError:
            return JsonResponse({'success': False, 'error': 'Invalid JSON payload'})
        except Exception as e:
            return JsonResponse({'success': False, 'error': str(e)})

# API Views
class AnalysisTemplatesAPIView(LoginRequiredMixin, View):
    """API view to get analysis templates"""
    
    def get(self, request):
        templates = list(
            AnalysisTemplate.objects.filter(is_active=True)
            .values('id', 'name', 'description', 'category', 'parameters')
        )
        return JsonResponse({'templates': templates})

class RunAnalysisAPIView(LoginRequiredMixin, View):
    """API view to run analysis"""
    
    def post(self, request):
        try:
            import json
            from .utils import perform_descriptive_analysis, detect_outliers, perform_correlation_analysis, perform_distribution_analysis
            
            data = json.loads(request.body)
            dataset_id = data.get('dataset_id')
            analysis_type = data.get('analysis_type')
            
            if not dataset_id or not analysis_type:
                return JsonResponse({
                    'success': False,
                    'error': 'Missing required fields: dataset_id, analysis_type'
                })
            
            # Get dataset
            dataset = get_object_or_404(Dataset, 
                pk=dataset_id,
                **({} if Dataset.objects.filter(pk=dataset_id, is_public=True).exists() 
                   else {'owner': request.user})
            )
            
            # Run analysis based on type
            if analysis_type == 'descriptive':
                result = perform_descriptive_analysis(dataset)
            elif analysis_type == 'outlier':
                result = detect_outliers(dataset)
            elif analysis_type == 'correlation':
                result = perform_correlation_analysis(dataset)
            elif analysis_type == 'distribution':
                result = perform_distribution_analysis(dataset)
            else:
                return JsonResponse({
                    'success': False,
                    'error': f'Unsupported analysis type: {analysis_type}'
                })
            
            if result['success']:
                # Log activity
                ActivityLog.objects.create(
                    user=request.user,
                    action='analysis_run',
                    description=f'Ran {analysis_type} analysis on {dataset.name}'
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
                'error': f'Error running analysis: {str(e)}'
            })
