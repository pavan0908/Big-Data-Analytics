"""
Gemini AI integration for data analytics insights
"""
import json
import requests
from django.conf import settings
from django.core.cache import cache
import logging

logger = logging.getLogger(__name__)


class GeminiAIService:
    """Service for interacting with Google Gemini AI"""
    
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.GEMINI_MODEL
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"
        
    def _make_request(self, prompt, temperature=0.7, max_tokens=1000):
        """Make a request to Gemini API"""
        if not self.api_key:
            raise ValueError("Gemini API key not configured")
            
        url = f"{self.base_url}/models/{self.model}:generateContent"
        
        headers = {
            'Content-Type': 'application/json',
        }
        
        data = {
            "contents": [{
                "parts": [{
                    "text": prompt
                }]
            }],
            "generationConfig": {
                "temperature": temperature,
                "topK": 40,
                "topP": 0.95,
                "maxOutputTokens": max_tokens,
                "stopSequences": []
            },
            "safetySettings": [
                {
                    "category": "HARM_CATEGORY_HARASSMENT",
                    "threshold": "BLOCK_MEDIUM_AND_ABOVE"
                },
                {
                    "category": "HARM_CATEGORY_HATE_SPEECH",
                    "threshold": "BLOCK_MEDIUM_AND_ABOVE"
                },
                {
                    "category": "HARM_CATEGORY_SEXUALLY_EXPLICIT",
                    "threshold": "BLOCK_MEDIUM_AND_ABOVE"
                },
                {
                    "category": "HARM_CATEGORY_DANGEROUS_CONTENT",
                    "threshold": "BLOCK_MEDIUM_AND_ABOVE"
                }
            ]
        }
        
        try:
            response = requests.post(
                f"{url}?key={self.api_key}",
                headers=headers,
                json=data,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            if 'candidates' in result and len(result['candidates']) > 0:
                return result['candidates'][0]['content']['parts'][0]['text']
            else:
                raise Exception("No response from Gemini AI")
                
        except requests.exceptions.RequestException as e:
            logger.error(f"Gemini API request error: {str(e)}")
            raise Exception(f"API request failed: {str(e)}")
        except Exception as e:
            logger.error(f"Gemini AI error: {str(e)}")
            raise Exception(f"AI processing error: {str(e)}")
    
    def analyze_dataset(self, dataset_info, sample_data=None):
        """Analyze a dataset and provide insights"""
        cache_key = f"gemini_dataset_analysis_{dataset_info.get('id', 'unknown')}"
        cached_result = cache.get(cache_key)
        
        if cached_result:
            return cached_result
        
        # Prepare dataset information
        dataset_desc = f"""
        Dataset Analysis Request:
        
        Dataset Name: {dataset_info.get('name', 'Unknown')}
        Description: {dataset_info.get('description', 'No description')}
        Rows: {dataset_info.get('row_count', 'Unknown')}
        Columns: {dataset_info.get('column_count', 'Unknown')}
        
        Column Information:
        """
        
        for col in dataset_info.get('columns', []):
            dataset_desc += f"- {col.get('name', 'Unknown')}: {col.get('data_type', 'Unknown')} type"
            if col.get('null_count', 0) > 0:
                dataset_desc += f" ({col['null_count']} nulls)"
            dataset_desc += "\n"
        
        if sample_data:
            dataset_desc += f"\nSample Data (first 5 rows):\n"
            for i, row in enumerate(sample_data[:5]):
                dataset_desc += f"Row {i+1}: {row}\n"
        
        prompt = f"""
        {dataset_desc}
        
        As a data analytics expert, please analyze this dataset and provide:
        
        1. **Data Quality Assessment**: Identify any data quality issues, missing values, or inconsistencies
        2. **Key Insights**: What are the most interesting patterns or characteristics of this data?
        3. **Recommended Analysis**: What types of analysis would be most valuable for this dataset?
        4. **Visualization Suggestions**: What charts or graphs would best represent this data?
        5. **Potential Business Value**: What business questions could this dataset help answer?
        
        Please format your response in JSON with these sections:
        {{
            "data_quality": {{
                "overall_score": "A-F grade",
                "issues": ["list of issues"],
                "recommendations": ["list of recommendations"]
            }},
            "key_insights": ["list of insights"],
            "recommended_analysis": ["list of analysis types"],
            "visualization_suggestions": [
                {{"type": "chart_type", "columns": ["col1", "col2"], "purpose": "description"}}
            ],
            "business_value": ["list of business applications"]
        }}
        
        Keep insights practical and actionable.
        """
        
        try:
            response = self._make_request(prompt, temperature=0.3, max_tokens=1500)
            
            # Try to extract JSON from the response
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end]
                result = json.loads(json_str)
            else:
                # Fallback to parsing the response manually
                result = self._parse_analysis_response(response)
            
            # Cache the result for 1 hour
            cache.set(cache_key, result, 3600)
            return result
            
        except json.JSONDecodeError:
            # Fallback to manual parsing
            result = self._parse_analysis_response(response)
            cache.set(cache_key, result, 3600)
            return result
        except Exception as e:
            logger.error(f"Dataset analysis error: {str(e)}")
            return self._get_fallback_analysis()
    
    def generate_insights(self, analysis_results):
        """Generate insights from analysis results"""
        cache_key = f"gemini_insights_{hash(str(analysis_results))}"
        cached_result = cache.get(cache_key)
        
        if cached_result:
            return cached_result
        
        prompt = f"""
        Based on the following data analysis results, generate actionable insights:
        
        Analysis Results:
        {json.dumps(analysis_results, indent=2)}
        
        Please provide:
        1. Top 3 most important findings
        2. Recommended actions based on the data
        3. Potential risks or concerns
        4. Opportunities for further analysis
        
        Format as JSON:
        {{
            "key_findings": ["finding 1", "finding 2", "finding 3"],
            "recommendations": ["action 1", "action 2", "action 3"],
            "risks": ["risk 1", "risk 2"],
            "opportunities": ["opportunity 1", "opportunity 2"]
        }}
        """
        
        try:
            response = self._make_request(prompt, temperature=0.4, max_tokens=800)
            
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end]
                result = json.loads(json_str)
            else:
                result = self._parse_insights_response(response)
            
            cache.set(cache_key, result, 1800)  # Cache for 30 minutes
            return result
            
        except Exception as e:
            logger.error(f"Insights generation error: {str(e)}")
            return self._get_fallback_insights()
    
    def explain_analysis_results(self, analysis_type, results):
        """Explain analysis results in plain language"""
        prompt = f"""
        Explain the following {analysis_type} analysis results in simple, non-technical language:
        
        Results:
        {json.dumps(results, indent=2)}
        
        Please provide:
        1. What does this analysis tell us?
        2. Why is this important?
        3. What should we do with this information?
        
        Keep the explanation clear and practical for business users.
        """
        
        try:
            response = self._make_request(prompt, temperature=0.5, max_tokens=600)
            return response.strip()
        except Exception as e:
            logger.error(f"Analysis explanation error: {str(e)}")
            return f"Analysis completed successfully. The {analysis_type} analysis has been performed on your data."
    
    def suggest_queries(self, dataset_info):
        """Suggest useful SQL queries for a dataset"""
        columns = [col.get('name') for col in dataset_info.get('columns', [])]
        
        prompt = f"""
        Given a dataset with these columns: {', '.join(columns)}
        Dataset name: {dataset_info.get('name')}
        
        Suggest 5 useful SQL queries that would provide valuable insights.
        Return as JSON array of objects with 'query' and 'description' fields.
        
        Format:
        {{
            "queries": [
                {{"query": "SELECT ...", "description": "What this query does"}},
                ...
            ]
        }}
        """
        
        try:
            response = self._make_request(prompt, temperature=0.6, max_tokens=800)
            
            json_start = response.find('{')
            json_end = response.rfind('}') + 1
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end]
                result = json.loads(json_str)
                return result.get('queries', [])
            else:
                return []
                
        except Exception as e:
            logger.error(f"Query suggestion error: {str(e)}")
            return []
    
    def _parse_analysis_response(self, response):
        """Fallback parser for analysis response"""
        return {
            "data_quality": {
                "overall_score": "B",
                "issues": ["Unable to analyze - parsing error"],
                "recommendations": ["Manual review recommended"]
            },
            "key_insights": [response[:200] + "..." if len(response) > 200 else response],
            "recommended_analysis": ["Descriptive statistics", "Data visualization"],
            "visualization_suggestions": [
                {"type": "bar", "columns": [], "purpose": "General overview"}
            ],
            "business_value": ["Data exploration and understanding"]
        }
    
    def _parse_insights_response(self, response):
        """Fallback parser for insights response"""
        return {
            "key_findings": [response[:150] + "..." if len(response) > 150 else response],
            "recommendations": ["Review the analysis results carefully"],
            "risks": ["Data quality should be verified"],
            "opportunities": ["Further analysis may reveal more insights"]
        }
    
    def _get_fallback_analysis(self):
        """Fallback analysis when AI is not available"""
        return {
            "data_quality": {
                "overall_score": "C",
                "issues": ["AI analysis unavailable"],
                "recommendations": ["Perform manual data quality checks"]
            },
            "key_insights": ["Dataset uploaded successfully"],
            "recommended_analysis": ["Descriptive statistics", "Basic visualization"],
            "visualization_suggestions": [
                {"type": "histogram", "columns": [], "purpose": "Data distribution"}
            ],
            "business_value": ["Data ready for exploration"]
        }
    
    def _get_fallback_insights(self):
        """Fallback insights when AI is not available"""
        return {
            "key_findings": ["Analysis completed successfully"],
            "recommendations": ["Review results and plan next steps"],
            "risks": ["Verify data quality and assumptions"],
            "opportunities": ["Consider additional analysis techniques"]
        }


# Global instance
gemini_service = GeminiAIService()