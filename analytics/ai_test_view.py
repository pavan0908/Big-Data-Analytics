"""
Simple view to test AI analysis functionality
"""
from django.shortcuts import get_object_or_404
from django.http import JsonResponse
from django.views import View
from datasets.models import Dataset
from core.gemini_ai import GeminiAIService

class AITestView(View):
    """Simple test view for AI functionality"""
    
    def get(self, request):
        try:
            # Test Gemini AI service
            gemini_service = GeminiAIService()
            
            # Test with dummy data
            test_data = {
                'id': 1,
                'name': 'Test Dataset',
                'description': 'A test dataset for AI analysis',
                'row_count': 100,
                'column_count': 5,
                'columns': [
                    {'name': 'id', 'data_type': 'integer', 'is_nullable': False},
                    {'name': 'name', 'data_type': 'text', 'is_nullable': False},
                    {'name': 'age', 'data_type': 'integer', 'is_nullable': True},
                    {'name': 'salary', 'data_type': 'decimal', 'is_nullable': True},
                    {'name': 'department', 'data_type': 'text', 'is_nullable': True},
                ]
            }
            
            sample_data = [
                [1, 'John Doe', 30, 50000.00, 'Engineering'],
                [2, 'Jane Smith', 25, 60000.00, 'Marketing'],
                [3, 'Bob Johnson', 35, 70000.00, 'Engineering'],
                [4, 'Alice Brown', 28, 55000.00, 'HR'],
                [5, 'Charlie Wilson', 42, 80000.00, 'Engineering'],
            ]
            
            # Call AI analysis
            result = gemini_service.analyze_dataset(test_data, sample_data)
            
            return JsonResponse({
                'success': True,
                'message': 'AI service is working correctly',
                'result': result
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'error': str(e),
                'message': 'AI service test failed'
            })