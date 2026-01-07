"""
Custom middleware for performance optimization and monitoring
"""
import time
import logging
from django.core.cache import cache
from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from django.conf import settings

logger = logging.getLogger(__name__)


class PerformanceMonitoringMiddleware(MiddlewareMixin):
    """Monitor request performance and log slow requests"""
    
    def process_request(self, request):
        request._start_time = time.time()
        
    def process_response(self, request, response):
        if hasattr(request, '_start_time'):
            duration = time.time() - request._start_time
            
            # Log slow requests (>2 seconds)
            if duration > 2.0:
                logger.warning(
                    f'Slow request: {request.method} {request.path} took {duration:.2f}s'
                )
            
            # Add performance header for debugging
            if settings.DEBUG:
                response['X-Response-Time'] = f'{duration:.3f}s'
        
        return response


class CacheOptimizationMiddleware(MiddlewareMixin):
    """Add caching headers for static content and API responses"""
    
    def process_response(self, request, response):
        # Cache static files for 1 hour
        if request.path.startswith('/static/'):
            response['Cache-Control'] = 'public, max-age=3600'
        
        # Cache API responses for 5 minutes if successful
        elif (request.path.startswith('/api/') and 
              response.status_code == 200 and
              request.method == 'GET'):
            response['Cache-Control'] = 'public, max-age=300'
        
        return response


class RateLimitMiddleware(MiddlewareMixin):
    """Basic rate limiting for API endpoints"""
    
    def process_request(self, request):
        # Only apply to API endpoints
        if not request.path.startswith('/api/') and not request.path.startswith('/analytics/'):
            return None
        
        # Get client IP
        client_ip = self.get_client_ip(request)
        
        # Create cache key
        cache_key = f'rate_limit:{client_ip}:{request.path}'
        
        # Get current request count
        request_count = cache.get(cache_key, 0)
        
        # Check if rate limit exceeded (100 requests per hour)
        if request_count >= 100:
            return JsonResponse({
                'error': 'Rate limit exceeded. Please try again later.'
            }, status=429)
        
        # Increment counter
        cache.set(cache_key, request_count + 1, 3600)  # 1 hour
        
        return None
    
    def get_client_ip(self, request):
        """Get client IP address"""
        x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
        if x_forwarded_for:
            ip = x_forwarded_for.split(',')[0]
        else:
            ip = request.META.get('REMOTE_ADDR')
        return ip


class DatabaseOptimizationMiddleware(MiddlewareMixin):
    """Monitor database queries and optimize"""
    
    def process_request(self, request):
        if settings.DEBUG:
            from django.db import connection
            request._queries_start = len(connection.queries)
    
    def process_response(self, request, response):
        if settings.DEBUG and hasattr(request, '_queries_start'):
            from django.db import connection
            total_queries = len(connection.queries) - request._queries_start
            
            # Log if too many queries
            if total_queries > 10:
                logger.warning(
                    f'High query count: {request.method} {request.path} '
                    f'executed {total_queries} queries'
                )
            
            # Add header for debugging
            response['X-DB-Queries'] = str(total_queries)
        
        return response


class CompressionMiddleware(MiddlewareMixin):
    """Add compression headers for better performance"""
    
    def process_response(self, request, response):
        # Add compression hint for large responses
        if (len(response.content) > 1024 and  # >1KB
            'gzip' in request.META.get('HTTP_ACCEPT_ENCODING', '') and
            not response.get('Content-Encoding')):
            response['Vary'] = 'Accept-Encoding'
        
        return response


class SecurityHeadersMiddleware(MiddlewareMixin):
    """Add security headers"""
    
    def process_response(self, request, response):
        # Security headers
        response['X-Content-Type-Options'] = 'nosniff'
        response['X-Frame-Options'] = 'DENY'
        response['X-XSS-Protection'] = '1; mode=block'
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        # CSP for analytics platform
        if not settings.DEBUG:
            response['Content-Security-Policy'] = (
                "default-src 'self'; "
                "script-src 'self' 'unsafe-inline' 'unsafe-eval' cdn.jsdelivr.net cdnjs.cloudflare.com cdn.plot.ly; "
                "style-src 'self' 'unsafe-inline' cdn.jsdelivr.net cdnjs.cloudflare.com; "
                "font-src 'self' cdnjs.cloudflare.com; "
                "img-src 'self' data: blob:; "
                "connect-src 'self';"
            )
        
        return response