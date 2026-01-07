from django.db import models
from django.contrib.auth.models import User
from datasets.models import Dataset
import json

class AnalysisTemplate(models.Model):
    """Model to store analysis templates and configurations"""
    
    ANALYSIS_CATEGORY_CHOICES = [
        ('statistical', 'Statistical Analysis'),
        ('machine_learning', 'Machine Learning'),
        ('data_quality', 'Data Quality'),
        ('exploratory', 'Exploratory Data Analysis'),
    ]
    
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=50, choices=ANALYSIS_CATEGORY_CHOICES)
    description = models.TextField()
    parameters = models.JSONField()  # Store analysis parameters
    code_template = models.TextField()  # Python code template
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.name


class AnalysisResult(models.Model):
    """Model to store detailed analysis results"""
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('running', 'Running'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='analysis_results')
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='analysis_results')
    template = models.ForeignKey(AnalysisTemplate, on_delete=models.CASCADE, related_name='results')
    name = models.CharField(max_length=200)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    parameters_used = models.JSONField()  # Parameters used for this analysis
    results = models.JSONField()  # Analysis results
    visualizations = models.JSONField(default=dict)  # Plotly charts for results
    recommendations = models.TextField(blank=True)
    execution_time = models.FloatField(null=True, blank=True)  # in seconds
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} - {self.dataset.name}"


class Recommendation(models.Model):
    """Model to store AI-generated recommendations"""
    
    RECOMMENDATION_TYPE_CHOICES = [
        ('analysis', 'Analysis Recommendation'),
        ('visualization', 'Visualization Recommendation'),
        ('data_quality', 'Data Quality Recommendation'),
        ('feature_engineering', 'Feature Engineering'),
    ]
    
    PRIORITY_CHOICES = [
        ('low', 'Low'),
        ('medium', 'Medium'),
        ('high', 'High'),
        ('critical', 'Critical'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='recommendations')
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='recommendations')
    recommendation_type = models.CharField(max_length=50, choices=RECOMMENDATION_TYPE_CHOICES)
    title = models.CharField(max_length=200)
    description = models.TextField()
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES)
    action_items = models.JSONField(default=list)  # List of actionable items
    is_acknowledged = models.BooleanField(default=False)
    is_implemented = models.BooleanField(default=False)
    confidence_score = models.FloatField(default=0.0)  # AI confidence (0-1)
    created_at = models.DateTimeField(auto_now_add=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    implemented_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.title} - {self.dataset.name}"


class DataInsight(models.Model):
    """Model to store automatically discovered data insights"""
    
    INSIGHT_TYPE_CHOICES = [
        ('trend', 'Trend Detection'),
        ('anomaly', 'Anomaly Detection'),
        ('pattern', 'Pattern Recognition'),
        ('correlation', 'Correlation Insight'),
        ('distribution', 'Distribution Insight'),
    ]
    
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='insights')
    insight_type = models.CharField(max_length=50, choices=INSIGHT_TYPE_CHOICES)
    title = models.CharField(max_length=200)
    description = models.TextField()
    columns_involved = models.JSONField(default=list)  # List of column names
    statistical_evidence = models.JSONField(default=dict)  # Supporting statistics
    visualization_config = models.JSONField(default=dict)  # Plotly config for visualization
    confidence_score = models.FloatField(default=0.0)
    significance_level = models.FloatField(default=0.05)
    is_validated = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-confidence_score', '-created_at']
    
    def __str__(self):
        return f"{self.title} - {self.dataset.name}"
