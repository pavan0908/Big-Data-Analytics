from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone
import json

class Dataset(models.Model):
    """Model to store dataset metadata"""
    
    FILE_TYPE_CHOICES = [
        ('csv', 'CSV'),
        ('xlsx', 'Excel'),
        ('json', 'JSON'),
    ]
    
    SOURCE_TYPE_CHOICES = [
        ('file', 'File Upload'),
        ('reddit', 'Reddit Data'),
        ('user_input', 'User Input'),
    ]
    
    name = models.CharField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='datasets')
    file_path = models.CharField(max_length=500, blank=True, null=True)
    file_type = models.CharField(max_length=10, choices=FILE_TYPE_CHOICES)
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES, default='file')
    source_config = models.JSONField(blank=True, null=True)  # Store API endpoints, Reddit params, etc.
    is_public = models.BooleanField(default=False)
    is_live = models.BooleanField(default=False)  # Whether data is refreshed automatically
    refresh_interval = models.IntegerField(default=3600)  # Refresh interval in seconds
    last_refreshed = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    row_count = models.IntegerField(default=0)
    column_count = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def get_absolute_url(self):
        """Return the URL to view this dataset"""
        from django.urls import reverse
        return reverse('datasets:dataset_detail', kwargs={'pk': self.pk})
    
    def get_table_name(self):
        """Generate table name for this dataset"""
        return f"dataset_{self.pk}_{self.name.lower().replace(' ', '_')}"


class DatasetColumn(models.Model):
    """Model to store column information for datasets"""
    
    DATA_TYPE_CHOICES = [
        ('int', 'Integer'),
        ('float', 'Float'),
        ('str', 'String'),
        ('datetime', 'DateTime'),
        ('bool', 'Boolean'),
    ]
    
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='columns')
    name = models.CharField(max_length=100)
    data_type = models.CharField(max_length=20, choices=DATA_TYPE_CHOICES)
    is_nullable = models.BooleanField(default=True)
    order = models.IntegerField(default=0)
    
    class Meta:
        ordering = ['order']
        unique_together = ['dataset', 'name']
    
    def __str__(self):
        return f"{self.dataset.name}.{self.name}"


class Query(models.Model):
    """Model to store user queries"""
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='queries')
    name = models.CharField(max_length=200)
    sql_query = models.TextField()
    datasets = models.ManyToManyField(Dataset, related_name='queries')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    execution_time = models.FloatField(null=True, blank=True)  # in seconds
    result_count = models.IntegerField(null=True, blank=True)
    
    class Meta:
        ordering = ['-updated_at']
    
    def __str__(self):
        return self.name


class Visualization(models.Model):
    """Model to store visualization configurations"""
    
    CHART_TYPE_CHOICES = [
        ('bar', 'Bar Chart'),
        ('line', 'Line Chart'),
        ('scatter', 'Scatter Plot'),
        ('histogram', 'Histogram'),
        ('box', 'Box Plot'),
        ('heatmap', 'Heatmap'),
        ('pie', 'Pie Chart'),
        ('area', 'Area Chart'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='visualizations')
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='visualizations')
    name = models.CharField(max_length=200)
    chart_type = models.CharField(max_length=20, choices=CHART_TYPE_CHOICES)
    config = models.JSONField()  # Store Plotly configuration
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-updated_at']
    
    def __str__(self):
        return self.name


class Analysis(models.Model):
    """Model to store analysis results"""
    
    ANALYSIS_TYPE_CHOICES = [
        ('descriptive', 'Descriptive Statistics'),
        ('outlier', 'Outlier Detection'),
        ('correlation', 'Correlation Analysis'),
        ('distribution', 'Distribution Analysis'),
        ('regression', 'Regression Analysis'),
        ('clustering', 'Clustering Analysis'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='analyses')
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name='analyses')
    name = models.CharField(max_length=200)
    analysis_type = models.CharField(max_length=20, choices=ANALYSIS_TYPE_CHOICES)
    results = models.JSONField()  # Store analysis results
    recommendations = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name


class LiveDataSource(models.Model):
    """Model to store live data source configurations"""
    
    SOURCE_TYPE_CHOICES = [
        ('reddit', 'Reddit API'),
        ('user_input', 'User Input Form'),
    ]
    
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('inactive', 'Inactive'),
        ('error', 'Error'),
    ]
    
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='live_sources')
    source_type = models.CharField(max_length=20, choices=SOURCE_TYPE_CHOICES)
    config = models.JSONField()  # Store source-specific configuration
    dataset = models.OneToOneField(Dataset, on_delete=models.CASCADE, related_name='live_source')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    last_sync = models.DateTimeField(blank=True, null=True)
    sync_interval = models.IntegerField(default=3600)  # Sync interval in seconds
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_source_type_display()})"
