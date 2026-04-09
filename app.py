from flask import Flask, request, render_template, jsonify
try:
    import tensorflow as tf
    TENSORFLOW_AVAILABLE = True
except ImportError:
    import tensorflow_mock as tf
    TENSORFLOW_AVAILABLE = False
    print("Warning: TensorFlow not available, running in mock mode")
import numpy as np
from PIL import Image
from gtts import gTTS
import os
from deep_translator import GoogleTranslator
from gradcam import generate_gradcam
from cache_service import cache_service, cached
from error_handler import handle_errors, log_api_request, AIServiceError, ValidationError
from security import FileValidator, validate_upload_request, get_client_ip

# ---- Logging and dotenv setup ----
import logging
import time
from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

os.makedirs("static", exist_ok=True)

from groq import Groq

api_key = os.environ.get("GROQ_API_KEY")

if api_key:
    if not api_key or api_key == "your_groq_api_key_here":
        logger.error("GROQ_API_KEY not set or using placeholder")
        client = None
    else:
        try:
            client = Groq(api_key=api_key)
            logger.info(f"GROQ connected with API key: {api_key[:10]}...")
        except Exception as e:
            logger.error(f"GROQ connection failed: {e}")
            client = None
else:
    client = None
    logger.warning("GROQ disabled (no API key)")

def ask_llm(prompt):
    if client is None:
        # Extract crop type from prompt for crop-specific responses
        crop_type = "unknown"
        prompt_lower = prompt.lower()
        
        # More robust crop detection - check for crop mentions in the prompt
        if "pepper" in prompt_lower and "pepper crop" in prompt_lower:
            crop_type = "pepper"
        elif "potato" in prompt_lower and "potato crop" in prompt_lower:
            crop_type = "potato"
        elif "tomato" in prompt_lower and "tomato crop" in prompt_lower:
            crop_type = "tomato"
        elif "crop: pepper" in prompt_lower:
            crop_type = "pepper"
        elif "crop: potato" in prompt_lower:
            crop_type = "potato"
        elif "crop: tomato" in prompt_lower:
            crop_type = "tomato"
        
        print(f"🌱 Detected crop type: {crop_type}")
        print(f"🔍 Prompt contains: {prompt_lower[:200]}...")
        
        # Mock AI responses when Groq is not available
        if "disease" in prompt_lower or "treatment" in prompt_lower:
            if crop_type == "pepper":
                return "Dear Farmer, First, let us talk about the disease affecting your **pepper crop**: Bacterial spot. This disease causes small, water-soaked spots on pepper leaves and fruit that may have a yellow halo. The spots can merge and cause leaf drop. For treatment: Apply copper-based fungicides, remove affected plant parts, ensure good air circulation between plants, and use resistant pepper varieties in future plantings."
            elif crop_type == "potato":
                return "Dear Farmer, First, let us talk about the disease affecting your **potato crop**: Early blight. This disease causes dark brown spots with concentric rings on potato leaves, leading to reduced tuber production. For treatment: Apply appropriate fungicides, remove infected leaves, practice crop rotation, and ensure well-draining soil to prevent moisture buildup."
            elif crop_type == "tomato":
                return "Dear Farmer, First, let us talk about the disease affecting your **tomato crop**: Bacterial spot. This disease causes small, water-soaked spots on tomato leaves and fruit that may have a yellow halo. The spots can merge and cause leaf drop. For treatment: Apply copper-based sprays, remove affected plant parts, ensure proper spacing between plants for good air circulation."
            else:
                return f"Dear Farmer, Based on the analysis, your crop shows signs of a common plant disease. Please consult with local agricultural experts for specific treatment recommendations for your crop type. Ensure proper irrigation and remove affected leaves to prevent spread."
        elif "question" in prompt_lower or "how" in prompt_lower or "increase" in prompt_lower or "why" in prompt_lower:
            if crop_type == "pepper":
                return "For pepper crops: Diseases often occur due to high humidity, poor air circulation, and infected seeds. To increase pepper production: Use well-draining soil with pH 6.0-6.8, provide 6-8 hours of sunlight daily, apply balanced fertilizer every 3-4 weeks, water consistently but avoid waterlogging, and practice crop rotation."
            elif crop_type == "potato":
                return "For potato crops: Diseases often occur due to soil-borne pathogens, poor drainage, and infected seed potatoes. To increase potato production: Use certified disease-free seed potatoes, plant in loose acidic soil (pH 5.0-6.0), hill soil around plants as they grow, provide consistent moisture, and apply potassium-rich fertilizer."
            elif crop_type == "tomato":
                return "For tomato crops: Diseases often occur due to high humidity, temperature fluctuations, and poor air circulation. To increase tomato production: Provide 6-8 hours of direct sunlight, use rich organic soil with pH 6.2-6.8, water deeply but infrequently, apply calcium to prevent blossom end rot, and prune suckers for larger fruit."
            else:
                return "For optimal plant growth, diseases can occur due to various factors including poor sanitation, waterlogging, temperature fluctuations, and soil-borne pathogens. Ensure adequate sunlight, proper watering, and regular monitoring for pests and diseases."
        else:
            return "AI service is currently in mock mode. Please configure a valid Groq API key for full AI functionality."

    try:
        # Check cache first
        import hashlib
        cache_key = f"llm_response_{hashlib.md5(prompt.encode()).hexdigest()}"
        cached_response = cache_service.get(cache_key)
        if cached_response:
            logger.info("LLM cache hit")
            return cached_response

        # Using updated Groq supported model
        chat_completion = client.chat.completions.create(
            messages=[
                {"role": "user", "content": prompt}
            ],
            model="llama-3.1-8b-instant"
        )
        response = chat_completion.choices[0].message.content
        
        # Cache the response for 1 hour
        cache_service.set(cache_key, response, 3600)
        
        return response
    except Exception as e:
        logger.error(f"LLM error: {e}")
        return "AI service temporarily unavailable. Please try again later."


app = Flask(__name__)

# Security configuration
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'static'
app.config['UPLOAD_EXTENSIONS'] = ['.jpg', '.jpeg', '.png', '.webp']
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 31536000  # 1 year cache for static files

# Security headers
@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    if not app.debug:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

# Translations for multi-language support
translations = {
    "English": {
        "title": "Smart Farming Assistant",
        "upload": "Upload Leaf Image",
        "crop": "Select Crop",
        "soil": "Soil Type",
        "moisture": "Soil Moisture Level",
        "weather": "Current Weather",
        "question": "Ask AI about your crop (optional)",
        "button": "🔍 Analyze My Crop",
        "disease_desc": "Disease Description",
        "ai_guidance": "AI Disease Guidance",
        "ai_answer": "AI Answer to Your Question",
        "treatment": "Recommended Treatment",
        "soil_card": "Soil Compatibility",
        "irrigation": "Irrigation Advice",
        "weather_card": "Weather Analysis",
        "alternatives": "Alternative Possibilities"
        ,"crop_tomato": "Tomato",
        "crop_potato": "Potato",
        "crop_pepper": "Pepper",
        "soil_clay": "Clay",
        "soil_loam": "Loam",
        "soil_sandy": "Sandy",
        "soil_silt": "Silt",
        "weather_dry": "Dry",
        "weather_humid": "Humid",
        "weather_rainy": "Rainy",
        "weather_hot": "Hot",
        "language": "Language",
        "loading_ai": "Generating AI advice...",
        "waiting_question": "Waiting for your question...",
        "ai_response": "AI Assistant Response",
        "listening": "🎤 Listening...",
        "speak": "🎤 Speak",
        "disease_advice": "AI Disease Guidance",
        "question_label": "Your Question",
        "ai_answer_label": "AI Answer",
        "no_question": "No question asked"

    },
    "Hindi": {
        "title": "स्मार्ट खेती सहायक",
        "upload": "पत्ती की तस्वीर अपलोड करें",
        "crop": "फसल चुनें",
        "soil": "मिट्टी का प्रकार",
        "moisture": "मिट्टी की नमी",
        "weather": "मौसम",
        "question": "अपने फसल के बारे में पूछें",
        "button": "🔍 विश्लेषण करें",
        "disease_desc": "रोग विवरण",
        "ai_guidance": "AI रोग मार्गदर्शन",
        "ai_answer": "आपके प्रश्न का उत्तर",
        "treatment": "उपचार सुझाव",
        "soil_card": "मिट्टी अनुकूलता",
        "irrigation": "सिंचाई सलाह",
        "weather_card": "मौसम विश्लेषण",
        "alternatives": "वैकल्पिक संभावनाएँ"
        ,"crop_tomato": "टमाटर",
        "crop_potato": "आलू",
        "crop_pepper": "मिर्च",
        "soil_clay": "चिकनी मिट्टी",
        "soil_loam": "दोमट",
        "soil_sandy": "रेतीली",
        "soil_silt": "गाद",
        "weather_dry": "सूखा",
        "weather_humid": "नमी",
        "weather_rainy": "बरसात",
        "weather_hot": "गर्म",
        "language": "भाषा",
        "loading_ai": "AI सलाह तैयार हो रही है...",
        "waiting_question": "आपके प्रश्न का इंतजार है...",
        "ai_response": "AI सहायक उत्तर",
        "listening": "🎤 सुन रहा है...",
        "speak": "🎤 बोलें",
        "disease_advice": "AI रोग मार्गदर्शन",
        "question_label": "आपका प्रश्न",
        "ai_answer_label": "AI उत्तर",
        "no_question": "कोई प्रश्न नहीं पूछा गया"

    },
    "Telugu": {
        "title": "స్మార్ట్ వ్యవసాయ సహాయకుడు",
        "upload": "ఆకు చిత్రం అప్లోడ్ చేయండి",
        "crop": "పంటను ఎంచుకోండి",
        "soil": "మట్టి రకం",
        "moisture": "మట్టి తేమ",
        "weather": "వాతావరణం",
        "question": "మీ పంట గురించి అడగండి",
        "button": "🔍 విశ్లేషించండి",
        "disease_desc": "రోగ వివరణ",
        "ai_guidance": "AI వ్యాధి సూచనలు",
        "ai_answer": "మీ ప్రశ్నకు సమాధానం",
        "treatment": "చికిత్స సూచనలు",
        "soil_card": "మట్టి అనుకూలత",
        "irrigation": "పారుదల సూచనలు",
        "weather_card": "వాతావరణ విశ్లేషణ",
        "alternatives": "ప్రత్యామ్నాయ అవకాశాలు"
        ,"crop_tomato": "టమోటా",
        "crop_potato": "బంగాళాదుంప",
        "crop_pepper": "మిర్చి",
        "soil_clay": "మట్టి",
        "soil_loam": "లోమ్",
        "soil_sandy": "ఇసుక",
        "soil_silt": "సిల్ట్",
        "weather_dry": "ఎండ",
        "weather_humid": "తేమ",
        "weather_rainy": "వర్షం",
        "weather_hot": "వేడి",
        "language": "భాష",
        "loading_ai": "AI సలహా తయారవుతోంది...",
        "waiting_question": "మీ ప్రశ్న కోసం వేచి ఉంది...",
        "ai_response": "AI సమాధానం",
        "listening": "🎤 వింటోంది...",
        "speak": "🎤 మాట్లాడండి",
        "disease_advice": "AI వ్యాధి సూచనలు",
        "question_label": "మీ ప్రశ్న",
        "ai_answer_label": "AI సమాధానం",
        "no_question": "ప్రశ్న అడగలేదు"

    },
    "Tamil": {
        "title": "ஸ்மார்ட் பண்ணை உதவியாளர்",
        "upload": "இலை படத்தை பதிவேற்றவும்",
        "crop": "பயிரை தேர்ந்தெடுக்கவும்",
        "soil": "மண் வகை",
        "moisture": "மண் ஈரப்பதம்",
        "weather": "வானிலை",
        "question": "உங்கள் பயிரைப் பற்றி கேளுங்கள்",
        "button": "🔍 பகுப்பாய்வு செய்யுங்கள்",
        "disease_desc": "நோய் விளக்கம்",
        "ai_guidance": "AI நோய் வழிகாட்டல்",
        "ai_answer": "உங்கள் கேள்விக்கு பதில்",
        "treatment": "சிகிச்சை பரிந்துரைகள்",
        "soil_card": "மண் இணக்கம்",
        "irrigation": "நீர்ப்பாசன ஆலோசனைகள்",
        "weather_card": "வானிலை பகுப்பாய்வு",
        "alternatives": "மாற்று சாத்தியங்கள்",
        "crop_tomato": "தக்காளி",
        "crop_potato": "உருளைக்கிழங்கு",
        "crop_pepper": "மிளகாய்",
        "soil_clay": "களிமண்",
        "soil_loam": "லோம்",
        "soil_sandy": "மணல்",
        "soil_silt": "அலை",
        "weather_dry": "வறண்ட",
        "weather_humid": "ஈரப்பதமான",
        "weather_rainy": "மழை",
        "weather_hot": "சூடான",
        "language": "மொழி",
        "loading_ai": "AI ஆலோசனை தயாராகிறது...",
        "waiting_question": "உங்கள் கேள்விக்காக காத்திருக்கிறது...",
        "ai_response": "AI உதவியாளர் பதில்",
        "listening": "🎤 கேட்கிறது...",
        "speak": "🎤 பேசுங்கள்",
        "disease_advice": "AI நோய் வழிகாட்டல்",
        "question_label": "உங்கள் கேள்வி",
        "ai_answer_label": "AI பதில்",
        "no_question": "கேள்வி கேட்கப்படவில்லை"

    },
    "Kannada": {
        "title": "ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಸಹಾಯಕ",
        "upload": "ಎಲೆ ಚಿತ್ರವನ್ನು ಅಪ್‌ಲೋಡ್ ಮಾಡಿ",
        "crop": "ಬೆಳೆಯನ್ನು ಆರಿಸಿ",
        "soil": "ಮಣ್ಣಿನ ಪ್ರಕಾರ",
        "moisture": "ಮಣ್ಣಿನ ತೇವಾಂಶ",
        "weather": "ಹವಾಮಾನ",
        "question": "ನಿಮ್ಮ ಬೆಳೆಯ ಬಗ್ಗೆ ಕೇಳಿ",
        "button": "🔍 ವಿಶ್ಲೇಷಿಸಿ",
        "disease_desc": "ರೋಗ ವಿವರಣೆ",
        "ai_guidance": "AI ರೋಗ ಮಾರ್ಗದರ್ಶನ",
        "ai_answer": "ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಉತ್ತರ",
        "treatment": "ಚಿಕಿತ್ಸಾ ಸಲಹೆಗಳು",
        "soil_card": "ಮಣ್ಣಿನ ಹೊಂದಾಣಿಕೆ",
        "irrigation": "ನೀರಾವರಿ ಸಲಹೆಗಳು",
        "weather_card": "ಹವಾಮಾನ ವಿಶ್ಲೇಷಣೆ",
        "alternatives": "ಪರ್ಯಾಯ ಸಾಧ್ಯತೆಗಳು",
        "crop_tomato": "ಟೊಮೇಟೊ",
        "crop_potato": "ಆಲೂಗಡ್ಡೆ",
        "crop_pepper": "ಮೆಣಸಿನಕಾಯಿ",
        "soil_clay": "ಜೇಡಿಮಣ್ಣಿ",
        "soil_loam": "ಲೋಮ್",
        "soil_sandy": "ಮರಳು",
        "soil_silt": "ಸಿಲ್ಟ್",
        "weather_dry": "ಒಣ",
        "weather_humid": "ತೇವಾಂಶದ",
        "weather_rainy": "ಮಳೆಯ",
        "weather_hot": "ಬಿಸಿಯ",
        "language": "ಭಾಷೆ",
        "loading_ai": "AI ಸಲಹೆ ಸಿದ್ಧವಾಗುತ್ತಿದೆ...",
        "waiting_question": "ನಿಮ್ಮ ಪ್ರಶ್ನೆಗಾಗಿ ಕಾಯುತ್ತಿದೆ...",
        "ai_response": "AI ಸಹಾಯಕ ಉತ್ತರ",
        "listening": "🎤 ಕೇಳುತ್ತಿದೆ...",
        "speak": "🎤 ಮಾತನಾಡಿ",
        "disease_advice": "AI ರೋಗ ಮಾರ್ಗದರ್ಶನ",
        "question_label": "ನಿಮ್ಮ ಪ್ರಶ್ನೆ",
        "ai_answer_label": "AI ಉತ್ತರ",
        "no_question": "ಪ್ರಶ್ನೆ ಕೇಳಲಾಗಿಲ್ಲ"

    }
}

# Configure file upload settings
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_EXTENSIONS'] = ['.jpg', '.jpeg', '.png', '.webp']
app.config['UPLOAD_FOLDER'] = 'static'  # Use static directory for uploads

model = None


def get_model():
    """
    Memory-efficient model loading with fallback for low-memory environments
    Supports multiple model sources for production deployment
    """
    global model
    if model is None:
        try:
            import os
            import gc
            import requests
            
            # Check available memory first
            try:
                import psutil
                memory = psutil.virtual_memory()
                available_mb = memory.available / (1024 * 1024)
                print(f"💾 Available memory: {available_mb:.1f} MB")
                
                # If less than 200MB available, use fallback mode
                if available_mb < 200:
                    print("⚠️ Low memory detected, using fallback mode")
                    model = None
                    return model
                    
            except ImportError:
                print("💾 Memory monitoring not available")
            
            # Try multiple possible model paths for deployment compatibility
            possible_paths = [
                "plant_disease_efficientnet.keras",
                os.path.join(os.path.dirname(__file__), "plant_disease_efficientnet.keras"),
                os.path.join(os.getcwd(), "plant_disease_efficientnet.keras"),
                "/app/plant_disease_efficientnet.keras"
            ]
            
            model_path = None
            for path in possible_paths:
                if os.path.exists(path):
                    model_path = path
                    break
            
            # If model doesn't exist locally, try downloading from GitHub
            if model_path is None:
                print("📥 Model not found locally, attempting download...")
                model_path = download_model_from_github()
            
            if model_path is None:
                print("❌ Model file not found, using fallback mode")
                model = None
                return model
            
            print(f"🤖 Loading model from: {model_path}")
            
            # Get file size
            file_size = os.path.getsize(model_path) / (1024 * 1024)  # MB
            print(f"📊 Model file size: {file_size:.1f} MB")
            
            # Load model with memory-efficient settings
            try:
                # Try loading with reduced memory footprint
                model = tf.keras.models.load_model(model_path, compile=False)
                
                # Force garbage collection
                gc.collect()
                
                print("✅ Model loaded successfully")
                
            except Exception as e:
                print(f"❌ Model loading failed: {e}")
                print("🔄 Using fallback mode")
                model = None
                gc.collect()
            
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            model = None
    
    return model

def download_model_from_github():
    """
    Download ML model from GitHub Releases
    """
    logger.info("Downloading model from GitHub Releases")
    import requests
    model_url = "https://github.com/Nischal6932/No_Ollama/releases/download/v1.0/plant_disease_efficientnet.keras"
    model_path = "plant_disease_efficientnet.keras"
    
    try:
        print(f"📥 Downloading model from GitHub Releases...")
        response = requests.get(model_url, stream=True, timeout=30)
        response.raise_for_status()
        
        # Save model with progress indication
        total_size = int(response.headers.get('content-length', 0))
        downloaded = 0
        
        with open(model_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total_size > 0:
                        percent = (downloaded / total_size) * 100
                        print(f"📊 Download progress: {percent:.1f}%", end='\r')
        
        print(f"\n✅ Model downloaded successfully: {model_path}")
        return model_path
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to download model: {e}")
        return None
    except Exception as e:
        print(f"❌ Unexpected download error: {e}")
        return None

def get_fallback_prediction(img_array):
    """
    Fallback prediction using simple image analysis when model is not available
    """
    try:
        import numpy as np
        
        # Simple image analysis based on color distribution
        # This is a very basic fallback - in production you'd want a better solution
        
        # Calculate average color values
        avg_red = np.mean(img_array[:, :, 0])
        avg_green = np.mean(img_array[:, :, 1])
        avg_blue = np.mean(img_array[:, :, 2])
        
        # Calculate green ratio (indicator of plant health)
        total = avg_red + avg_green + avg_blue
        green_ratio = avg_green / total if total > 0 else 0
        
        # Simple heuristic based on color analysis
        if green_ratio > 0.4:
            # High green content - likely healthy
            return "healthy", 0.75
        elif green_ratio > 0.3:
            # Moderate green content - some issues
            return "moderate_risk", 0.60
        else:
            # Low green content - potential disease
            return "disease_risk", 0.55
            
    except Exception as e:
        print(f"Fallback prediction error: {e}")
        return "unknown", 0.50

def validate_upload_file(file):
    """Validate uploaded file for security and compatibility"""
    # Use the secure FileValidator from security module
    return FileValidator.validate_file(file)

# Simple allowed_file helper for clarity
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ['jpg','jpeg','png','webp']

# Disease classes
class_names = [
"Pepper__bell___Bacterial_spot",
"Pepper__bell___healthy",
"Potato___Early_blight",
"Potato___Late_blight",
"Potato___healthy",
"Tomato_Bacterial_spot",
"Tomato_Early_blight",
"Tomato_Late_blight",
"Tomato_Leaf_Mold",
"Tomato_Septoria_leaf_spot",
"Tomato_Spider_mites",
"Tomato_Target_Spot",
"Tomato_Yellow_Leaf_Curl_Virus",
"Tomato_mosaic_virus",
"Tomato_healthy"
]



@app.errorhandler(413)
def too_large(e):
    """Handle file too large error"""
    language = "English"
    t = translations.get(language, translations["English"])
    return render_template(
        "index.html",
        t=t,
        language=language,
        result=None,
        confidence=None,
        description=f"File too large. Maximum size is {app.config['MAX_CONTENT_LENGTH'] // (1024*1024)}MB. Please upload a smaller image.",
        treatment=None,
        soil_advice=None,
        irrigation_advice=None,
        weather_analysis=None,
        top2_predictions=None,
        ai_advice=None,
        chat_response=None
    ), 413

@app.route('/health', methods=['GET'])
@handle_errors
def health_check():
    """Enhanced health check with cache status"""
    health_status = {
        'status': 'ok',
        'message': 'Smart Farming AI is running',
        'cache_status': 'connected' if cache_service.use_redis else 'memory_cache',
        'model_loaded': model is not None,
        'ai_service': 'connected' if client else 'disabled',
        'timestamp': time.time()
    }
    
    # Test cache connectivity
    try:
        cache_service.set('health_check', 'ok', 10)
        cache_test = cache_service.get('health_check')
        health_status['cache_test'] = 'passed' if cache_test == 'ok' else 'failed'
    except Exception as e:
        health_status['cache_test'] = 'failed'
        logger.error(f"Cache health check failed: {e}")
    
    return jsonify(health_status), 200

@app.route('/test', methods=['GET'])
def test():
    return {"status": "ok", "message": "Test endpoint working", "model_loaded": model is not None}, 200

if app.debug:
    @app.route('/debug', methods=['GET'])
    def debug_info():
        """Debug endpoint to check system status"""
        import os
        import sys
        
        debug_info = {
            'python_version': sys.version,
            'working_directory': os.getcwd(),
            'files_in_dir': os.listdir('.'),
            'model_files': [f for f in os.listdir('.') if f.endswith(('.keras', '.h5'))],
            'model_file_exists': os.path.exists('plant_disease_efficientnet.keras'),
            'model_file_size': None,
            'memory_info': None,
            'tensorflow_version': None,
            'numpy_version': None,
            'pillow_version': None
        }
        
        try:
            import tensorflow as tf
            debug_info['tensorflow_version'] = tf.__version__
        except:
            debug_info['tensorflow_version'] = 'Not available'
        
        try:
            import numpy as np
            debug_info['numpy_version'] = np.__version__
        except:
            debug_info['numpy_version'] = 'Not available'
        
        try:
            from PIL import Image
            debug_info['pillow_version'] = Image.__version__
        except:
            debug_info['pillow_version'] = 'Not available'
        
        try:
            import psutil
            memory = psutil.virtual_memory()
            debug_info['memory_info'] = {
                'total_gb': round(memory.total / (1024**3), 2),
                'available_gb': round(memory.available / (1024**3), 2),
                'percent_used': memory.percent
            }
        except:
            debug_info['memory_info'] = 'psutil not available'
        
        if debug_info['model_file_exists']:
            try:
                size = os.path.getsize('plant_disease_efficientnet.keras') / (1024 * 1024)
                debug_info['model_file_size'] = f"{size:.1f} MB"
            except:
                debug_info['model_file_size'] = 'Could not determine size'
        
        return jsonify(debug_info)

@app.route("/ai_advice", methods=["POST"])
@handle_errors
@log_api_request
def ai_advice_endpoint():

    data = request.json

    crop = data.get("crop")
    disease = data.get("disease")
    soil = data.get("soil")
    moisture = data.get("moisture")
    weather = data.get("weather")
    question = data.get("question")
    language = data.get("language", "English")

    # Always generate disease guidance (separate from question)
    prompt = f"""
You are an expert agricultural advisor helping farmers in India.

CRITICAL: Respond ONLY in {language}. Do NOT respond in English if {language} is selected.
Use simple, clear, farmer-friendly words in {language}.

Crop: {crop}
Detected Disease: {disease}
Soil Type: {soil}
Soil Moisture: {moisture}%
Weather: {weather}

Explain the disease clearly in {language}.

Provide in {language}:
• What the disease is
• Why it occurs  
• Treatment steps
• Prevention tips

Use simple bullet points suitable for farmers. All text must be in {language}.
"""

    # Generate separate answer for farmer question
    question_answer = None

    if question and question.strip() != "":
        question_prompt = f"""
You are an expert agricultural advisor.

CRITICAL: Respond ONLY in {language}. Do NOT respond in English if {language} is selected.
Keep answer short and practical in {language}.

Question: {question}

Answer in {language} only. Use simple farmer-friendly language.
"""
        question_answer = ask_llm(question_prompt)

    try:
        print(f"🌍 Selected language: {language}")
        response = ask_llm(prompt).strip()

        # Force translation using Google Translator (reliable)
        try:
            if language != "English" and response:
                lang_map = {
                    "English": "en",
                    "Hindi": "hi",
                    "Telugu": "te",
                    "Tamil": "ta",
                    "Kannada": "kn"
                }
                target_lang = lang_map.get(language, "en")

                # Force full translation
                response = GoogleTranslator(source='auto', target=target_lang).translate(response)

        except Exception as e:
            print(f"Translation failed: {e}")

        # Generate voice output for disease advice
        disease_audio_url = None
        try:
            # Clean up previous audio files before creating new ones
            import glob
            for f in glob.glob("static/output_*.mp3"):
                try:
                    os.remove(f)
                except:
                    pass

            lang_map = {
                "English": "en",
                "Hindi": "hi",
                "Telugu": "te",
                "Tamil": "ta",
                "Kannada": "kn"
            }

            tts_lang = lang_map.get(language, "en")
            import uuid
            disease_audio_filename = f"output_{uuid.uuid4().hex}.mp3"
            disease_audio_path = os.path.join("static", disease_audio_filename)

            tts = gTTS(text=response, lang=tts_lang, slow=False)
            tts.save(disease_audio_path)
            disease_audio_url = f"/static/{disease_audio_filename}"

        except Exception as e:
            logger.error(f"Disease audio generation failed: {e}")
            disease_audio_url = None

        # Generate separate voice output for question answer
        question_audio_url = None
        if question_answer and question_answer.strip() != "":
            try:
                question_audio_filename = f"output_{uuid.uuid4().hex}.mp3"
                question_audio_path = os.path.join("static", question_audio_filename)

                tts = gTTS(text=question_answer, lang=tts_lang, slow=False)
                tts.save(question_audio_path)
                question_audio_url = f"/static/{question_audio_filename}"

            except Exception as e:
                logger.error(f"Question audio generation failed: {e}")
                question_audio_url = None

        return jsonify({
            "advice": response,
            "question_answer": question_answer,
            "disease_audio": disease_audio_url,
            "question_audio": question_audio_url
        })
    except Exception as e:
        print("🔥 AI ERROR:", e)
        return jsonify({
            "advice": str(e),
            "audio": None
        })

@app.route('/', methods=['GET', 'POST'])
def predict():
    logger.info(f"Request method: {request.method}")
    logger.info(f"Request files: {list(request.files.keys())}")
    logger.info(f"Request form: {dict(request.form)}")
    
    result = None
    confidence = None
    description = None
    treatment = None
    soil_advice = None
    irrigation_advice = None
    weather_analysis = None
    top2_predictions = None
    ai_advice = None
    chat_response = None
    language = request.form.get("language") or request.args.get("language") or "English"
    t = translations.get(language, translations["English"])

    if request.method == "POST":
        logger.info("Processing POST request")
        
        # Rate limiting check
        rate_limit_allowed, rate_limit_message = validate_upload_request()
        if not rate_limit_allowed:
            print(f"❌ Rate limit exceeded: {rate_limit_message}")
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description=f"Rate limit exceeded: {rate_limit_message}",
                treatment=None,
                soil_advice=None,
                irrigation_advice=None,
                weather_analysis=None,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )
        
        file = request.files.get('image')
        logger.info(f"File received: {file.filename if file else 'None'}")

        # Validate uploaded file
        if file is None or file.filename == "":
            print("❌ No file uploaded, returning error message")
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description="Please upload a plant leaf image.",
                treatment=None,
                soil_advice=None,
                irrigation_advice=None,
                weather_analysis=None,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )
        
        # Validate file before processing
        is_valid, validation_message = validate_upload_file(file)
        if not is_valid:
            print(f"❌ File validation failed: {validation_message}")
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description=f"Invalid file: {validation_message}",
                treatment=None,
                soil_advice=None,
                irrigation_advice=None,
                weather_analysis=None,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )

        # Save file to static directory with secure filename
        import uuid
        from werkzeug.utils import secure_filename
        
        # Get original filename and sanitize it
        original_filename = secure_filename(file.filename)
        file_extension = os.path.splitext(original_filename)[1] or '.jpg'
        
        # Create unique filename
        filename = f"{uuid.uuid4().hex}{file_extension}"
        image_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(image_path)

        crop = request.form.get("crop")

        # Safety fallback if crop not selected
        if crop is None or crop.strip() == "":
            crop = "Unknown"
        else:
            # Sanitize crop input
            crop = secure_filename(crop.strip())[:50]  # Limit length

        soil = request.form.get("soil")
        moisture = request.form.get("moisture")
        weather = request.form.get("weather")
        user_question = request.form.get("question")
        
        # Sanitize text inputs
        if user_question:
            user_question = user_question.strip()[:500]  # Limit question length
        if moisture:
            moisture = secure_filename(moisture.strip())[:50]
        if weather:
            weather = secure_filename(weather.strip())[:50]

        # --- Environment Analysis (rule-based) ---

        # Soil compatibility check
        if crop == "Rice" and soil == "Clay":
            soil_advice = "Good soil choice. Clay soil retains water well and is suitable for rice cultivation."
        elif crop == "Tomato" and soil == "Loam":
            soil_advice = "Loamy soil is ideal for tomato plants due to good drainage and nutrient balance."
        elif crop == "Potato" and soil == "Sandy":
            soil_advice = "Sandy soil supports good potato tuber development and drainage."
        else:
            soil_advice = f"{soil} soil can grow {crop}, but monitoring nutrients and drainage is recommended."

        # Safe moisture parsing
        try:
            moisture_val = int(moisture) if moisture is not None else 40
        except Exception:
            moisture_val = 40

        if moisture_val < 30:
            irrigation_advice = "Soil moisture is low. Increase irrigation frequency."
        elif 30 <= moisture_val <= 70:
            irrigation_advice = "Soil moisture is in optimal range. Maintain current watering schedule."
        else:
            irrigation_advice = "Soil moisture is high. Reduce irrigation to avoid root diseases."

        # Weather risk analysis
        if weather == "Humid":
            weather_analysis = "Humid conditions may increase fungal disease risk. Monitor leaves closely."
        elif weather == "Rainy":
            weather_analysis = "Rainy weather can spread plant pathogens quickly. Ensure good drainage."
        elif weather == "Hot":
            weather_analysis = "High temperatures may stress plants. Maintain adequate irrigation."
        else:
            weather_analysis = "Weather conditions appear stable for crop growth."

        try:
            logger.info("Processing image")
            img = Image.open(image_path).convert("RGB").resize((224, 224))
            logger.info(f"Image processed successfully, shape: {img.size}")
            
        except Exception as e:
            logger.error(f"Image processing error: {e}")
            error_msg = str(e)
            if "cannot identify image file" in error_msg.lower():
                error_msg = "Invalid or corrupted image file. Please upload a valid image."
            elif "image file is truncated" in error_msg.lower():
                error_msg = "Image file is corrupted or incomplete. Please try a different image."
            
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description=f"Image processing failed: {error_msg}",
                treatment=None,
                soil_advice=None,
                irrigation_advice=None,
                weather_analysis=None,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )
        img = np.array(img) / 255.0
        img = np.expand_dims(img, axis=0)
        logger.info(f"Image array shape: {img.shape}")

        try:
            logger.info("Loading model for prediction")
            model = get_model()
            
            if model is None:
                logger.error("Model is None after get_model(), using fallback prediction")
                # Use fallback prediction instead of returning error
                fallback_result, fallback_confidence = get_fallback_prediction(img[0])  # Pass first image
                logger.info(f"Using fallback prediction: {fallback_result} with confidence {fallback_confidence}")
                
                # Create a mock prediction array for compatibility
                prediction = np.array([[fallback_confidence, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1]])
                model = None  # Keep model as None to skip model.predict
            else:
                logger.info(f"Making prediction on image shape: {img.shape}")
                prediction = model.predict(img, verbose=0)
                logger.info(f"Raw prediction shape: {prediction.shape}")
                logger.info(f"Raw prediction values: {prediction}")
            
        except Exception as e:
            logger.error(f"Prediction error: {e}", exc_info=True)
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description=f"Model prediction failed: {str(e)}. Please try again.",
                treatment=None,
                soil_advice=soil_advice,
                irrigation_advice=irrigation_advice,
                weather_analysis=weather_analysis,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )

        # Generate gradcam after prediction
        try:
            gradcam_path = generate_gradcam(image_path)
        except Exception as e:
            print(f"GradCAM error: {e}")
            gradcam_path = None

        # --- Crop based class filtering ---
        if crop == "Pepper":
            allowed_classes = [i for i, c in enumerate(class_names) if "Pepper" in c]
        elif crop == "Potato":
            allowed_classes = [i for i, c in enumerate(class_names) if "Potato" in c]
        elif crop == "Tomato":
            allowed_classes = [i for i, c in enumerate(class_names) if "Tomato" in c]
        else:
            # fallback to all classes if crop is unknown
            allowed_classes = list(range(len(class_names)))

        # Safety check to avoid empty filtering
        if len(allowed_classes) == 0:
            allowed_classes = list(range(len(class_names)))

        # Filter predictions to only allowed crop classes
        preds = np.squeeze(prediction)
        filtered_predictions = np.array(preds)[allowed_classes]

        # Prevent crash if something goes wrong with filtering
        if len(filtered_predictions) == 0:
            filtered_predictions = np.array(preds)
            allowed_classes = list(range(len(class_names)))

        # Get sorted indices (highest to lowest)
        sorted_idx = np.argsort(filtered_predictions)[::-1]
        logger.info(f"Sorted indices: {sorted_idx}")
        
        # Safety check
        if len(sorted_idx) == 0:
            logger.error("No sorted indices available")
            return render_template(
                "index.html",
                t=t,
                language=language,
                result=None,
                confidence=None,
                description="Prediction could not be generated. Please upload a clearer image.",
                treatment=None,
                soil_advice=soil_advice,
                irrigation_advice=irrigation_advice,
                weather_analysis=weather_analysis,
                top2_predictions=None,
                ai_advice=None,
                chat_response=None
            )

        # Get best and second best predictions
        best_idx_local = sorted_idx[0]
        second_idx_local = sorted_idx[1] if len(sorted_idx) > 1 else sorted_idx[0]

        # Convert to original class indices
        best_idx = allowed_classes[best_idx_local]
        second_idx = allowed_classes[second_idx_local]

        top2_predictions = [
            (class_names[best_idx], float(filtered_predictions[best_idx_local])),
            (class_names[second_idx], float(filtered_predictions[second_idx_local]))
        ]

        # Confidence based only on the filtered crop classes
        confidence = float(filtered_predictions[best_idx_local])
        second_confidence = float(filtered_predictions[second_idx_local])

        logger.info(f"Prediction result: {class_names[best_idx]} with confidence {confidence}")
        logger.info(f"Confidence values: best={confidence}, second={second_confidence}")

        # Confidence threshold to avoid false disease alarms
        if confidence < 0.2:
            logger.info("Low confidence - using AI fallback")
            result = "Uncertain result (AI verification)"
            description = "Low confidence. AI verification will be shown."
            treatment = None
        else:
            # Create crop-specific disease name
            disease_name = class_names[best_idx].replace("___", " - ").replace("_", " ")
            # Remove the original crop prefix and add the selected crop
            disease_name = disease_name.replace("Tomato", "").replace("Pepper", "").replace("Potato", "").strip(" - ")
            result = f"{crop} - {disease_name}"
            logger.info(f"High confidence - disease detected: {result}")

            # Skip LLM if plant is healthy
            if "healthy" in result.lower():
                description = "The plant appears healthy with no visible disease symptoms."
                treatment = "Continue regular irrigation, monitor plant health, and maintain good soil nutrition."
                ai_advice = None
                logger.info("Plant is healthy")
            else:
                # Do not call LLM here so page loads faster.
                # The frontend can request detailed AI advice using the /ai_advice API.
                description = "Disease detected. Detailed AI advice will load shortly."
                treatment = None
                ai_advice = None
                logger.info("Disease detected - AI advice available")

        confidence = round(confidence * 100, 2)
        logger.info(f"Final confidence: {confidence}%")
        logger.info("Prediction processing complete")
        
    else:
        logger.info("GET request - showing upload form")

    # 🔥 FORCE TRANSLATION FOR ALL OUTPUTS
    def translate_text(text):
        try:
            if language != "English" and text:
                lang_map = {
                    "English": "en",
                    "Hindi": "hi",
                    "Telugu": "te",
                    "Tamil": "ta",
                    "Kannada": "kn"
                }
                translated = GoogleTranslator(source='auto', target=lang_map.get(language, "en")).translate(text)
                return translated if translated else text
        except Exception as e:
            print(f"Translation error: {e}")
        return text

    # Apply translation to ALL outputs (FIX: include result also)
    if request.method == "POST":
        result = translate_text(result)
        description = translate_text(description)
        treatment = translate_text(treatment)
        soil_advice = translate_text(soil_advice)
        irrigation_advice = translate_text(irrigation_advice)
        weather_analysis = translate_text(weather_analysis)

    # Translate top2_predictions names if present
    if request.method == "POST":
        if top2_predictions:
            top2_predictions = [
                (translate_text(name), prob)
                for name, prob in top2_predictions
            ]

    return render_template(
        "index.html",
        t=t,
        language=language,
        result=result,
        confidence=confidence,
        description=description,
        treatment=treatment,
        soil_advice=soil_advice,
        irrigation_advice=irrigation_advice,
        weather_analysis=weather_analysis,
        top2_predictions=top2_predictions,
        ai_advice=ai_advice,
        chat_response=chat_response,
        original_image=image_path if request.method == "POST" else None,
        processed_image=gradcam_path if request.method == "POST" else None
    )


if __name__ == "__main__":
    import os
    port = int(os.environ.get('PORT', 10000))
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    
    logger.info("Smart Farming AI Starting...")
    logger.info(f"Port: {port}")
    logger.info(f"Debug: {debug_mode}")
    logger.info(f"Environment: {os.environ.get('ENVIRONMENT', 'development')}")
    
    # Load model at startup
    try:
        logger.info("Loading model at startup...")
        model = get_model()
        if model is not None:
            logger.info("✅ Model loaded successfully at startup")
        else:
            logger.warning("⚠️ Model not loaded - will use fallback mode")
    except Exception as e:
        logger.error(f"❌ Model loading failed: {e}")
        model = None
    
    app.run(host='0.0.0.0', port=port, debug=debug_mode)

# Also load model when module is imported (for gunicorn)
try:
    logger.info("Initializing model on module import...")
    model = get_model()
    if model is not None:
        logger.info("✅ Model loaded successfully on import")
    else:
        logger.warning("⚠️ Model not loaded on import - will use fallback mode")
except Exception as e:
    logger.error(f"❌ Model loading failed on import: {e}")
    model = None
