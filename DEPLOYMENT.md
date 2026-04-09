# 🚀 Deployment Guide

## Environment Setup

### 1. Environment Variables
Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
```

Required variables:
- `GROQ_API_KEY`: Your Groq API key
- `FLASK_DEBUG`: Set to `False` for production
- `ENVIRONMENT`: Set to `production`
- `PORT`: Application port (default: 10000)

### 2. Local Development

```bash
# Install dependencies
pip install -r requirements.txt

# Run the application
python app.py
```

### 3. Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up -d

# Or build manually
docker build -t smart-farming .
docker run -p 10000:10000 --env-file .env smart-farming
```

### 4. Production Deployment (Render/Heroku)

#### Render Deployment
1. Connect your GitHub repository
2. Set environment variables in Render dashboard
3. Add build command: `pip install -r requirements.txt`
4. Add start command: `gunicorn app:app`

#### Heroku Deployment
```bash
# Install Heroku CLI
heroku create your-app-name
heroku config:set GROQ_API_KEY=your_key
heroku config:set FLASK_DEBUG=False
git push heroku main
```

## Security Considerations

### File Upload Security
- Files validated for MIME type and size
- Filenames sanitized
- Rate limiting implemented

### API Security
- Environment-based configuration
- Debug endpoints disabled in production
- Error messages sanitized for users

### Dependencies
- Regular security updates recommended
- Use `pip-audit` to check for vulnerabilities

## Monitoring

### Health Checks
- `/health` endpoint for application status
- Comprehensive system checks
- Memory and disk space monitoring

### Logging
- Structured logging with appropriate levels
- Error tracking with stack traces (debug only)
- Performance timing for critical functions

## Scaling

### Horizontal Scaling
- Stateless application design
- Redis for caching and session storage
- Load balancer compatible

### Performance Optimization
- Model caching in memory
- Static file serving via CDN
- Response caching for repeated requests

## Troubleshooting

### Common Issues

1. **Model Loading Failed**
   - Check file permissions
   - Verify download URL is accessible
   - Monitor memory usage

2. **AI Service Unavailable**
   - Verify GROQ_API_KEY is set
   - Check API rate limits
   - Monitor service status

3. **File Upload Errors**
   - Check file size limits
   - Verify supported formats
   - Monitor disk space

### Log Analysis
```bash
# View application logs
tail -f smart_farming.log

# Filter error logs
grep "ERROR" smart_farming.log
```

## Backup and Recovery

### Data Backup
- Model files backed up to cloud storage
- Configuration version controlled
- Environment variables documented

### Disaster Recovery
- Automated deployment scripts
- Health monitoring and alerts
- Rollback procedures documented
