import os
import requests
try:
    import tensorflow as tf
    TENSORFLOW_AVAILABLE = True
except ImportError:
    import tensorflow_mock as tf
    TENSORFLOW_AVAILABLE = False
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Global model variable
model = None

def download_model_from_github():
    """
    Download ML model from GitHub Releases
    Note: Original model URL is not available, using fallback
    """
    # Try multiple possible URLs
    model_urls = [
        "https://github.com/Nischal6932/No_Ollama/releases/download/v1.0/plant_disease_efficientnet.keras",
        "https://github.com/Nischal6932/Who_else/releases/download/v1.0/plant_disease_efficientnet.keras",
        # Add fallback URLs if available
    ]
    
    model_path = "plant_disease_efficientnet.keras"
    
    # Check if model already exists
    if os.path.exists(model_path):
        logger.info(f"Model already exists at {model_path}")
        return model_path
    
    # Try each URL
    for model_url in model_urls:
        try:
            logger.info(f"Attempting download from: {model_url}")
            response = requests.get(model_url, stream=True, timeout=30)
            response.raise_for_status()
            
            # Save model with progress indication
            with open(model_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            logger.info(f"Model downloaded successfully: {model_path}")
            return model_path
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed to download from {model_url}: {e}")
            continue
    
    logger.error("All model download attempts failed")
    return None

# Update the get_model() function to use this
def get_model():
    """
    Enhanced model loading with GitHub download
    """
    global model
    if model is None:
        try:
            if not TENSORFLOW_AVAILABLE:
                logger.warning("TensorFlow not available, model loading disabled")
                model = None
                return model
                
            # Try to download model if not present
            model_path = download_model_from_github()
            if not model_path:
                logger.warning("Model not available, using fallback mode")
                model = None
                return model
            
            # Load model with memory-efficient settings
            model = tf.keras.models.load_model(model_path, compile=False)
            logger.info("Model loaded successfully")
            
        except Exception as e:
            logger.error(f"Model loading failed: {e}")
            model = None
    
    return model
