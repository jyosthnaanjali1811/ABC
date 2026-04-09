import os
import boto3
import logging
from botocore.exceptions import NoCredentialsError, ClientError

logger = logging.getLogger(__name__)

def download_model_from_s3():
    """
    Download ML model from AWS S3
    """
    bucket_name = "your-model-bucket"
    model_key = "models/plant_disease_efficientnet.keras"
    model_path = "plant_disease_efficientnet.keras"
    
    # Check if model already exists
    if os.path.exists(model_path):
        logger.info(f"Model already exists at {model_path}")
        return model_path
    
    try:
        # Use IAM role in production or credentials in dev
        s3 = boto3.client('s3')
        
        logger.info(f"Downloading model from S3: {bucket_name}/{model_key}")
        s3.download_file(bucket_name, model_key, model_path)
        
        logger.info(f"Model downloaded successfully: {model_path}")
        return model_path
        
    except NoCredentialsError:
        logger.error("AWS credentials not found")
        return None
    except ClientError as e:
        logger.error(f"S3 download failed: {e}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return None
