"""
Test suite for core application functionality
"""
import pytest
from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from core.models import UserProfile, ActivityLog
from datasets.models import Dataset
from analytics.models import AnalysisResult, DataInsight, Recommendation


class CoreViewsTestCase(TestCase):
    """Test core application views"""
    
    def setUp(self):
        """Set up test data"""
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        self.profile = UserProfile.objects.create(
            user=self.user,
            bio='Test user bio',
            preferences={'theme': 'light'}
        )
    
    def test_home_view(self):
        """Test home page loads correctly"""
        response = self.client.get(reverse('core:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Data Analytics Platform')
    
    def test_login_view(self):
        """Test user login functionality"""
        response = self.client.post(reverse('core:login'), {
            'username': 'testuser',
            'password': 'testpass123'
        })
        self.assertEqual(response.status_code, 302)  # Redirect after successful login
    
    def test_register_view(self):
        """Test user registration"""
        response = self.client.post(reverse('core:register'), {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'newpass123!',
            'password2': 'newpass123!'
        })
        self.assertEqual(response.status_code, 302)  # Redirect after successful registration
        self.assertTrue(User.objects.filter(username='newuser').exists())
    
    def test_dashboard_requires_login(self):
        """Test dashboard requires authentication"""
        response = self.client.get(reverse('core:dashboard'))
        self.assertEqual(response.status_code, 302)  # Redirect to login
    
    def test_dashboard_authenticated(self):
        """Test dashboard loads for authenticated users"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Dashboard')
    
    def test_profile_view(self):
        """Test profile view"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:profile'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'testuser')
    
    def test_search_view(self):
        """Test search functionality"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:search'), {'q': 'test'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Search Results')
    
    def test_settings_view(self):
        """Test settings page"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:settings'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Settings')
    
    def test_settings_update(self):
        """Test settings update functionality"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(reverse('core:settings'), {
            'dashboard_layout': 'list',
            'theme': 'dark',
            'items_per_page': '25'
        })
        self.assertEqual(response.status_code, 302)  # Redirect after successful update
        
        # Check if preferences were updated
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.preferences['dashboard_layout'], 'list')
        self.assertEqual(self.profile.preferences['theme'], 'dark')


class UserProfileTestCase(TestCase):
    """Test UserProfile model functionality"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_profile_creation(self):
        """Test user profile is created automatically"""
        # Profile should be created by signal
        self.assertTrue(UserProfile.objects.filter(user=self.user).exists())
    
    def test_profile_str_method(self):
        """Test profile string representation"""
        profile = self.user.profile
        self.assertEqual(str(profile), f'Profile of {self.user.username}')
    
    def test_profile_preferences(self):
        """Test profile preferences functionality"""
        profile = self.user.profile
        profile.preferences = {'theme': 'dark', 'items_per_page': 25}
        profile.save()
        
        profile.refresh_from_db()
        self.assertEqual(profile.preferences['theme'], 'dark')
        self.assertEqual(profile.preferences['items_per_page'], 25)


class ActivityLogTestCase(TestCase):
    """Test activity logging functionality"""
    
    def setUp(self):
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_activity_log_creation(self):
        """Test activity log entry creation"""
        log_entry = ActivityLog.objects.create(
            user=self.user,
            action='test_action',
            description='Test action performed'
        )
        
        self.assertEqual(log_entry.user, self.user)
        self.assertEqual(log_entry.action, 'test_action')
        self.assertEqual(log_entry.description, 'Test action performed')
    
    def test_activity_log_str_method(self):
        """Test activity log string representation"""
        log_entry = ActivityLog.objects.create(
            user=self.user,
            action='test_action',
            description='Test action'
        )
        
        expected_str = f'{self.user.username} - test_action'
        self.assertEqual(str(log_entry), expected_str)


class SearchFunctionalityTestCase(TestCase):
    """Test search functionality"""
    
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test dataset
        self.dataset = Dataset.objects.create(
            name='Test Dataset',
            description='A test dataset for search',
            owner=self.user,
            file_path='/path/to/test.csv'
        )
        
        # Create test analysis result
        self.analysis = AnalysisResult.objects.create(
            user=self.user,
            dataset=self.dataset,
            name='Test Analysis',
            status='completed',
            results={'test': 'data'}
        )
    
    def test_search_suggestions_api(self):
        """Test search suggestions API endpoint"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:search_suggestions'), {'q': 'test'})
        
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('suggestions', data)
        
        # Should find our test dataset
        suggestions = data['suggestions']
        dataset_suggestions = [s for s in suggestions if s['type'] == 'dataset']
        self.assertTrue(len(dataset_suggestions) > 0)
    
    def test_search_empty_query(self):
        """Test search with empty query"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:search_suggestions'), {'q': ''})
        
        data = response.json()
        self.assertEqual(data['suggestions'], [])
    
    def test_search_no_results(self):
        """Test search with no matching results"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.get(reverse('core:search_suggestions'), {'q': 'nonexistent'})
        
        data = response.json()
        self.assertEqual(len(data['suggestions']), 0)


class DataExportTestCase(TestCase):
    """Test data export functionality"""
    
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
        
        # Create test data
        self.dataset = Dataset.objects.create(
            name='Test Dataset',
            description='Test dataset',
            owner=self.user,
            file_path='/path/to/test.csv'
        )
    
    def test_export_datasets_csv(self):
        """Test exporting datasets as CSV"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(reverse('core:export_data'), {
            'data_type': 'datasets',
            'export_type': 'csv'
        })
        
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv')
        self.assertIn('attachment', response['Content-Disposition'])
    
    def test_export_datasets_json(self):
        """Test exporting datasets as JSON"""
        self.client.login(username='testuser', password='testpass123')
        response = self.client.post(reverse('core:export_data'), {
            'data_type': 'datasets',
            'export_type': 'json'
        })
        
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'application/json')
        self.assertIn('attachment', response['Content-Disposition'])
    
    def test_export_requires_login(self):
        """Test export requires authentication"""
        response = self.client.post(reverse('core:export_data'), {
            'data_type': 'datasets',
            'export_type': 'csv'
        })
        
        self.assertEqual(response.status_code, 302)  # Redirect to login


class MiddlewareTestCase(TestCase):
    """Test custom middleware functionality"""
    
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_performance_headers_in_debug(self):
        """Test performance headers are added in debug mode"""
        with self.settings(DEBUG=True):
            self.client.login(username='testuser', password='testpass123')
            response = self.client.get(reverse('core:dashboard'))
            
            # Should have performance header in debug mode
            self.assertIn('X-Response-Time', response)
    
    def test_security_headers(self):
        """Test security headers are added"""
        response = self.client.get(reverse('core:home'))
        
        # Check for security headers
        self.assertIn('X-Content-Type-Options', response)
        self.assertIn('X-Frame-Options', response)
        self.assertIn('X-XSS-Protection', response)
        self.assertEqual(response['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response['X-Frame-Options'], 'DENY')


@pytest.mark.django_db
class IntegrationTestCase:
    """Integration tests for complete workflows"""
    
    def test_complete_user_journey(self):
        """Test complete user journey from registration to analysis"""
        client = Client()
        
        # 1. Register new user
        response = client.post('/register/', {
            'username': 'integrationuser',
            'email': 'integration@test.com',
            'password1': 'testpass123!',
            'password2': 'testpass123!'
        })
        assert response.status_code == 302
        
        # 2. Login
        response = client.post('/login/', {
            'username': 'integrationuser',
            'password': 'testpass123!'
        })
        assert response.status_code == 302
        
        # 3. Access dashboard
        response = client.get('/dashboard/')
        assert response.status_code == 200
        
        # 4. Access search
        response = client.get('/search/?q=test')
        assert response.status_code == 200
        
        # 5. Access settings
        response = client.get('/settings/')
        assert response.status_code == 200
        
        # 6. Update settings
        response = client.post('/settings/', {
            'dashboard_layout': 'grid',
            'theme': 'light'
        })
        assert response.status_code == 302


class PerformanceTestCase(TestCase):
    """Test performance-critical functionality"""
    
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user(
            username='testuser',
            email='test@example.com',
            password='testpass123'
        )
    
    def test_dashboard_performance(self):
        """Test dashboard loads within acceptable time"""
        import time
        
        # Create test data
        for i in range(10):
            Dataset.objects.create(
                name=f'Dataset {i}',
                description=f'Test dataset {i}',
                owner=self.user,
                file_path=f'/path/to/test{i}.csv'
            )
        
        self.client.login(username='testuser', password='testpass123')
        
        start_time = time.time()
        response = self.client.get(reverse('core:dashboard'))
        end_time = time.time()
        
        self.assertEqual(response.status_code, 200)
        self.assertLess(end_time - start_time, 2.0)  # Should load in under 2 seconds
    
    def test_search_performance(self):
        """Test search performance with large dataset"""
        # Create test data
        for i in range(50):
            Dataset.objects.create(
                name=f'Search Dataset {i}',
                description=f'Searchable dataset {i}',
                owner=self.user,
                file_path=f'/path/to/search{i}.csv'
            )
        
        self.client.login(username='testuser', password='testpass123')
        
        import time
        start_time = time.time()
        response = self.client.get(reverse('core:search_suggestions'), {'q': 'search'})
        end_time = time.time()
        
        self.assertEqual(response.status_code, 200)
        self.assertLess(end_time - start_time, 1.0)  # Should respond in under 1 second


if __name__ == '__main__':
    pytest.main([__file__])