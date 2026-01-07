# Data Analytics Platform - Deployment Guide

## Overview
This guide covers deploying the Data Analytics Platform to production environments using Docker and various cloud platforms.

## Prerequisites
- Docker and Docker Compose installed
- Python 3.11+
- PostgreSQL 15+ (for production)
- Redis 7+ (for caching and task queuing)
- Nginx (for reverse proxy)

## Environment Variables

Create a `.env` file in the project root:

```bash
# Django Settings
DJANGO_SECRET_KEY=your-secret-key-here
DEBUG=0
ALLOWED_HOSTS=your-domain.com,www.your-domain.com

# Database Configuration
DB_NAME=data_analytics
DB_USER=analytics_user
DB_PASSWORD=your-secure-password
DB_HOST=localhost
DB_PORT=5432

# Redis Configuration
REDIS_URL=redis://localhost:6379

# Email Configuration (optional)
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
EMAIL_USE_TLS=1

# File Upload Settings
MAX_UPLOAD_SIZE=104857600  # 100MB

# Security Settings
SECURE_SSL_REDIRECT=1
SECURE_HSTS_SECONDS=31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS=1
SECURE_HSTS_PRELOAD=1
```

## Docker Deployment

### 1. Local Docker Development

```bash
# Clone the repository
git clone https://github.com/your-username/data-analytics-platform.git
cd data-analytics-platform

# Create environment file
cp .env.example .env
# Edit .env with your values

# Build and run with Docker Compose
docker-compose up --build

# Run migrations (first time only)
docker-compose exec web python manage.py migrate

# Create superuser (optional)
docker-compose exec web python manage.py createsuperuser

# Collect static files
docker-compose exec web python manage.py collectstatic --noinput
```

### 2. Production Docker Deployment

```bash
# Use production docker-compose file
docker-compose -f docker-compose.prod.yml up -d

# Check logs
docker-compose logs -f web
```

## Cloud Platform Deployment

### AWS Deployment with ECS

1. **Create ECR Repository**:
```bash
aws ecr create-repository --repository-name data-analytics-platform
```

2. **Build and Push Image**:
```bash
# Get login token
aws ecr get-login-password --region us-west-2 | docker login --username AWS --password-stdin <account-id>.dkr.ecr.us-west-2.amazonaws.com

# Build image
docker build -t data-analytics-platform .

# Tag image
docker tag data-analytics-platform:latest <account-id>.dkr.ecr.us-west-2.amazonaws.com/data-analytics-platform:latest

# Push image
docker push <account-id>.dkr.ecr.us-west-2.amazonaws.com/data-analytics-platform:latest
```

3. **Create ECS Task Definition** (`task-definition.json`):
```json
{
  "family": "data-analytics-platform",
  "networkMode": "awsvpc",
  "requiresCompatibilities": ["FARGATE"],
  "cpu": "1024",
  "memory": "2048",
  "executionRoleArn": "arn:aws:iam::account-id:role/ecsTaskExecutionRole",
  "containerDefinitions": [
    {
      "name": "web",
      "image": "account-id.dkr.ecr.us-west-2.amazonaws.com/data-analytics-platform:latest",
      "portMappings": [
        {
          "containerPort": 8000,
          "protocol": "tcp"
        }
      ],
      "environment": [
        {"name": "DEBUG", "value": "0"},
        {"name": "DB_HOST", "value": "your-rds-endpoint"},
        {"name": "DB_NAME", "value": "data_analytics"},
        {"name": "DB_USER", "value": "analytics_user"}
      ],
      "secrets": [
        {
          "name": "DJANGO_SECRET_KEY",
          "valueFrom": "arn:aws:secretsmanager:us-west-2:account-id:secret:django-secret-key"
        },
        {
          "name": "DB_PASSWORD",
          "valueFrom": "arn:aws:secretsmanager:us-west-2:account-id:secret:db-password"
        }
      ]
    }
  ]
}
```

### Google Cloud Platform Deployment

1. **Build and Deploy with Cloud Run**:
```bash
# Build with Cloud Build
gcloud builds submit --tag gcr.io/your-project/data-analytics-platform

# Deploy to Cloud Run
gcloud run deploy data-analytics-platform \
  --image gcr.io/your-project/data-analytics-platform \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated
```

2. **Set Environment Variables**:
```bash
gcloud run services update data-analytics-platform \
  --set-env-vars DEBUG=0,DB_HOST=your-cloud-sql-ip \
  --region us-central1
```

### Azure Deployment with Container Instances

```bash
# Create resource group
az group create --name DataAnalyticsRG --location eastus

# Create container registry
az acr create --resource-group DataAnalyticsRG --name dataanalyticsacr --sku Basic

# Build and push image
az acr build --registry dataanalyticsacr --image data-analytics-platform .

# Deploy container instance
az container create \
  --resource-group DataAnalyticsRG \
  --name data-analytics-platform \
  --image dataanalyticsacr.azurecr.io/data-analytics-platform:latest \
  --cpu 2 \
  --memory 4 \
  --ports 8000 \
  --environment-variables DEBUG=0
```

## Database Setup

### PostgreSQL Configuration

1. **Create Database and User**:
```sql
CREATE DATABASE data_analytics;
CREATE USER analytics_user WITH ENCRYPTED PASSWORD 'your-secure-password';
GRANT ALL PRIVILEGES ON DATABASE data_analytics TO analytics_user;
ALTER USER analytics_user CREATEDB;
```

2. **Run Migrations**:
```bash
python manage.py migrate
```

3. **Create Superuser**:
```bash
python manage.py createsuperuser
```

### Database Backups

Create a backup script (`backup.sh`):
```bash
#!/bin/bash
DATE=$(date +"%Y%m%d_%H%M%S")
BACKUP_FILE="backup_${DATE}.sql"

pg_dump -h $DB_HOST -U $DB_USER -d $DB_NAME > $BACKUP_FILE
gzip $BACKUP_FILE

# Upload to S3 (optional)
aws s3 cp ${BACKUP_FILE}.gz s3://your-backup-bucket/
```

## Performance Optimization

### 1. Database Optimization

```python
# settings.py
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME'),
        'USER': os.getenv('DB_USER'),
        'PASSWORD': os.getenv('DB_PASSWORD'),
        'HOST': os.getenv('DB_HOST'),
        'PORT': os.getenv('DB_PORT'),
        'OPTIONS': {
            'MAX_CONNS': 20,
            'conn_max_age': 600,
        }
    }
}
```

### 2. Caching Configuration

```python
# settings.py
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': os.getenv('REDIS_URL'),
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.DefaultClient',
        }
    }
}

# Cache middleware
MIDDLEWARE = [
    'django.middleware.cache.UpdateCacheMiddleware',
    # ... other middleware ...
    'django.middleware.cache.FetchFromCacheMiddleware',
]

CACHE_MIDDLEWARE_ALIAS = 'default'
CACHE_MIDDLEWARE_SECONDS = 600
CACHE_MIDDLEWARE_KEY_PREFIX = 'analytics'
```

### 3. Static Files Configuration

```python
# settings.py
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Or use AWS S3 for static files
DEFAULT_FILE_STORAGE = 'storages.backends.s3boto3.S3Boto3Storage'
STATICFILES_STORAGE = 'storages.backends.s3boto3.S3StaticStorage'

AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY')
AWS_STORAGE_BUCKET_NAME = 'your-static-files-bucket'
AWS_S3_REGION_NAME = 'us-west-2'
```

## Security Configuration

### 1. HTTPS and SSL

```nginx
# nginx.conf
server {
    listen 80;
    server_name your-domain.com www.your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com www.your-domain.com;

    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384;

    location / {
        proxy_pass http://web:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /static/ {
        alias /static/;
    }

    location /media/ {
        alias /media/;
    }
}
```

### 2. Security Headers

```python
# settings.py
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# CORS settings
CORS_ALLOWED_ORIGINS = [
    "https://your-domain.com",
    "https://www.your-domain.com",
]
```

## Monitoring and Logging

### 1. Application Monitoring

```python
# settings.py
import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration

sentry_sdk.init(
    dsn=os.getenv('SENTRY_DSN'),
    integrations=[DjangoIntegration()],
    traces_sample_rate=0.1,
    send_default_pii=True
)
```

### 2. Logging Configuration

```python
# settings.py
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.handlers.RotatingFileHandler',
            'filename': '/app/logs/django.log',
            'maxBytes': 10485760,  # 10MB
            'backupCount': 5,
        },
        'console': {
            'level': 'INFO',
            'class': 'logging.StreamHandler',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file', 'console'],
            'level': 'INFO',
            'propagate': True,
        },
        'core': {
            'handlers': ['file', 'console'],
            'level': 'DEBUG',
            'propagate': True,
        },
    },
}
```

### 3. Health Checks

Create `health_check.py`:
```python
from django.http import JsonResponse
from django.db import connection
from django.core.cache import cache

def health_check(request):
    status = {
        'status': 'healthy',
        'database': 'unknown',
        'cache': 'unknown'
    }
    
    # Check database
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        status['database'] = 'healthy'
    except Exception:
        status['database'] = 'unhealthy'
        status['status'] = 'unhealthy'
    
    # Check cache
    try:
        cache.set('health_check', 'ok', 30)
        if cache.get('health_check') == 'ok':
            status['cache'] = 'healthy'
    except Exception:
        status['cache'] = 'unhealthy'
        status['status'] = 'unhealthy'
    
    status_code = 200 if status['status'] == 'healthy' else 503
    return JsonResponse(status, status=status_code)
```

## Scaling and Load Balancing

### 1. Horizontal Scaling

```yaml
# docker-compose.prod.yml
version: '3.8'

services:
  web:
    build: .
    deploy:
      replicas: 3
      update_config:
        parallelism: 1
        delay: 10s
      restart_policy:
        condition: on-failure
    # ... other configuration
```

### 2. Load Balancer Configuration

```nginx
# nginx.conf
upstream web_servers {
    server web1:8000;
    server web2:8000;
    server web3:8000;
}

server {
    listen 80;
    
    location / {
        proxy_pass http://web_servers;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

## Backup and Disaster Recovery

### 1. Database Backups

```bash
# Automated backup script
#!/bin/bash
DATE=$(date +"%Y%m%d_%H%M%S")
BACKUP_DIR="/backups"
BACKUP_FILE="${BACKUP_DIR}/backup_${DATE}.sql"

# Create backup
pg_dump -h $DB_HOST -U $DB_USER -d $DB_NAME > $BACKUP_FILE

# Compress backup
gzip $BACKUP_FILE

# Upload to cloud storage
aws s3 cp ${BACKUP_FILE}.gz s3://your-backup-bucket/database/

# Keep only last 30 days of backups locally
find $BACKUP_DIR -name "*.gz" -mtime +30 -delete
```

### 2. Media Files Backup

```bash
# Sync media files to S3
aws s3 sync /app/media s3://your-media-bucket/media/ --delete
```

## Troubleshooting

### Common Issues

1. **Database Connection Errors**:
   - Check database credentials
   - Verify database server is running
   - Check firewall settings

2. **Static Files Not Loading**:
   - Run `python manage.py collectstatic`
   - Check STATIC_URL and STATIC_ROOT settings
   - Verify nginx configuration

3. **High Memory Usage**:
   - Enable query optimization
   - Implement caching
   - Use database connection pooling

### Monitoring Commands

```bash
# Check container logs
docker-compose logs -f web

# Monitor resource usage
docker stats

# Database connection check
docker-compose exec web python manage.py dbshell

# Cache status
docker-compose exec redis redis-cli info
```

## Maintenance

### Regular Tasks

1. **Database Maintenance**:
```sql
-- Run weekly
VACUUM ANALYZE;
REINDEX DATABASE data_analytics;
```

2. **Log Rotation**:
```bash
# Add to crontab
0 0 * * 0 /usr/sbin/logrotate /etc/logrotate.conf
```

3. **Security Updates**:
```bash
# Update dependencies monthly
pip-review --local --interactive
```

### Update Deployment

```bash
# Pull latest code
git pull origin main

# Rebuild containers
docker-compose build

# Update with zero downtime
docker-compose up -d --no-deps web

# Run migrations if needed
docker-compose exec web python manage.py migrate
```

This deployment guide provides comprehensive instructions for deploying the Data Analytics Platform in production environments with proper security, monitoring, and scalability considerations.