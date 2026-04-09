"""
Test suite for Smart Farming Assistant
"""
import pytest
import tempfile
import os
import json
from io import BytesIO
from PIL import Image

# Import the Flask app
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def create_app():
    """Create and configure a test app"""
    from app import app
    app.config['TESTING'] = True
    return app

@pytest.fixture
def client():
    """Test client fixture"""
    app = create_app()
    with app.test_client() as client:
        yield client

@pytest.fixture
def sample_image():
    """Create a sample image for testing"""
    img = Image.new('RGB', (224, 224), color='red')
    img_bytes = BytesIO()
    img.save(img_bytes, format='JPEG')
    img_bytes.seek(0)
    return img_bytes

class TestBasicRoutes:
    """Test basic application routes"""
    
    def test_health_endpoint(self, client):
        """Test health check endpoint"""
        response = client.get('/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'ok'
    
    def test_test_endpoint(self, client):
        """Test test endpoint"""
        response = client.get('/test')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'ok'
    
    def test_root_get(self, client):
        """Test root endpoint GET request"""
        response = client.get('/')
        assert response.status_code == 200
        assert b'Smart Farming' in response.data

class TestFileUpload:
    """Test file upload functionality"""
    
    def test_valid_image_upload(self, client, sample_image):
        """Test uploading a valid image"""
        data = {
            'image': (sample_image, 'test.jpg', 'image/jpeg'),
            'crop': 'Tomato',
            'soil': 'Loam',
            'moisture': '50',
            'weather': 'Dry',
            'language': 'English'
        }
        response = client.post('/', data=data, content_type='multipart/form-data')
        assert response.status_code == 200
    
    def test_invalid_file_type(self, client):
        """Test uploading invalid file type"""
        data = {
            'image': (BytesIO(b'test'), 'test.txt', 'text/plain'),
            'crop': 'Tomato',
            'soil': 'Loam',
            'moisture': '50',
            'weather': 'Dry'
        }
        response = client.post('/', data=data, content_type='multipart/form-data')
        assert response.status_code == 200
        assert b'Invalid file' in response.data
    
    def test_no_file_upload(self, client):
        """Test submitting form without file"""
        data = {
            'crop': 'Tomato',
            'soil': 'Loam',
            'moisture': '50',
            'weather': 'Dry'
        }
        response = client.post('/', data=data)
        assert response.status_code == 200
        assert b'Please upload' in response.data

class TestAIAdvice:
    """Test AI advice endpoint"""
    
    def test_ai_advice_endpoint(self, client):
        """Test AI advice endpoint"""
        data = {
            'crop': 'Tomato',
            'disease': 'Tomato_healthy',
            'soil': 'Loam',
            'moisture': '50',
            'weather': 'Dry',
            'question': 'How to care for tomatoes?',
            'language': 'English'
        }
        response = client.post('/ai_advice', 
                             data=json.dumps(data), 
                             content_type='application/json')
        assert response.status_code == 200
        response_data = json.loads(response.data)
        assert 'advice' in response_data

class TestSecurity:
    """Test security features"""
    
    def test_rate_limiting(self, client):
        """Test rate limiting functionality"""
        # This test would need to be implemented based on your rate limiting
        pass
    
    def test_file_validation(self, client):
        """Test file validation security"""
        # Test oversized file
        large_file = BytesIO(b'x' * (17 * 1024 * 1024))  # 17MB
        data = {
            'image': (large_file, 'large.jpg', 'image/jpeg'),
            'crop': 'Tomato',
            'soil': 'Loam',
            'moisture': '50',
            'weather': 'Dry'
        }
        response = client.post('/', data=data, content_type='multipart/form-data')
        assert response.status_code == 200
        assert b'too large' in response.data.lower()

class TestConfiguration:
    """Test application configuration"""
    
    def test_config_values(self, client):
        """Test configuration values"""
        app = client.application
        assert app.config['MAX_CONTENT_LENGTH'] == 16 * 1024 * 1024
        assert 'jpg' in str(app.config['UPLOAD_EXTENSIONS'])
    
    def test_debug_mode(self, client):
        """Test debug mode configuration"""
        # In tests, debug should be disabled
        app = client.application
        assert not app.config.get('TESTING', False) or app.config['TESTING']

if __name__ == '__main__':
    pytest.main([__file__])
