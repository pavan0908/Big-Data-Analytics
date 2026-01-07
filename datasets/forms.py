from django import forms
from django.core.exceptions import ValidationError
from .models import Dataset, Query, Visualization
import os

class DatasetUploadForm(forms.ModelForm):
    """Form for uploading datasets"""
    
    file = forms.FileField(
        widget=forms.FileInput(attrs={
            'class': 'form-control',
            'accept': '.csv,.xlsx,.json'
        }),
        help_text='Supported formats: CSV, XLSX, JSON (Max size: 50MB)'
    )
    
    class Meta:
        model = Dataset
        fields = ['name', 'description', 'is_public', 'file']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'is_public': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
    
    def clean_file(self):
        file = self.cleaned_data.get('file')
        if file:
            # Check file size (50MB limit)
            if file.size > 50 * 1024 * 1024:
                raise ValidationError('File size cannot exceed 50MB.')
            
            # Check file extension
            ext = os.path.splitext(file.name)[1].lower()
            if ext not in ['.csv', '.xlsx', '.json']:
                raise ValidationError('Only CSV, XLSX, and JSON files are supported.')
        
        return file
    
    def clean_name(self):
        name = self.cleaned_data.get('name')
        if name and Dataset.objects.filter(name=name).exists():
            raise ValidationError('A dataset with this name already exists.')
        return name

class QueryForm(forms.ModelForm):
    """Form for saving SQL queries"""
    
    class Meta:
        model = Query
        fields = ['name', 'sql_query']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter query name...'
            }),
            'sql_query': forms.Textarea(attrs={
                'class': 'form-control query-editor',
                'rows': 10,
                'placeholder': 'Enter your SQL query here...'
            }),
        }
    
    def clean_sql_query(self):
        sql_query = self.cleaned_data.get('sql_query')
        if not sql_query:
            raise ValidationError('SQL query cannot be empty.')
        
        # Basic SQL validation (can be enhanced)
        sql_query = sql_query.strip()
        if not sql_query.upper().startswith(('SELECT', 'WITH', 'SHOW')):
            raise ValidationError('Only SELECT, WITH, and SHOW queries are allowed.')
        
        return sql_query

class VisualizationForm(forms.ModelForm):
    """Form for creating visualizations"""
    
    CHART_TYPES = [
        ('bar', 'Bar Chart'),
        ('line', 'Line Chart'),
        ('scatter', 'Scatter Plot'),
        ('histogram', 'Histogram'),
        ('box', 'Box Plot'),
        ('heatmap', 'Heatmap'),
        ('pie', 'Pie Chart'),
        ('area', 'Area Chart'),
    ]
    
    chart_type = forms.ChoiceField(
        choices=CHART_TYPES,
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    
    class Meta:
        model = Visualization
        fields = ['name', 'chart_type']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter visualization name...'
            }),
        }

class DatasetColumnsForm(forms.Form):
    """Form for defining dataset columns during upload"""
    
    def __init__(self, columns=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        
        if columns:
            DATA_TYPES = [
                ('str', 'Text'),
                ('int', 'Integer'),
                ('float', 'Decimal'),
                ('datetime', 'Date/Time'),
                ('bool', 'Boolean'),
            ]
            
            for i, column in enumerate(columns):
                self.fields[f'column_{i}_name'] = forms.CharField(
                    label='Column Name',
                    initial=column,
                    widget=forms.TextInput(attrs={'class': 'form-control'})
                )
                self.fields[f'column_{i}_type'] = forms.ChoiceField(
                    label='Data Type',
                    choices=DATA_TYPES,
                    initial='str',
                    widget=forms.Select(attrs={'class': 'form-control'})
                )

class QueryExecutionForm(forms.Form):
    """Form for executing SQL queries"""
    
    sql_query = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control query-editor',
            'rows': 8,
            'placeholder': 'Enter your SQL query here...'
        }),
        help_text='Write your SQL query. Supported commands: SELECT, SHOW, DESCRIBE'
    )
    
    limit = forms.IntegerField(
        initial=1000,
        min_value=1,
        max_value=10000,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': '1000'
        }),
        help_text='Maximum number of results to return (1-10000)'
    )
    
    def clean_sql_query(self):
        sql_query = self.cleaned_data.get('sql_query')
        if not sql_query:
            raise ValidationError('SQL query cannot be empty.')
        
        # Remove extra whitespace
        sql_query = ' '.join(sql_query.split())
        
        # Basic security check - prevent destructive operations
        dangerous_keywords = [
            'DROP', 'DELETE', 'UPDATE', 'INSERT', 'CREATE', 'ALTER', 
            'TRUNCATE', 'GRANT', 'REVOKE', 'EXEC', 'EXECUTE'
        ]
        
        sql_upper = sql_query.upper()
        for keyword in dangerous_keywords:
            if keyword in sql_upper:
                raise ValidationError(f'Query contains forbidden keyword: {keyword}')
        
        return sql_query


class RedditDataSourceForm(forms.Form):
    """Form for configuring Reddit data source"""
    
    name = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter data source name...'
        })
    )
    
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Optional description...'
        })
    )
    
    subreddit = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'e.g., python, datascience, all'
        }),
        help_text='Subreddit name (without r/)'
    )
    
    search_query = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Optional search query...'
        }),
        help_text='Leave empty to get all posts from subreddit'
    )
    
    sort = forms.ChoiceField(
        choices=[
            ('hot', 'Hot'),
            ('new', 'New'),
            ('top', 'Top'),
            ('rising', 'Rising'),
        ],
        initial='hot',
        widget=forms.Select(attrs={'class': 'form-control'})
    )
    
    time_filter = forms.ChoiceField(
        choices=[
            ('hour', 'Past Hour'),
            ('day', 'Past Day'),
            ('week', 'Past Week'),
            ('month', 'Past Month'),
            ('year', 'Past Year'),
            ('all', 'All Time'),
        ],
        initial='day',
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text='Time filter for top posts'
    )
    
    limit = forms.IntegerField(
        initial=100,
        min_value=1,
        max_value=1000,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': '100'
        }),
        help_text='Number of posts to fetch (1-1000)'
    )
    
    sync_interval = forms.IntegerField(
        initial=3600,
        min_value=300,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': '3600'
        }),
        help_text='Sync interval in seconds (minimum 300 = 5 minutes)'
    )
    
    is_public = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        help_text='Make this dataset publicly accessible'
    )







class UserInputDataSourceForm(forms.Form):
    """Form for configuring user input data source"""
    
    name = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter data source name...'
        })
    )
    
    description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 3,
            'placeholder': 'Optional description...'
        })
    )
    
    form_title = forms.CharField(
        max_length=200,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Data Entry Form'
        }),
        help_text='Title for the data entry form'
    )
    
    form_description = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Instructions for users...'
        }),
        help_text='Instructions for users filling the form'
    )
    
    fields_config = forms.CharField(
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 10,
            'placeholder': '''[
  {
    "name": "name",
    "label": "Full Name",
    "type": "text",
    "required": true
  },
  {
    "name": "age",
    "label": "Age",
    "type": "number",
    "required": false
  }
]'''
        }),
        help_text='Field configuration as JSON array'
    )
    
    is_public = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        help_text='Make this dataset publicly accessible'
    )
    
    def clean_fields_config(self):
        fields_config = self.cleaned_data.get('fields_config')
        if not fields_config:
            raise ValidationError('Fields configuration is required')
        
        try:
            import json
            fields = json.loads(fields_config)
            
            if not isinstance(fields, list):
                raise ValidationError('Fields configuration must be a JSON array')
            
            if not fields:
                raise ValidationError('At least one field is required')
            
            # Validate each field
            for i, field in enumerate(fields):
                if not isinstance(field, dict):
                    raise ValidationError(f'Field {i+1} must be an object')
                
                if 'name' not in field:
                    raise ValidationError(f'Field {i+1} must have a "name" property')
                
                if 'label' not in field:
                    raise ValidationError(f'Field {i+1} must have a "label" property')
                
                field_type = field.get('type', 'text')
                valid_types = ['text', 'number', 'integer', 'email', 'date', 'datetime', 'textarea', 'select']
                if field_type not in valid_types:
                    raise ValidationError(f'Field {i+1} has invalid type. Valid types: {", ".join(valid_types)}')
            
            return fields
            
        except json.JSONDecodeError:
            raise ValidationError('Fields configuration must be valid JSON')


