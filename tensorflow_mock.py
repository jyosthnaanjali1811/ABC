"""
Mock TensorFlow module for Python 3.14 compatibility
This provides basic functionality to run the app without ML features
"""

class MockKeras:
    class models:
        @staticmethod
        def load_model(model_path, compile=True):
            print(f"Mock: Would load model from {model_path}")
            return None

class MockTensorFlow:
    keras = MockKeras()
    
    def __constant__(self, value, dtype=None, shape=None, name=None):
        return value

tf = MockTensorFlow()
