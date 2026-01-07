import pandas as pd
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from scipy import stats
import warnings
import json
import requests
import logging
from django.conf import settings
from django.core.cache import cache
warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)

def convert_numpy_types(obj):
    """
    Convert NumPy types to Python native types for JSON serialization
    """
    if isinstance(obj, dict):
        return {key: convert_numpy_types(value) for key, value in obj.items()}
    elif isinstance(obj, list):
        return [convert_numpy_types(item) for item in obj]
    elif isinstance(obj, np.integer):
        return int(obj)
    elif isinstance(obj, np.floating):
        return float(obj)
    elif isinstance(obj, np.bool_):
        return bool(obj)
    elif isinstance(obj, np.ndarray):
        return obj.tolist()
    elif pd.isna(obj):
        return None
    else:
        return obj

class GeminiAIService:
    """
    Service class for interacting with Google Gemini AI API
    """
    
    def __init__(self):
        self.api_key = getattr(settings, 'GEMINI_API_KEY', '')
        self.model = getattr(settings, 'GEMINI_MODEL', 'gemini-2.0-flash-exp')
        self.base_url = 'https://generativelanguage.googleapis.com/v1beta/models'
    
    def analyze_text(self, text_input, cache_key=None):
        """
        Analyze text using Gemini AI
        """
        if not self.api_key:
            return {
                'success': False,
                'error': 'Gemini API key not configured'
            }
        
        # Check cache first if cache_key provided
        if cache_key:
            cached_result = cache.get(cache_key)
            if cached_result:
                return cached_result
        
        try:
            url = f"{self.base_url}/{self.model}:generateContent"
            
            headers = {
                'Content-Type': 'application/json',
            }
            
            data = {
                'contents': [{
                    'parts': [{
                        'text': text_input
                    }]
                }],
                'generationConfig': {
                    'temperature': 0.7,
                    'topK': 40,
                    'topP': 0.95,
                    'maxOutputTokens': 2048,
                }
            }
            
            params = {
                'key': self.api_key
            }
            
            response = requests.post(url, headers=headers, json=data, params=params, timeout=30)
            
            if response.status_code == 200:
                result = response.json()
                
                if 'candidates' in result and len(result['candidates']) > 0:
                    candidate = result['candidates'][0]
                    if 'content' in candidate and 'parts' in candidate['content']:
                        analysis = candidate['content']['parts'][0]['text']
                        
                        result_data = {
                            'success': True,
                            'analysis': analysis,
                            'model_used': self.model
                        }
                        
                        # Cache result if cache_key provided
                        if cache_key:
                            cache.set(cache_key, result_data, timeout=3600)  # Cache for 1 hour
                        
                        return result_data
                    else:
                        return {
                            'success': False,
                            'error': 'Invalid response format from Gemini API'
                        }
                else:
                    return {
                        'success': False,
                        'error': 'No candidates returned from Gemini API'
                    }
            else:
                error_detail = ''
                try:
                    error_response = response.json()
                    error_detail = error_response.get('error', {}).get('message', 'Unknown API error')
                except:
                    error_detail = f'HTTP {response.status_code}: {response.text[:200]}'
                
                return {
                    'success': False,
                    'error': f'Gemini API error: {error_detail}'
                }
        
        except requests.exceptions.Timeout:
            return {
                'success': False,
                'error': 'Request to Gemini API timed out'
            }
        except requests.exceptions.RequestException as e:
            return {
                'success': False,
                'error': f'Network error communicating with Gemini API: {str(e)}'
            }
        except Exception as e:
            return {
                'success': False,
                'error': f'Unexpected error in Gemini AI service: {str(e)}'
            }

def perform_descriptive_analysis(dataset):
    """
    Perform descriptive statistical analysis on a dataset
    """
    try:
        from datasets.utils import get_table_data
        
        # Get dataset data
        table_data = get_table_data(dataset, limit=10000)  # Analyze up to 10k rows
        df = pd.DataFrame(table_data['data'], columns=table_data['columns'])
        
        if df.empty:
            return {
                'success': False,
                'error': 'No data available for analysis'
            }
        
        # Separate numeric and categorical columns
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        
        results = {
            'dataset_info': convert_numpy_types({
                'total_rows': len(df),
                'total_columns': len(df.columns),
                'numeric_columns': len(numeric_cols),
                'categorical_columns': len(categorical_cols),
                'missing_values': df.isnull().sum().sum()
            }),
            'numeric_analysis': {},
            'categorical_analysis': {},
            'missing_data_analysis': {}
        }
        
        # Numeric column analysis
        if numeric_cols:
            numeric_stats = df[numeric_cols].describe()
            results['numeric_analysis'] = {
                'summary_statistics': convert_numpy_types(numeric_stats.to_dict()),
                'column_details': {}
            }
            
            for col in numeric_cols:
                col_data = df[col].dropna()
                if len(col_data) > 0:
                    column_stats = {
                        'mean': col_data.mean(),
                        'median': col_data.median(),
                        'std': col_data.std(),
                        'min': col_data.min(),
                        'max': col_data.max(),
                        'skewness': stats.skew(col_data),
                        'kurtosis': stats.kurtosis(col_data),
                        'missing_count': df[col].isnull().sum(),
                        'unique_values': col_data.nunique()
                    }
                    results['numeric_analysis']['column_details'][col] = convert_numpy_types(column_stats)
        
        # Categorical column analysis
        if categorical_cols:
            results['categorical_analysis'] = {}
            for col in categorical_cols:
                col_data = df[col].dropna()
                if len(col_data) > 0:
                    value_counts = col_data.value_counts().head(10)
                    cat_stats = {
                        'unique_values': col_data.nunique(),
                        'most_frequent': str(col_data.mode().iloc[0]) if len(col_data.mode()) > 0 else 'N/A',
                        'missing_count': df[col].isnull().sum(),
                        'value_distribution': value_counts.to_dict()
                    }
                    results['categorical_analysis'][col] = convert_numpy_types(cat_stats)
        
        # Missing data analysis
        missing_data = df.isnull().sum()
        results['missing_data_analysis'] = {
            'columns_with_missing': convert_numpy_types(missing_data[missing_data > 0].to_dict()),
            'missing_percentage': convert_numpy_types((missing_data / len(df) * 100).to_dict())
        }
        
        # Generate insights and recommendations
        recommendations = generate_descriptive_recommendations(results, df)
        results['recommendations'] = recommendations
        
        return {
            'success': True,
            'results': results
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error in descriptive analysis: {str(e)}'
        }

def detect_outliers(dataset):
    """
    Detect outliers in numeric columns using multiple methods
    """
    try:
        from datasets.utils import get_table_data
        
        table_data = get_table_data(dataset, limit=10000)
        df = pd.DataFrame(table_data['data'], columns=table_data['columns'])
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        
        if not numeric_cols:
            return {
                'success': False,
                'error': 'No numeric columns found for outlier detection'
            }
        
        results = {}
        
        for col in numeric_cols:
            col_data = df[col].dropna()
            if len(col_data) < 10:  # Need minimum data points
                continue
                
            # Method 1: IQR Method
            Q1 = col_data.quantile(0.25)
            Q3 = col_data.quantile(0.75)
            IQR = Q3 - Q1
            lower_bound = Q1 - 1.5 * IQR
            upper_bound = Q3 + 1.5 * IQR
            iqr_outliers = col_data[(col_data < lower_bound) | (col_data > upper_bound)]
            
            # Method 2: Z-Score Method
            z_scores = np.abs(stats.zscore(col_data))
            zscore_outliers = col_data[z_scores > 3]
            
            # Method 3: Isolation Forest (for multivariate outliers if enough columns)
            iso_outliers = []
            if len(numeric_cols) >= 2:
                try:
                    iso_forest = IsolationForest(contamination=0.1, random_state=42)
                    outlier_pred = iso_forest.fit_predict(df[numeric_cols].fillna(df[numeric_cols].mean()))
                    iso_outliers = df.index[outlier_pred == -1].tolist()
                except:
                    pass
            
            outlier_stats = {
                'iqr_method': {
                    'outlier_count': len(iqr_outliers),
                    'outlier_percentage': len(iqr_outliers) / len(col_data) * 100,
                    'bounds': {'lower': lower_bound, 'upper': upper_bound},
                    'outlier_values': iqr_outliers.tolist()[:20]  # Limit to first 20
                },
                'zscore_method': {
                    'outlier_count': len(zscore_outliers),
                    'outlier_percentage': len(zscore_outliers) / len(col_data) * 100,
                    'outlier_values': zscore_outliers.tolist()[:20]
                },
                'statistics': {
                    'mean': col_data.mean(),
                    'std': col_data.std(),
                    'median': col_data.median(),
                    'min': col_data.min(),
                    'max': col_data.max()
                }
            }
            results[col] = convert_numpy_types(outlier_stats)
        
        # Add isolation forest results if available
        if iso_outliers:
            results['isolation_forest'] = {
                'outlier_indices': iso_outliers[:50],  # Limit to first 50
                'outlier_count': len(iso_outliers),
                'outlier_percentage': len(iso_outliers) / len(df) * 100
            }
        
        recommendations = generate_outlier_recommendations(results)
        
        return {
            'success': True,
            'results': results,
            'recommendations': recommendations
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error in outlier detection: {str(e)}'
        }

def perform_correlation_analysis(dataset):
    """
    Perform correlation analysis on numeric columns
    """
    try:
        from datasets.utils import get_table_data
        
        table_data = get_table_data(dataset, limit=10000)
        df = pd.DataFrame(table_data['data'], columns=table_data['columns'])
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        
        if len(numeric_cols) < 2:
            return {
                'success': False,
                'error': 'Need at least 2 numeric columns for correlation analysis'
            }
        
        # Calculate correlation matrix
        corr_matrix = df[numeric_cols].corr()
        
        # Find strong correlations (absolute value > 0.7)
        strong_correlations = []
        for i in range(len(corr_matrix.columns)):
            for j in range(i+1, len(corr_matrix.columns)):
                corr_value = corr_matrix.iloc[i, j]
                if abs(corr_value) > 0.7:
                    strong_correlations.append({
                        'column1': corr_matrix.columns[i],
                        'column2': corr_matrix.columns[j],
                        'correlation': float(corr_value),
                        'strength': 'Very Strong' if abs(corr_value) > 0.9 else 'Strong'
                    })
        
        # Find moderate correlations (0.3 < |r| < 0.7)
        moderate_correlations = []
        for i in range(len(corr_matrix.columns)):
            for j in range(i+1, len(corr_matrix.columns)):
                corr_value = corr_matrix.iloc[i, j]
                if 0.3 < abs(corr_value) <= 0.7:
                    moderate_correlations.append({
                        'column1': corr_matrix.columns[i],
                        'column2': corr_matrix.columns[j],
                        'correlation': float(corr_value),
                        'strength': 'Moderate'
                    })
        
        results = {
            'correlation_matrix': convert_numpy_types(corr_matrix.to_dict()),
            'strong_correlations': convert_numpy_types(strong_correlations),
            'moderate_correlations': convert_numpy_types(moderate_correlations[:20]),  # Limit to top 20
            'summary': {
                'total_pairs': len(numeric_cols) * (len(numeric_cols) - 1) // 2,
                'strong_correlations_count': len(strong_correlations),
                'moderate_correlations_count': len(moderate_correlations)
            }
        }
        
        recommendations = generate_correlation_recommendations(results)
        results['recommendations'] = recommendations
        
        return {
            'success': True,
            'results': results
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error in correlation analysis: {str(e)}'
        }

def generate_descriptive_recommendations(results, df):
    """Generate recommendations based on descriptive analysis"""
    recommendations = []
    
    # Check for missing data
    missing_pct = results['missing_data_analysis']['missing_percentage']
    for col, pct in missing_pct.items():
        if pct > 20:
            recommendations.append({
                'type': 'data_quality',
                'priority': 'high' if pct > 50 else 'medium',
                'title': f'High missing data in {col}',
                'description': f'Column {col} has {pct:.1f}% missing values. Consider imputation or removal.',
                'action_items': ['Investigate reasons for missing data', 'Consider data imputation strategies', 'Evaluate column importance']
            })
    
    # Check for high cardinality categorical variables
    cat_analysis = results.get('categorical_analysis', {})
    for col, info in cat_analysis.items():
        unique_ratio = info['unique_values'] / results['dataset_info']['total_rows']
        if unique_ratio > 0.7:
            recommendations.append({
                'type': 'feature_engineering',
                'priority': 'medium',
                'title': f'High cardinality in {col}',
                'description': f'Column {col} has very high cardinality. Consider grouping rare categories.',
                'action_items': ['Group rare categories', 'Consider target encoding', 'Evaluate feature importance']
            })
    
    # Check for skewed distributions
    numeric_analysis = results.get('numeric_analysis', {}).get('column_details', {})
    for col, stats in numeric_analysis.items():
        if abs(stats['skewness']) > 2:
            recommendations.append({
                'type': 'data_transformation',
                'priority': 'medium',
                'title': f'Highly skewed distribution in {col}',
                'description': f'Column {col} is highly skewed. Consider data transformation.',
                'action_items': ['Apply log transformation', 'Consider Box-Cox transformation', 'Use robust scaling']
            })
    
    return recommendations

def _load_dataset_dataframe(dataset, limit=100000):
    try:
        from datasets.utils import get_table_data
        td = get_table_data(dataset, limit=limit)
        return pd.DataFrame(td['data'], columns=td['columns'])
    except Exception:
        return pd.DataFrame()

def generate_cleaning_plan(dataset):
    """Generate an intelligent cleaning plan using AI analysis and data quality assessment"""
    try:
        df = _load_dataset_dataframe(dataset)
        if df.empty:
            return {'success': True, 'plan': {'steps': [], 'summary': {}, 'quality_assessment': {}}}
        
        # Perform comprehensive data quality assessment
        quality_assessment = _assess_data_quality(df)
        
        # Generate AI-powered cleaning recommendations
        ai_recommendations = _get_ai_cleaning_recommendations(df, quality_assessment)
        
        # Generate rule-based cleaning steps
        rule_based_steps = _generate_rule_based_cleaning_steps(df, quality_assessment)
        
        # Combine and prioritize cleaning steps
        all_steps = ai_recommendations + rule_based_steps
        prioritized_steps = _prioritize_cleaning_steps(all_steps, quality_assessment)
        
        plan = {
            'steps': prioritized_steps,
            'summary': {
                'rows': int(len(df)),
                'columns': int(len(df.columns)),
                'missing_values': int(df.isnull().sum().sum()),
                'duplicate_rows': int(df.duplicated().sum()),
                'data_types': df.dtypes.value_counts().to_dict()
            },
            'quality_assessment': quality_assessment,
            'estimated_improvement': _estimate_cleaning_impact(df, prioritized_steps)
        }
        
        return {'success': True, 'plan': plan}
    except Exception as e:
        logger.error(f"Error generating cleaning plan: {e}")
        return {'success': False, 'error': str(e)}


def _assess_data_quality(df):
    """Comprehensive data quality assessment"""
    assessment = {
        'overall_score': 0,
        'issues': [],
        'column_quality': {},
        'recommendations': []
    }
    
    total_cells = len(df) * len(df.columns)
    missing_cells = df.isnull().sum().sum()
    missing_percentage = (missing_cells / total_cells * 100) if total_cells > 0 else 0
    
    # Overall quality metrics
    duplicate_rows = df.duplicated().sum()
    duplicate_percentage = (duplicate_rows / len(df) * 100) if len(df) > 0 else 0
    
    # Calculate overall score (0-100)
    score = 100
    score -= min(missing_percentage * 2, 40)  # Penalize missing values
    score -= min(duplicate_percentage * 1.5, 30)  # Penalize duplicates
    
    assessment['overall_score'] = max(0, round(score, 1))
    assessment['missing_percentage'] = round(missing_percentage, 2)
    assessment['duplicate_percentage'] = round(duplicate_percentage, 2)
    
    # Column-level assessment
    for col in df.columns:
        col_assessment = _assess_column_quality(df[col], col)
        assessment['column_quality'][col] = col_assessment
        
        # Add issues based on column assessment
        if col_assessment['missing_percentage'] > 10:
            assessment['issues'].append({
                'type': 'high_missing_values',
                'column': col,
                'severity': 'high' if col_assessment['missing_percentage'] > 30 else 'medium',
                'description': f"Column '{col}' has {col_assessment['missing_percentage']:.1f}% missing values"
            })
        
        if col_assessment.get('has_outliers'):
            assessment['issues'].append({
                'type': 'outliers_detected',
                'column': col,
                'severity': 'medium',
                'description': f"Column '{col}' contains potential outliers"
            })
        
        if col_assessment.get('inconsistent_format'):
            assessment['issues'].append({
                'type': 'inconsistent_format',
                'column': col,
                'severity': 'medium',
                'description': f"Column '{col}' has inconsistent data formats"
            })
    
    # Global issues
    if duplicate_rows > 0:
        assessment['issues'].append({
            'type': 'duplicate_rows',
            'severity': 'high' if duplicate_percentage > 5 else 'medium',
            'description': f"Dataset contains {duplicate_rows} duplicate rows ({duplicate_percentage:.1f}%)"
        })
    
    return assessment


def _assess_column_quality(series, col_name):
    """Assess quality of individual column"""
    assessment = {
        'data_type': str(series.dtype),
        'missing_count': int(series.isnull().sum()),
        'missing_percentage': round((series.isnull().sum() / len(series) * 100), 2),
        'unique_values': int(series.nunique()),
        'unique_percentage': round((series.nunique() / len(series) * 100), 2)
    }
    
    # Type-specific assessments
    if pd.api.types.is_numeric_dtype(series):
        non_null_series = series.dropna()
        if len(non_null_series) > 0:
            q1 = non_null_series.quantile(0.25)
            q3 = non_null_series.quantile(0.75)
            iqr = q3 - q1
            lower_bound = q1 - 1.5 * iqr
            upper_bound = q3 + 1.5 * iqr
            outliers = non_null_series[(non_null_series < lower_bound) | (non_null_series > upper_bound)]
            
            assessment.update({
                'min_value': float(non_null_series.min()),
                'max_value': float(non_null_series.max()),
                'mean_value': float(non_null_series.mean()),
                'std_value': float(non_null_series.std()),
                'outlier_count': len(outliers),
                'has_outliers': len(outliers) > 0
            })
    
    elif pd.api.types.is_string_dtype(series) or series.dtype == 'object':
        non_null_series = series.dropna().astype(str)
        if len(non_null_series) > 0:
            # Check for inconsistent formats
            lengths = non_null_series.str.len()
            length_variation = lengths.std() / lengths.mean() if lengths.mean() > 0 else 0
            
            assessment.update({
                'avg_length': round(lengths.mean(), 1),
                'min_length': int(lengths.min()),
                'max_length': int(lengths.max()),
                'inconsistent_format': length_variation > 0.5,
                'has_special_chars': bool(non_null_series.str.contains(r'[^\w\s]', regex=True).any()),
                'has_html_tags': bool(non_null_series.str.contains(r'<[^>]+>', regex=True).any())
            })
    
    return assessment


def _get_ai_cleaning_recommendations(df, quality_assessment):
    """Get AI-powered cleaning recommendations using Gemini"""
    try:
        from django.conf import settings
        
        if not hasattr(settings, 'GEMINI_API_KEY') or not settings.GEMINI_API_KEY:
            logger.warning("Gemini API not configured, skipping AI recommendations")
            return []
        
        # Prepare data summary for AI analysis
        data_summary = {
            'shape': df.shape,
            'columns': list(df.columns),
            'dtypes': df.dtypes.astype(str).to_dict(),
            'missing_summary': df.isnull().sum().to_dict(),
            'sample_data': df.head(3).to_dict('records') if len(df) > 0 else []
        }
        
        # Create AI prompt
        prompt = f"""
Analyze this dataset and provide intelligent data cleaning recommendations:

Dataset Summary:
- Shape: {data_summary['shape']} (rows, columns)
- Columns: {', '.join(data_summary['columns'])}
- Data Types: {data_summary['dtypes']}
- Missing Values: {data_summary['missing_summary']}

Quality Issues Found:
{chr(10).join([f"- {issue['description']}" for issue in quality_assessment['issues']])}

Sample Data:
{data_summary['sample_data']}

Please provide specific, actionable cleaning recommendations in this JSON format:
[
  {{
    "action": "action_name",
    "column": "column_name",
    "description": "Human-readable description",
    "reasoning": "Why this action is recommended",
    "priority": "high|medium|low",
    "parameters": {{"key": "value"}}
  }}
]

Focus on:
1. Handling missing values intelligently based on data patterns
2. Detecting and handling outliers appropriately
3. Standardizing data formats
4. Removing or fixing inconsistencies
5. Optimizing data types

Provide only the JSON array, no additional text.
"""
        
        ai_service = GeminiAIService()
        result = ai_service.analyze_text(prompt)
        
        if result.get('success'):
            try:
                import json
                import re
                
                # Extract JSON from AI response
                response_text = result.get('analysis', '')
                json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
                
                if json_match:
                    ai_recommendations = json.loads(json_match.group())
                    
                    # Validate and format recommendations
                    formatted_recommendations = []
                    for rec in ai_recommendations:
                        if isinstance(rec, dict) and 'action' in rec:
                            formatted_rec = {
                                'action': rec.get('action', ''),
                                'column': rec.get('column', ''),
                                'description': rec.get('description', ''),
                                'reasoning': rec.get('reasoning', ''),
                                'priority': rec.get('priority', 'medium'),
                                'source': 'ai',
                                'parameters': rec.get('parameters', {})
                            }
                            formatted_recommendations.append(formatted_rec)
                    
                    logger.info(f"Generated {len(formatted_recommendations)} AI cleaning recommendations")
                    return formatted_recommendations
                
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse AI recommendations: {e}")
        
    except Exception as e:
        logger.error(f"Error getting AI recommendations: {e}")
    
    return []


def _generate_rule_based_cleaning_steps(df, quality_assessment):
    """Generate rule-based cleaning steps based on data analysis"""
    steps = []
    
    for col in df.columns:
        col_quality = quality_assessment['column_quality'].get(col, {})
        
        # Handle missing values
        if col_quality.get('missing_percentage', 0) > 0:
            if pd.api.types.is_numeric_dtype(df[col]):
                strategy = 'median' if col_quality.get('has_outliers') else 'mean'
                steps.append({
                    'action': 'fill_missing_numeric',
                    'column': col,
                    'description': f"Fill missing values in '{col}' with {strategy}",
                    'reasoning': f"Numeric column with {col_quality['missing_percentage']:.1f}% missing values",
                    'priority': 'high' if col_quality['missing_percentage'] > 20 else 'medium',
                    'source': 'rule_based',
                    'parameters': {'strategy': strategy}
                })
            
            elif pd.api.types.is_string_dtype(df[col]) or df[col].dtype == 'object':
                mode_value = df[col].mode().iloc[0] if len(df[col].mode()) > 0 else 'Unknown'
                steps.append({
                    'action': 'fill_missing_text',
                    'column': col,
                    'description': f"Fill missing values in '{col}' with most common value",
                    'reasoning': f"Text column with {col_quality['missing_percentage']:.1f}% missing values",
                    'priority': 'high' if col_quality['missing_percentage'] > 20 else 'medium',
                    'source': 'rule_based',
                    'parameters': {'value': str(mode_value)}
                })
        
        # Handle outliers in numeric columns
        if col_quality.get('has_outliers') and pd.api.types.is_numeric_dtype(df[col]):
            steps.append({
                'action': 'handle_outliers',
                'column': col,
                'description': f"Handle outliers in '{col}' using IQR method",
                'reasoning': f"Detected {col_quality.get('outlier_count', 0)} outliers",
                'priority': 'medium',
                'source': 'rule_based',
                'parameters': {'method': 'iqr_clip'}
            })
        
        # Clean text columns
        if col_quality.get('has_html_tags') or col_quality.get('has_special_chars'):
            steps.append({
                'action': 'clean_text',
                'column': col,
                'description': f"Clean and standardize text in '{col}'",
                'reasoning': "Contains HTML tags or special characters",
                'priority': 'medium',
                'source': 'rule_based',
                'parameters': {'remove_html': True, 'normalize_whitespace': True}
            })
    
    # Handle duplicate rows
    if quality_assessment.get('duplicate_percentage', 0) > 0:
        steps.append({
            'action': 'remove_duplicates',
            'column': '',
            'description': "Remove duplicate rows",
            'reasoning': f"Found {quality_assessment['duplicate_percentage']:.1f}% duplicate rows",
            'priority': 'high',
            'source': 'rule_based',
            'parameters': {'keep': 'first'}
        })
    
    return steps


def _prioritize_cleaning_steps(steps, quality_assessment):
    """Prioritize cleaning steps based on impact and importance"""
    priority_order = {'high': 3, 'medium': 2, 'low': 1}
    
    # Sort by priority, then by source (AI first)
    sorted_steps = sorted(steps, key=lambda x: (
        priority_order.get(x.get('priority', 'medium'), 2),
        0 if x.get('source') == 'ai' else 1
    ), reverse=True)
    
    return sorted_steps


def _estimate_cleaning_impact(df, steps):
    """Estimate the impact of cleaning operations"""
    impact = {
        'missing_values_fixed': 0,
        'outliers_handled': 0,
        'duplicates_removed': 0,
        'text_cleaned': 0,
        'estimated_quality_improvement': 0
    }
    
    for step in steps:
        action = step.get('action', '')
        col = step.get('column', '')
        
        if action.startswith('fill_missing') and col in df.columns:
            impact['missing_values_fixed'] += df[col].isnull().sum()
        
        elif action == 'handle_outliers' and col in df.columns:
            # Estimate outliers using IQR method
            if pd.api.types.is_numeric_dtype(df[col]):
                q1 = df[col].quantile(0.25)
                q3 = df[col].quantile(0.75)
                iqr = q3 - q1
                outliers = df[(df[col] < q1 - 1.5 * iqr) | (df[col] > q3 + 1.5 * iqr)]
                impact['outliers_handled'] += len(outliers)
        
        elif action == 'remove_duplicates':
            impact['duplicates_removed'] = df.duplicated().sum()
        
        elif action == 'clean_text' and col in df.columns:
            impact['text_cleaned'] += 1
    
    # Estimate overall quality improvement (0-100 scale)
    total_issues = (impact['missing_values_fixed'] + 
                   impact['outliers_handled'] + 
                   impact['duplicates_removed'])
    
    if len(df) > 0:
        improvement_percentage = min((total_issues / len(df)) * 50, 30)  # Cap at 30%
        impact['estimated_quality_improvement'] = round(improvement_percentage, 1)
    
    return impact

def apply_cleaning(dataset, plan):
    """Apply cleaning operations to dataset with comprehensive error handling"""
    try:
        from datasets.utils import update_dataset_with_dataframe
        df = _load_dataset_dataframe(dataset)
        if df.empty:
            return {'success': False, 'error': 'No data to clean'}
        
        before_rows = int(len(df))
        before_quality = _assess_data_quality(df)
        applied_steps = []
        skipped_steps = []
        
        for step in plan.get('steps', []):
            try:
                action = step.get('action', '')
                col = step.get('column', '')
                parameters = step.get('parameters', {})
                
                if action == 'fill_missing_text':
                    if col in df.columns:
                        fill_value = parameters.get('value', step.get('value', 'Unknown'))
                        original_missing = df[col].isnull().sum()
                        df[col] = df[col].fillna(fill_value)
                        # Also handle empty strings
                        df[col] = df[col].replace('', fill_value)
                        applied_steps.append({
                            'action': action,
                            'column': col,
                            'values_filled': int(original_missing)
                        })
                
                elif action == 'fill_missing_numeric':
                    if col in df.columns:
                        strategy = parameters.get('strategy', 'median')
                        original_missing = df[col].isnull().sum()
                        
                        # Convert to numeric first
                        df[col] = pd.to_numeric(df[col], errors='coerce')
                        
                        if strategy == 'mean':
                            fill_value = df[col].mean()
                        elif strategy == 'median':
                            fill_value = df[col].median()
                        elif strategy == 'mode':
                            fill_value = df[col].mode().iloc[0] if len(df[col].mode()) > 0 else 0
                        else:
                            fill_value = parameters.get('value', 0)
                        
                        df[col] = df[col].fillna(fill_value)
                        applied_steps.append({
                            'action': action,
                            'column': col,
                            'strategy': strategy,
                            'fill_value': float(fill_value) if not pd.isna(fill_value) else 0,
                            'values_filled': int(original_missing)
                        })
                
                elif action == 'handle_outliers':
                    if col in df.columns and pd.api.types.is_numeric_dtype(df[col]):
                        method = parameters.get('method', 'iqr_clip')
                        
                        if method == 'iqr_clip':
                            q1 = df[col].quantile(0.25)
                            q3 = df[col].quantile(0.75)
                            iqr = q3 - q1
                            lower_bound = q1 - 1.5 * iqr
                            upper_bound = q3 + 1.5 * iqr
                            
                            outliers_before = ((df[col] < lower_bound) | (df[col] > upper_bound)).sum()
                            df[col] = df[col].clip(lower=lower_bound, upper=upper_bound)
                            
                            applied_steps.append({
                                'action': action,
                                'column': col,
                                'method': method,
                                'outliers_handled': int(outliers_before),
                                'bounds': [float(lower_bound), float(upper_bound)]
                            })
                        
                        elif method == 'remove':
                            q1 = df[col].quantile(0.25)
                            q3 = df[col].quantile(0.75)
                            iqr = q3 - q1
                            lower_bound = q1 - 1.5 * iqr
                            upper_bound = q3 + 1.5 * iqr
                            
                            outliers_mask = (df[col] < lower_bound) | (df[col] > upper_bound)
                            outliers_removed = outliers_mask.sum()
                            df = df[~outliers_mask]
                            
                            applied_steps.append({
                                'action': action,
                                'column': col,
                                'method': method,
                                'outliers_removed': int(outliers_removed)
                            })
                
                elif action == 'clean_text':
                    if col in df.columns:
                        original_series = df[col].copy()
                        
                        # Convert to string
                        df[col] = df[col].astype(str)
                        
                        if parameters.get('remove_html', True):
                            df[col] = df[col].str.replace(r'<[^<]+?>', ' ', regex=True)
                        
                        if parameters.get('normalize_whitespace', True):
                            df[col] = df[col].str.replace(r'[\r\n\t]+', ' ', regex=True)
                            df[col] = df[col].str.replace(r'\s+', ' ', regex=True)
                            df[col] = df[col].str.strip()
                        
                        if parameters.get('remove_special_chars', False):
                            df[col] = df[col].str.replace(r'[^\w\s]', '', regex=True)
                        
                        changes_made = (original_series != df[col]).sum()
                        applied_steps.append({
                            'action': action,
                            'column': col,
                            'rows_modified': int(changes_made)
                        })
                
                elif action == 'remove_duplicates':
                    subset_cols = parameters.get('subset', [])
                    keep = parameters.get('keep', 'first')
                    
                    if subset_cols:
                        subset_cols = [c for c in subset_cols if c in df.columns]
                    else:
                        subset_cols = None
                    
                    duplicates_before = df.duplicated(subset=subset_cols).sum()
                    df = df.drop_duplicates(subset=subset_cols, keep=keep)
                    
                    applied_steps.append({
                        'action': action,
                        'duplicates_removed': int(duplicates_before),
                        'subset': subset_cols
                    })
                
                elif action == 'convert_data_type':
                    if col in df.columns:
                        target_type = parameters.get('target_type', 'string')
                        
                        try:
                            if target_type == 'datetime':
                                df[col] = pd.to_datetime(df[col], errors='coerce')
                            elif target_type == 'numeric':
                                df[col] = pd.to_numeric(df[col], errors='coerce')
                            elif target_type == 'boolean':
                                df[col] = df[col].astype(str).str.lower().isin(['true', '1', 'yes', 'y', 't'])
                            elif target_type == 'string':
                                df[col] = df[col].astype(str)
                            
                            applied_steps.append({
                                'action': action,
                                'column': col,
                                'target_type': target_type
                            })
                        except Exception as type_error:
                            skipped_steps.append({
                                'action': action,
                                'column': col,
                                'reason': f'Type conversion failed: {str(type_error)}'
                            })
                
                elif action == 'standardize_values':
                    if col in df.columns:
                        mapping = parameters.get('mapping', {})
                        case_sensitive = parameters.get('case_sensitive', False)
                        
                        if not case_sensitive:
                            # Create case-insensitive mapping
                            df[col] = df[col].astype(str)
                            for old_val, new_val in mapping.items():
                                df[col] = df[col].str.replace(old_val, new_val, case=False, regex=False)
                        else:
                            df[col] = df[col].replace(mapping)
                        
                        applied_steps.append({
                            'action': action,
                            'column': col,
                            'mappings_applied': len(mapping)
                        })
                
                # Legacy actions for backward compatibility
                elif action in ['coerce_datetime', 'coerce_boolean', 'basic_text_clean', 
                              'clip_outliers', 'drop_duplicates', 'standardize_distinguished']:
                    _apply_legacy_action(df, action, step)
                    applied_steps.append({'action': action, 'column': col, 'legacy': True})
                
                else:
                    skipped_steps.append({
                        'action': action,
                        'column': col,
                        'reason': f'Unknown action: {action}'
                    })
            
            except Exception as step_error:
                logger.error(f"Error applying cleaning step {action}: {step_error}")
                skipped_steps.append({
                    'action': action,
                    'column': col,
                    'reason': str(step_error)
                })
        
        # Reset index after all operations
        df = df.reset_index(drop=True)
        
        # Update the dataset
        update_result = update_dataset_with_dataframe(dataset, df)
        if not update_result.get('success'):
            return update_result
        
        # Calculate quality improvement
        after_quality = _assess_data_quality(df)
        quality_improvement = after_quality['overall_score'] - before_quality['overall_score']
        
        return {
            'success': True,
            'rows_before': before_rows,
            'rows_after': int(len(df)),
            'applied_steps': applied_steps,
            'skipped_steps': skipped_steps,
            'quality_before': before_quality['overall_score'],
            'quality_after': after_quality['overall_score'],
            'quality_improvement': round(quality_improvement, 1)
        }
    
    except Exception as e:
        logger.error(f"Error applying cleaning plan: {e}")
        return {'success': False, 'error': str(e)}


def _apply_legacy_action(df, action, step):
    """Apply legacy cleaning actions for backward compatibility"""
    col = step.get('column', '')
    
    if action == 'coerce_datetime' and col in df.columns:
        df[col] = pd.to_datetime(df[col], errors='coerce')
    
    elif action == 'coerce_boolean' and col in df.columns:
        df[col] = df[col].astype(str).str.strip().str.lower()
        df[col] = df[col].isin(['true', '1', 'yes', 'y', 't'])
    
    elif action == 'basic_text_clean' and col in df.columns:
        s = df[col].fillna('').astype(str)
        s = s.str.replace('<[^<]+?>', ' ', regex=True)
        s = s.str.replace('[\r\n\t]+', ' ', regex=True)
        s = s.str.replace('\s+', ' ', regex=True).str.strip()
        df[col] = s
    
    elif action == 'clip_outliers' and col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            lower = step.get('lower')
            upper = step.get('upper')
            if lower is not None and upper is not None:
                df[col] = pd.to_numeric(df[col], errors='coerce').clip(lower=lower, upper=upper)
    
    elif action == 'drop_duplicates':
        subset = step.get('subset', [])
        subset = [c for c in subset if c in df.columns] if subset else None
        df.drop_duplicates(subset=subset, keep='first', inplace=True)
    
    elif action == 'standardize_distinguished' and col in df.columns:
        df[col] = df[col].fillna('').replace('', None)

def generate_outlier_recommendations(results):
    """Generate recommendations based on outlier analysis"""
    recommendations = []
    
    for col, outlier_info in results.items():
        if col == 'isolation_forest':
            continue
            
        iqr_pct = outlier_info['iqr_method']['outlier_percentage']
        zscore_pct = outlier_info['zscore_method']['outlier_percentage']
        
        if iqr_pct > 10:
            recommendations.append({
                'type': 'data_quality',
                'priority': 'high',
                'title': f'High outlier percentage in {col}',
                'description': f'Column {col} has {iqr_pct:.1f}% outliers using IQR method.',
                'action_items': ['Investigate outlier sources', 'Consider robust analysis methods', 'Evaluate data collection process']
            })
        elif iqr_pct > 5:
            recommendations.append({
                'type': 'analysis',
                'priority': 'medium',
                'title': f'Notable outliers in {col}',
                'description': f'Column {col} has {iqr_pct:.1f}% outliers. Review for data quality.',
                'action_items': ['Manual review of outlier values', 'Consider outlier treatment', 'Use robust statistical methods']
            })
    
    return recommendations

def generate_correlation_recommendations(results):
    """Generate recommendations based on correlation analysis"""
    recommendations = []
    
    strong_corr_count = results['summary']['strong_correlations_count']
    
    if strong_corr_count > 0:
        recommendations.append({
            'type': 'feature_engineering',
            'priority': 'high',
            'title': f'Found {strong_corr_count} strong correlations',
            'description': 'Strong correlations detected between variables. Consider feature selection.',
            'action_items': ['Remove redundant features', 'Apply PCA for dimensionality reduction', 'Use correlation-based feature selection']
        })
    
    # Check for potential multicollinearity
    very_strong = [corr for corr in results['strong_correlations'] if abs(corr['correlation']) > 0.95]
    if very_strong:
        recommendations.append({
            'type': 'data_quality',
            'priority': 'high',
            'title': 'Potential multicollinearity detected',
            'description': 'Very strong correlations (>0.95) found. This may cause issues in modeling.',
            'action_items': ['Remove one variable from highly correlated pairs', 'Check for duplicate or derived columns', 'Use regularization techniques']
        })
    
    return recommendations

def generate_insights(dataset):
    """
    Generate data insights from dataset analysis
    """
    try:
        from django.db import connection
        import json
        
        cursor = connection.cursor()
        
        # Get dataset schema
        table_name = dataset.get_table_name()
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns_info = cursor.fetchall()
        columns = [col[1] for col in columns_info]
        
        if not columns:
            return {
                'success': False,
                'error': 'No columns found in dataset'
            }
        
        # Get basic dataset statistics
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        row_count = cursor.fetchone()[0]
        
        if row_count == 0:
            return {
                'success': False,
                'error': 'No data found in dataset'
            }
        
        insights = []
        
        # Dataset size insight
        if row_count > 10000:
            insights.append({
                'type': 'trend',  # Use valid choice
                'title': 'Large Dataset Detected',
                'description': f'This dataset contains {row_count:,} rows, which is considered large. Consider using sampling techniques for faster analysis.',
                'confidence_score': 0.9,
                'statistical_evidence': {'row_count': row_count},
                'columns_involved': []
            })
        elif row_count < 100:
            insights.append({
                'type': 'trend',  # Use valid choice
                'title': 'Small Dataset Detected',
                'description': f'This dataset contains only {row_count} rows, which may limit statistical analysis reliability.',
                'confidence_score': 0.8,
                'statistical_evidence': {'row_count': row_count},
                'columns_involved': []
            })
        
        # Analyze each column for insights
        numeric_columns = []
        categorical_columns = []
        
        for col in columns:
            try:
                # Check for missing values
                cursor.execute(f"SELECT COUNT(*) FROM {table_name} WHERE {col} IS NULL")
                null_count = cursor.fetchone()[0]
                
                if null_count > 0:
                    null_percentage = (null_count / row_count) * 100
                    if null_percentage > 20:
                        insights.append({
                            'type': 'anomaly',  # Use valid choice
                            'title': f'High Missing Data in {col}',
                            'description': f'Column "{col}" has {null_percentage:.1f}% missing values ({null_count:,} out of {row_count:,} rows).',
                            'confidence_score': 0.9,
                            'statistical_evidence': {'column': col, 'null_count': null_count, 'null_percentage': null_percentage},
                            'columns_involved': [col]
                        })
                
                # Try to determine if column is numeric
                cursor.execute(f"""
                    SELECT {col} FROM {table_name} 
                    WHERE {col} IS NOT NULL 
                    LIMIT 10
                """)
                sample_values = [row[0] for row in cursor.fetchall()]
                
                if sample_values:
                    try:
                        # Test if numeric
                        numeric_values = [float(val) for val in sample_values]
                        numeric_columns.append(col)
                        
                        # Get basic statistics for numeric columns
                        cursor.execute(f"""
                            SELECT 
                                MIN(CAST({col} AS REAL)) as min_val,
                                MAX(CAST({col} AS REAL)) as max_val,
                                AVG(CAST({col} AS REAL)) as avg_val
                            FROM {table_name} 
                            WHERE {col} IS NOT NULL
                        """)
                        stats = cursor.fetchone()
                        
                        if stats and stats[0] is not None:
                            min_val, max_val, avg_val = stats
                            
                            # Check for potential outliers (very basic check)
                            range_val = max_val - min_val
                            if range_val > 0 and (max_val > avg_val + 3 * range_val or min_val < avg_val - 3 * range_val):
                                insights.append({
                                    'type': 'anomaly',  # Use valid choice
                                    'title': f'Potential Outliers in {col}',
                                    'description': f'Column "{col}" shows a wide range (min: {min_val:.2f}, max: {max_val:.2f}, avg: {avg_val:.2f}) which may indicate outliers.',
                                    'confidence_score': 0.7,
                                    'statistical_evidence': {'column': col, 'min': min_val, 'max': max_val, 'avg': avg_val},
                                    'columns_involved': [col]
                                })
                    
                    except (ValueError, TypeError):
                        categorical_columns.append(col)
                        
                        # Check for high cardinality in categorical columns
                        cursor.execute(f"""
                            SELECT COUNT(DISTINCT {col}) as distinct_count
                            FROM {table_name} 
                            WHERE {col} IS NOT NULL
                        """)
                        distinct_count = cursor.fetchone()[0]
                        
                        if distinct_count > row_count * 0.8:  # High cardinality
                            insights.append({
                                'type': 'distribution',  # Use valid choice
                                'title': f'High Cardinality in {col}',
                                'description': f'Column "{col}" has {distinct_count:,} unique values out of {row_count:,} rows, which may indicate unique identifiers or high variability.',
                                'confidence_score': 0.8,
                                'statistical_evidence': {'column': col, 'distinct_count': distinct_count, 'cardinality_ratio': distinct_count/row_count},
                                'columns_involved': [col]
                            })
            
            except Exception as col_error:
                # Skip columns that cause errors
                continue
        
        # Cross-column insights
        if len(numeric_columns) >= 2:
            insights.append({
                'type': 'correlation',  # Use valid choice
                'title': 'Multiple Numeric Columns Available',
                'description': f'Dataset contains {len(numeric_columns)} numeric columns ({', '.join(numeric_columns[:3])}{', ...' if len(numeric_columns) > 3 else ''}), suitable for correlation and regression analysis.',
                'confidence_score': 0.9,
                'statistical_evidence': {'numeric_columns': numeric_columns, 'count': len(numeric_columns)},
                'columns_involved': numeric_columns[:3]  # Limit to first 3
            })
        
        if len(categorical_columns) >= 2:
            insights.append({
                'type': 'pattern',  # Use valid choice
                'title': 'Multiple Categories for Segmentation',
                'description': f'Dataset contains {len(categorical_columns)} categorical columns, enabling customer/data segmentation analysis.',
                'confidence_score': 0.8,
                'statistical_evidence': {'categorical_columns': categorical_columns, 'count': len(categorical_columns)},
                'columns_involved': categorical_columns[:3]  # Limit to first 3
            })
        
        # Column count insights
        total_columns = len(columns)
        if total_columns > 20:
            insights.append({
                'type': 'distribution',  # Use valid choice
                'title': 'High Dimensional Dataset',
                'description': f'Dataset has {total_columns} columns, which may benefit from dimensionality reduction techniques.',
                'confidence_score': 0.7,
                'statistical_evidence': {'column_count': total_columns},
                'columns_involved': []
            })
        
        # General insights if no specific issues found
        if len(insights) == 0:
            insights.append({
                'type': 'pattern',  # Use valid choice
                'title': 'Clean Dataset Ready for Analysis',
                'description': f'Dataset appears to be well-structured with {row_count:,} rows and {total_columns} columns, ready for analysis.',
                'confidence_score': 0.8,
                'statistical_evidence': {'row_count': row_count, 'column_count': total_columns},
                'columns_involved': []
            })
        
        # Convert all insights to ensure no NumPy types
        insights = convert_numpy_types(insights)
        
        return {
            'success': True,
            'insights': insights
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error generating insights: {str(e)}'
        }

def perform_distribution_analysis(dataset):
    """
    Perform distribution analysis on dataset columns
    """
    try:
        from datasets.utils import get_table_data
        
        table_data = get_table_data(dataset, limit=10000)
        df = pd.DataFrame(table_data['data'], columns=table_data['columns'])
        
        if df.empty:
            return {
                'success': False,
                'error': 'No data available for distribution analysis'
            }
        
        numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
        categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
        
        results = {
            'dataset_summary': {
                'total_rows': len(df),
                'total_columns': len(df.columns),
                'numeric_columns': len(numeric_cols),
                'categorical_columns': len(categorical_cols)
            },
            'numeric_distributions': {},
            'categorical_distributions': {},
            'distribution_tests': {}
        }
        
        # Analyze numeric column distributions
        for col in numeric_cols:
            col_data = df[col].dropna()
            if len(col_data) < 5:  # Need minimum data points
                continue
            
            # Basic distribution statistics
            dist_stats = {
                'count': len(col_data),
                'mean': col_data.mean(),
                'std': col_data.std(),
                'min': col_data.min(),
                'max': col_data.max(),
                'median': col_data.median(),
                'q25': col_data.quantile(0.25),
                'q75': col_data.quantile(0.75),
                'skewness': stats.skew(col_data),
                'kurtosis': stats.kurtosis(col_data)
            }
            
            # Distribution shape assessment
            skew_val = abs(dist_stats['skewness'])
            if skew_val < 0.5:
                shape = 'approximately symmetric'
            elif skew_val < 1:
                shape = 'moderately skewed'
            else:
                shape = 'highly skewed'
            
            # Kurtosis interpretation
            kurt_val = dist_stats['kurtosis']
            if kurt_val < -1:
                tail_behavior = 'light-tailed (platykurtic)'
            elif kurt_val > 1:
                tail_behavior = 'heavy-tailed (leptokurtic)'
            else:
                tail_behavior = 'normal tails (mesokurtic)'
            
            # Normality assessment (simple)
            try:
                # Shapiro-Wilk test for small samples
                if len(col_data) <= 5000:
                    shapiro_stat, shapiro_p = stats.shapiro(col_data.sample(min(len(col_data), 5000)))
                    is_normal = shapiro_p > 0.05
                    normality_test = f'Shapiro-Wilk test p-value: {shapiro_p:.4f}'
                else:
                    # Use skewness and kurtosis for large samples
                    is_normal = (abs(dist_stats['skewness']) < 2) and (abs(dist_stats['kurtosis']) < 7)
                    normality_test = 'Based on skewness and kurtosis'
            except:
                is_normal = False
                normality_test = 'Could not determine normality'
            
            # Histogram bins for visualization
            hist_bins = min(50, max(10, int(np.sqrt(len(col_data)))))
            hist, bin_edges = np.histogram(col_data, bins=hist_bins)
            
            results['numeric_distributions'][col] = convert_numpy_types({
                'statistics': dist_stats,
                'shape_assessment': shape,
                'tail_behavior': tail_behavior,
                'is_approximately_normal': is_normal,
                'normality_test': normality_test,
                'histogram': {
                    'counts': hist.tolist(),
                    'bin_edges': bin_edges.tolist()
                }
            })
        
        # Analyze categorical column distributions
        for col in categorical_cols:
            col_data = df[col].dropna()
            if len(col_data) == 0:
                continue
            
            value_counts = col_data.value_counts()
            
            # Calculate distribution metrics
            total_count = len(col_data)
            unique_count = col_data.nunique()
            most_frequent = value_counts.index[0] if len(value_counts) > 0 else None
            most_frequent_count = value_counts.iloc[0] if len(value_counts) > 0 else 0
            
            # Assess distribution evenness
            entropy = stats.entropy(value_counts.values)
            max_entropy = np.log(unique_count) if unique_count > 1 else 1
            evenness = entropy / max_entropy if max_entropy > 0 else 0
            
            # Distribution type assessment
            if unique_count == 1:
                dist_type = 'constant'
            elif most_frequent_count / total_count > 0.8:
                dist_type = 'highly concentrated'
            elif evenness > 0.8:
                dist_type = 'evenly distributed'
            else:
                dist_type = 'moderately distributed'
            
            results['categorical_distributions'][col] = convert_numpy_types({
                'total_count': total_count,
                'unique_values': unique_count,
                'most_frequent_value': str(most_frequent),
                'most_frequent_count': most_frequent_count,
                'most_frequent_percentage': (most_frequent_count / total_count) * 100,
                'distribution_type': dist_type,
                'evenness_score': evenness,
                'entropy': entropy,
                'value_counts': value_counts.head(10).to_dict()  # Top 10 values
            })
        
        # Overall distribution tests and insights
        distribution_insights = []
        
        # Check for highly skewed numeric columns
        highly_skewed = [col for col, dist in results['numeric_distributions'].items() 
                        if abs(dist['statistics']['skewness']) > 2]
        if highly_skewed:
            distribution_insights.append({
                'type': 'skewness',
                'title': f'Highly skewed distributions detected',
                'description': f'Columns {highly_skewed} show high skewness and may benefit from transformation.',
                'affected_columns': highly_skewed
            })
        
        # Check for non-normal distributions
        non_normal = [col for col, dist in results['numeric_distributions'].items() 
                     if not dist['is_approximately_normal']]
        if non_normal:
            distribution_insights.append({
                'type': 'normality',
                'title': f'Non-normal distributions found',
                'description': f'Columns {non_normal} do not follow normal distribution. Consider transformation or non-parametric methods.',
                'affected_columns': non_normal
            })
        
        # Check for highly concentrated categorical variables
        concentrated_cats = [col for col, dist in results['categorical_distributions'].items() 
                           if dist['distribution_type'] == 'highly concentrated']
        if concentrated_cats:
            distribution_insights.append({
                'type': 'concentration',
                'title': f'Highly concentrated categorical variables',
                'description': f'Columns {concentrated_cats} have very uneven distributions. Consider grouping rare categories.',
                'affected_columns': concentrated_cats
            })
        
        results['distribution_tests'] = {
            'insights': distribution_insights,
            'summary': {
                'normal_distributions': len([col for col, dist in results['numeric_distributions'].items() 
                                          if dist['is_approximately_normal']]),
                'skewed_distributions': len(highly_skewed),
                'concentrated_categoricals': len(concentrated_cats),
                'total_analyzed': len(numeric_cols) + len(categorical_cols)
            }
        }
        
        # Generate recommendations
        recommendations = generate_distribution_recommendations(results)
        results['recommendations'] = recommendations
        
        return {
            'success': True,
            'results': results
        }
        
    except Exception as e:
        return {
            'success': False,
            'error': f'Error in distribution analysis: {str(e)}'
        }

def generate_distribution_recommendations(results):
    """Generate recommendations based on distribution analysis"""
    recommendations = []
    
    # Recommendations based on numeric distributions
    for col, dist_info in results['numeric_distributions'].items():
        skewness = abs(dist_info['statistics']['skewness'])
        
        if skewness > 2:
            recommendations.append({
                'type': 'data_transformation',
                'priority': 'high',
                'title': f'Transform highly skewed column: {col}',
                'description': f'Column "{col}" is highly skewed (skewness: {skewness:.2f}). Consider log transformation or Box-Cox transformation.',
                'action_items': [
                    'Apply log transformation if values are positive',
                    'Consider Box-Cox or Yeo-Johnson transformation',
                    'Use robust statistical methods that handle skewness'
                ]
            })
        
        if not dist_info['is_approximately_normal']:
            recommendations.append({
                'type': 'statistical_method',
                'priority': 'medium',
                'title': f'Use non-parametric methods for: {col}',
                'description': f'Column "{col}" does not follow normal distribution. Consider non-parametric statistical methods.',
                'action_items': [
                    'Use non-parametric tests (Mann-Whitney, Kruskal-Wallis)',
                    'Consider rank-based correlations',
                    'Use bootstrapping for confidence intervals'
                ]
            })
    
    # Recommendations based on categorical distributions
    for col, dist_info in results['categorical_distributions'].items():
        if dist_info['distribution_type'] == 'highly concentrated':
            recommendations.append({
                'type': 'feature_engineering',
                'priority': 'medium',
                'title': f'Address imbalanced categories in: {col}',
                'description': f'Column "{col}" has highly concentrated values. Consider grouping or balancing techniques.',
                'action_items': [
                    'Group rare categories into "Other" category',
                    'Consider oversampling techniques if used for prediction',
                    'Use stratified sampling to maintain distribution'
                ]
            })
        
        if dist_info['unique_values'] > dist_info['total_count'] * 0.7:
            recommendations.append({
                'type': 'data_quality',
                'priority': 'high',
                'title': f'High cardinality in: {col}',
                'description': f'Column "{col}" has very high cardinality which may indicate data quality issues or need for grouping.',
                'action_items': [
                    'Check for data entry errors or inconsistencies',
                    'Consider creating broader categories',
                    'Use feature hashing if used in machine learning'
                ]
            })
    
    return recommendations
