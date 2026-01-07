from django.core.management.base import BaseCommand
from django.conf import settings
import os


class Command(BaseCommand):
    help = 'Test Reddit API connection'

    def handle(self, *args, **options):
        self.stdout.write('Testing Reddit API connection...')
        
        # Check credentials
        client_id = getattr(settings, 'REDDIT_CLIENT_ID', os.getenv('REDDIT_CLIENT_ID'))
        client_secret = getattr(settings, 'REDDIT_CLIENT_SECRET', os.getenv('REDDIT_CLIENT_SECRET'))
        username = getattr(settings, 'REDDIT_USERNAME', os.getenv('REDDIT_USERNAME'))
        password = getattr(settings, 'REDDIT_PASSWORD', os.getenv('REDDIT_PASSWORD'))
        user_agent = getattr(settings, 'REDDIT_USER_AGENT', os.getenv('REDDIT_USER_AGENT'))
        
        self.stdout.write(f'Client ID: {"✓" if client_id else "✗"} ({client_id[:10] if client_id else "None"}...)')
        self.stdout.write(f'Client Secret: {"✓" if client_secret else "✗"} ({client_secret[:10] if client_secret else "None"}...)')
        self.stdout.write(f'Username: {"✓" if username else "✗"} ({username if username else "None"})')
        self.stdout.write(f'Password: {"✓" if password else "✗"} ({"*" * len(password) if password else "None"})')
        self.stdout.write(f'User Agent: {"✓" if user_agent else "✗"} ({user_agent if user_agent else "None"})')
        
        if not all([client_id, client_secret]):
            self.stdout.write(self.style.ERROR('Missing required credentials!'))
            return
        
        try:
            from datasets.live_sources import RedditDataSource
            
            config = {
                'subreddit': 'test',
                'limit': 1,
                'sort': 'hot',
                'time_filter': 'day'
            }
            
            reddit_source = RedditDataSource(config)
            result = reddit_source.fetch_data()
            
            if result['success']:
                self.stdout.write(self.style.SUCCESS(f'✓ Reddit connection successful! Fetched {result["row_count"]} posts'))
                self.stdout.write(f'Columns: {", ".join(result["columns"])}')
            else:
                self.stdout.write(self.style.ERROR(f'✗ Reddit connection failed: {result["error"]}'))
                
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'✗ Error testing Reddit connection: {str(e)}'))