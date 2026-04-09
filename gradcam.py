try:
    import tensorflow as tf
    TENSORFLOW_AVAILABLE = True
except ImportError:
    import tensorflow_mock as tf
    TENSORFLOW_AVAILABLE = False
import numpy as np
import cv2
from PIL import Image


# Lazy-load model
model = None

def get_model():
    global model
    if model is None:
        model = tf.keras.models.load_model("plant_disease_efficientnet.keras")
    return model

def generate_gradcam(image_path):
    try:
        # Try to load model for real GradCAM
        model_local = get_model()
        if model_local is not None:
            return generate_real_gradcam(image_path, model_local)
    except Exception as e:
        print(f"Real GradCAM failed: {e}")
    
    # Fallback: Create a simple visualization
    return generate_fallback_gradcam(image_path)

def generate_real_gradcam(image_path, model_local):
    # Load image
    img = Image.open(image_path).convert("RGB").resize((224,224))
    img_array = np.array(img) / 255.0
    img_array = np.expand_dims(img_array, axis=0)

    # Prediction
    preds = model_local.predict(img_array)
    class_index = np.argmax(preds[0])

    # Find last conv layer
    last_conv_layer = None
    for layer in reversed(model_local.layers):
        if "conv" in layer.name:
            last_conv_layer = layer.name
            break

    # Grad-CAM model
    grad_model = tf.keras.models.Model(
        [model_local.inputs],
        [model_local.get_layer(last_conv_layer).output, model_local.output]
    )

    # Compute gradients
    with tf.GradientTape() as tape:
        conv_outputs, predictions = grad_model(img_array)
        loss = predictions[:, class_index]

    grads = tape.gradient(loss, conv_outputs)
    pooled_grads = tf.reduce_mean(grads, axis=(0,1,2))
    conv_outputs = conv_outputs[0]

    heatmap = conv_outputs @ pooled_grads[..., tf.newaxis]
    heatmap = tf.squeeze(heatmap)

    heatmap = np.maximum(heatmap, 0) / (np.max(heatmap) + 1e-8)

    # Resize heatmap
    heatmap = cv2.resize(heatmap, (224,224))
    heatmap = np.uint8(255 * heatmap)
    heatmap = cv2.applyColorMap(heatmap, cv2.COLORMAP_JET)

    # Overlay
    original = cv2.imread(image_path)
    original = cv2.resize(original,(224,224))

    superimposed = cv2.addWeighted(original, 0.6, heatmap, 0.4, 0)

    # Save output
    output_path = f"static/gradcam_{hash(image_path)}.jpg"
    cv2.imwrite(output_path, superimposed)

    return "/" + output_path

def generate_fallback_gradcam(image_path):
    """Generate a simple heatmap overlay when model is not available"""
    try:
        import cv2
        import numpy as np
        import uuid
        
        # Load and resize image
        original = cv2.imread(image_path)
        if original is None:
            # Fallback to PIL if cv2 fails
            from PIL import Image
            img = Image.open(image_path).convert("RGB").resize((224,224))
            original = np.array(img)
        else:
            original = cv2.resize(original, (224,224))
        
        # Create a simple heatmap based on color intensity
        gray = cv2.cvtColor(original, cv2.COLOR_BGR2GRAY)
        
        # Create heatmap (areas with more green get higher values)
        heatmap = np.zeros_like(gray, dtype=np.float32)
        
        # Simple green detection
        hsv = cv2.cvtColor(original, cv2.COLOR_BGR2HSV)
        green_mask = cv2.inRange(hsv, (35, 40, 40), (85, 255, 255))
        heatmap = green_mask.astype(np.float32)
        
        # Normalize and apply colormap
        if np.max(heatmap) > 0:
            heatmap = heatmap / np.max(heatmap)
        heatmap = np.uint8(255 * heatmap)
        
        # Apply colormap
        try:
            heatmap_colored = cv2.applyColorMap(heatmap, cv2.COLORMAP_JET)
        except:
            # Fallback: create simple red overlay
            heatmap_colored = np.zeros_like(original)
            heatmap_colored[:, :, 2] = heatmap  # Red channel
        
        # Overlay with original
        superimposed = cv2.addWeighted(original, 0.7, heatmap_colored, 0.3, 0)
        
        # Save output
        output_path = f"static/gradcam_fallback_{uuid.uuid4().hex[:8]}.jpg"
        cv2.imwrite(output_path, superimposed)
        
        return "/" + output_path
        
    except Exception as e:
        print(f"Fallback GradCAM failed: {e}")
        # Return original image if everything fails
        return "/" + image_path