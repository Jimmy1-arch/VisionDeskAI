import os
import sys
import time
from dotenv import load_dotenv

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ai.ollama_client import LocalAIClient

def main():
    load_dotenv()
    
    print("Testing Local Mode (Ollama + Qwen2.5-VL)")
    print("-----------------------------------------")
    
    client = LocalAIClient()
    
    is_avail, err = client.check_availability()
    if not is_avail:
        print(f"FAILED: {err}")
        sys.exit(1)
        
    print(f"Model {client.model} is available.")
    
    print("Warming up model...")
    client.warmup()
    
    print("\n1. Testing Text-Only Request...")
    t0 = time.time()
    res = client.ask("What is the capital of France? Answer in one sentence.")
    t1 = time.time()
    
    print(f"Response: {res['answer']}")
    print(f"Latency: {t1 - t0:.2f}s")
    
    print("\n2. Testing Vision Request (Simulated Image)...")
    from PIL import Image
    import io
    
    # Create a dummy image
    img = Image.new('RGB', (800, 600), color='blue')
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format='JPEG', quality=80)
    image_bytes = img_byte_arr.getvalue()
    
    t0 = time.time()
    res = client.ask("screen: What color is the image?", image_bytes=image_bytes)
    t1 = time.time()
    
    print(f"Response: {res['answer']}")
    print(f"Latency: {t1 - t0:.2f}s")
    
    print("\nDone.")

if __name__ == "__main__":
    main()
