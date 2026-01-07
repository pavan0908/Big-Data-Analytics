"""
Live data source integrations for the data analytics platform
"""
import os
import requests
import json
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import logging
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


class RedditDataSource:
    """Reddit data source integration using PRAW"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize Reddit data source with configuration"""
        self.config = config
        
        # Load environment variables with fallback
        from django.conf import settings
        
        self.client_id = getattr(settings, 'REDDIT_CLIENT_ID', os.getenv('REDDIT_CLIENT_ID'))
        self.client_secret = getattr(settings, 'REDDIT_CLIENT_SECRET', os.getenv('REDDIT_CLIENT_SECRET'))
        self.user_agent = getattr(settings, 'REDDIT_USER_AGENT', os.getenv('REDDIT_USER_AGENT', 'DataAnalyticsPlatform/1.0'))
        self.username = getattr(settings, 'REDDIT_USERNAME', os.getenv('REDDIT_USERNAME'))
        self.password = getattr(settings, 'REDDIT_PASSWORD', os.getenv('REDDIT_PASSWORD'))
        
        # Debug logging
        logger.info(f"Reddit credentials check - Client ID: {'✓' if self.client_id else '✗'}, Client Secret: {'✓' if self.client_secret else '✗'}")
        
        if not all([self.client_id, self.client_secret]):
            raise ValueError(f"Reddit API credentials not found. Please check your environment variables or Django settings. Found: client_id={bool(self.client_id)}, client_secret={bool(self.client_secret)}")
        
        # Username and password are optional for read-only access
        if not self.username or not self.password:
            logger.info("Reddit username/password not provided. Using read-only mode.")
            self.username = None
            self.password = None
    
    def fetch_data(self) -> Dict[str, Any]:
        """Fetch data from Reddit based on configuration"""
        try:
            import praw
            
            logger.info(f"Initializing Reddit client with client_id: {self.client_id[:10]}...")
            
            # Initialize Reddit client in read-only mode (more reliable)
            reddit = praw.Reddit(
                client_id=self.client_id,
                client_secret=self.client_secret,
                user_agent=self.user_agent
            )
            
            logger.info("Reddit client initialized in read-only mode")
            
            # Get configuration parameters
            subreddit_name = self.config.get('subreddit', 'all')
            search_query = self.config.get('search_query', '')
            sort_type = self.config.get('sort', 'hot')
            time_filter = self.config.get('time_filter', 'day')
            limit = min(self.config.get('limit', 100), 1000)  # Cap at 1000
            
            posts_data = []
            
            if search_query:
                # Search for posts
                subreddit = reddit.subreddit(subreddit_name)
                submissions = subreddit.search(
                    query=search_query,
                    sort=sort_type,
                    time_filter=time_filter,
                    limit=limit
                )
            else:
                # Get posts from subreddit
                subreddit = reddit.subreddit(subreddit_name)
                if sort_type == 'hot':
                    submissions = subreddit.hot(limit=limit)
                elif sort_type == 'new':
                    submissions = subreddit.new(limit=limit)
                elif sort_type == 'top':
                    submissions = subreddit.top(time_filter=time_filter, limit=limit)
                elif sort_type == 'rising':
                    submissions = subreddit.rising(limit=limit)
                else:
                    submissions = subreddit.hot(limit=limit)
            
            # Process submissions
            for submission in submissions:
                try:
                    post_data = {
                        'id': submission.id,
                        'title': submission.title,
                        'selftext': submission.selftext,
                        'score': submission.score,
                        'upvote_ratio': getattr(submission, 'upvote_ratio', 0),
                        'subreddit': submission.subreddit.display_name,
                        'author': str(submission.author) if submission.author else '[deleted]',
                        'url': submission.url,
                        'permalink': f"https://www.reddit.com{submission.permalink}",
                        'created_utc': datetime.fromtimestamp(submission.created_utc),
                        'num_comments': submission.num_comments,
                        'is_self': submission.is_self,
                        'domain': submission.domain,
                        'gilded': submission.gilded,
                        'distinguished': submission.distinguished or '',
                        'stickied': submission.stickied,
                        'over_18': submission.over_18,
                        'spoiler': submission.spoiler,
                        'locked': submission.locked,
                        'fetched_at': timezone.now()
                    }
                    posts_data.append(post_data)
                except Exception as e:
                    logger.error(f"Error processing Reddit post {submission.id}: {e}")
                    continue
            
            # Convert to DataFrame
            df = pd.DataFrame(posts_data)
            
            return {
                'success': True,
                'data': df,
                'row_count': len(df),
                'columns': list(df.columns) if not df.empty else [],
                'message': f'Successfully fetched {len(posts_data)} posts from r/{subreddit_name}'
            }
            
        except ImportError:
            return {
                'success': False,
                'error': 'PRAW library not installed. Please install with: pip install praw'
            }
        except Exception as e:
            logger.error(f"Error fetching Reddit data: {e}")
            return {
                'success': False,
                'error': f'Failed to fetch Reddit data: {str(e)}'
            }







class UserInputDataSource:
    """User input data source for manual data entry"""
    
    def __init__(self, config: Dict[str, Any]):
        """Initialize user input data source with configuration"""
        self.config = config
        self.fields = config.get('fields', [])
        
        if not self.fields:
            raise ValueError("Fields configuration is required for user input data source")
    
    def get_form_schema(self) -> Dict[str, Any]:
        """Get form schema for user input"""
        return {
            'fields': self.fields,
            'title': self.config.get('title', 'Data Entry Form'),
            'description': self.config.get('description', '')
        }
    
    def process_user_data(self, user_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Process user-submitted data"""
        try:
            # Validate data against schema
            validated_data = []
            
            for entry in user_data:
                validated_entry = {}
                for field in self.fields:
                    field_name = field['name']
                    field_type = field.get('type', 'text')
                    required = field.get('required', False)
                    
                    value = entry.get(field_name)
                    
                    # Check required fields
                    if required and (value is None or value == ''):
                        raise ValueError(f"Field '{field_name}' is required")
                    
                    # Type conversion
                    if value is not None and value != '':
                        if field_type == 'number':
                            try:
                                value = float(value)
                            except (ValueError, TypeError):
                                raise ValueError(f"Field '{field_name}' must be a number")
                        elif field_type == 'integer':
                            try:
                                value = int(value)
                            except (ValueError, TypeError):
                                raise ValueError(f"Field '{field_name}' must be an integer")
                        elif field_type == 'date':
                            try:
                                if isinstance(value, str):
                                    value = datetime.strptime(value, '%Y-%m-%d').date()
                            except ValueError:
                                raise ValueError(f"Field '{field_name}' must be a valid date (YYYY-MM-DD)")
                        elif field_type == 'datetime':
                            try:
                                if isinstance(value, str):
                                    value = datetime.strptime(value, '%Y-%m-%d %H:%M:%S')
                            except ValueError:
                                raise ValueError(f"Field '{field_name}' must be a valid datetime (YYYY-MM-DD HH:MM:SS)")
                    
                    validated_entry[field_name] = value
                
                # Add metadata
                validated_entry['created_at'] = timezone.now()
                validated_data.append(validated_entry)
            
            # Convert to DataFrame
            df = pd.DataFrame(validated_data)
            
            return {
                'success': True,
                'data': df,
                'row_count': len(df),
                'columns': list(df.columns) if not df.empty else [],
                'message': f'Successfully processed {len(validated_data)} user entries'
            }
            
        except Exception as e:
            logger.error(f"Error processing user input data: {e}")
            return {
                'success': False,
                'error': f'Failed to process user data: {str(e)}'
            }




def get_data_source(source_type: str, config: Dict[str, Any]):
    """Factory function to get appropriate data source"""
    if source_type == 'reddit':
        return RedditDataSource(config)
    elif source_type == 'user_input':
        return UserInputDataSource(config)
    else:
        raise ValueError(f"Unsupported data source type: {source_type}")


def sync_live_data_source(live_source):
    """Sync data from a live data source"""
    try:
        # Get the appropriate data source
        data_source = get_data_source(live_source.source_type, live_source.config)
        
        # Fetch data
        result = data_source.fetch_data()
        
        if result['success']:
            # Update dataset with new data
            from .utils import update_dataset_with_dataframe
            
            dataset = live_source.dataset
            df = result['data']
            
            # Update the dataset
            update_result = update_dataset_with_dataframe(dataset, df)
            
            if update_result['success']:
                # Update live source status
                live_source.status = 'active'
                live_source.last_sync = timezone.now()
                live_source.error_message = ''
                live_source.save()
                
                # Update dataset metadata
                dataset.row_count = result['row_count']
                dataset.column_count = len(result['columns'])
                dataset.last_refreshed = timezone.now()
                dataset.save()
                
                return {
                    'success': True,
                    'message': f'Successfully synced {result["row_count"]} records'
                }
            else:
                live_source.status = 'error'
                live_source.error_message = update_result['error']
                live_source.save()
                return update_result
        else:
            live_source.status = 'error'
            live_source.error_message = result['error']
            live_source.save()
            return result
            
    except Exception as e:
        logger.error(f"Error syncing live data source {live_source.id}: {e}")
        live_source.status = 'error'
        live_source.error_message = str(e)
        live_source.save()
        
        return {
            'success': False,
            'error': f'Sync failed: {str(e)}'
        }