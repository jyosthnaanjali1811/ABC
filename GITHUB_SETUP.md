# GitHub Setup Guide for Smart Farming Assistant

## Prerequisites
1. **Install Git**: Download and install Git from https://git-scm.com/download/win
2. **GitHub Account**: Ensure you have a GitHub account

## Step-by-Step Instructions

### 1. Initialize Git Repository
```bash
# Open Command Prompt or PowerShell in your project directory
cd "c:\Users\LENOVO\OneDrive\Desktop\leaffinal\FINAL-main"
git init
```

### 2. Add All Files
```bash
git add .
```

### 3. Create Initial Commit
```bash
git commit -m "Initial commit: Smart Farming Assistant with crop-specific AI"
```

### 4. Add Remote Repository
```bash
git remote add origin https://github.com/jyosthnaanjali1811/smart-farming-assistant.git
git branch -M main
```

### 5. Push to GitHub
```bash
git push -u origin main
```

## Alternative: Use GitHub Desktop
1. Download and install GitHub Desktop
2. Open GitHub Desktop
3. File > Add Local Repository
4. Navigate to: `c:\Users\LENOVO\OneDrive\Desktop\leaffinal\FINAL-main`
5. Commit changes with description
6. Publish repository to GitHub
7. Connect to existing repository: `https://github.com/jyosthnaanjali1811/smart-farming-assistant.git`

## Project Files to Include
- `app.py` - Main Flask application
- `templates/index.html` - Frontend template
- `gradcam.py` - Image processing
- `tensorflow_mock.py` - Mock TensorFlow
- `.env.example` - Environment variables template
- `static/` - Static files and uploads
- `requirements.txt` - Python dependencies

## Repository Description
```
Smart Farming Assistant - AI-powered crop disease detection and agricultural guidance

Features:
- Crop disease detection with fallback mode
- Multi-language support (English, Hindi, Telugu, Tamil, Kannada)
- Side-by-side image visualization (Original + GradCAM)
- Crop-specific AI advice for Pepper, Potato, Tomato
- Audio guidance with manual controls
- Form value persistence
- Responsive web interface

Technologies:
- Flask (Python web framework)
- TensorFlow/Mock mode for ML
- OpenCV for image processing
- HTML/CSS/JavaScript frontend
- Multi-language support
```

## Notes
- Ensure `.env` file is NOT committed (contains API keys)
- Add `requirements.txt` if not present
- Consider adding `README.md` with setup instructions
- Add `.gitignore` to exclude unnecessary files

## After Pushing
Your repository will be available at:
https://github.com/jyosthnaanjali1811/smart-farming-assistant
