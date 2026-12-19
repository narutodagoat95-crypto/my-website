"""Test the alpha mask values at edges to understand green outline issue."""
import sys
sys.path.insert(0, '.')

from bgremove import bg_remover, _ensure_model
from PIL import Image
import numpy as np

# Ensure model is loaded
_ensure_model()

# Create test images with different background colors
# Test 1: Image with green background
test_green = Image.new('RGB', (320, 320), (0, 128, 0))  # Solid green
print("Test 1: Solid green image")
try:
    result, saved = bg_remover.remove(test_green, softness=0.35)
    alpha = np.array(result)[:, :, 3]
    print(f"  Alpha min: {alpha.min()}, max: {alpha.max()}")
    print(f"  Alpha mean: {alpha.mean():.1f}")
    print(f"  Alpha < 10 pixels: {(alpha < 10).sum()}")
    print(f"  Alpha < 1% pixels: {(alpha < 1).sum()}")
    # Check RGB values at alpha transition
    rgb = np.array(result)[:, :, :3]
    print(f"  Result RGB at center: {rgb[160, 160]}")
    print(f"  Result RGB at edge: check small alpha values")
    result.save("test_green.png")
    print("  Saved test_green.png")
except Exception as e:
    print(f"  Error: {e}")

# Test 2: Image with flesh-toned subject
test_flesh = Image.new('RGB', (320, 320), (210, 160, 120))  # Skin tone
print("\nTest 2: Skin tone image")
try:
    result, saved = bg_remover.remove(test_flesh, softness=0.35)
    alpha = np.array(result)[:, :, 3]
    print(f"  Alpha min: {alpha.min()}, max: {alpha.max()}")
    print(f"  Alpha mean: {alpha.mean():.1f}")
    print(f"  Alpha < 10 pixels: {(alpha < 10).sum()}")
    print(f"  Alpha < 1% pixels: {(alpha < 1).sum()}")
    rgb = np.array(result)[:, :, :3]
    print(f"  Result RGB at center: {rgb[160, 160]}")
    result.save("test_flesh.png")
    print("  Saved test_flesh.png")
except Exception as e:
    print(f"  Error: {e}")

# Test 3: Image with blue background
test_blue = Image.new('RGB', (320, 320), (0, 0, 128))  # Solid blue
print("\nTest 3: Solid blue image")
try:
    result, saved = bg_remover.remove(test_blue, softness=0.35)
    alpha = np.array(result)[:, :, 3]
    print(f"  Alpha min: {alpha.min()}, max: {alpha.max()}")
    print(f"  Alpha mean: {alpha.mean():.1f}")
    print(f"  Alpha < 10 pixels: {(alpha < 10).sum()}")
    print(f"  Alpha < 1% pixels: {(alpha < 1).sum()}")
    rgb = np.array(result)[:, :, :3]
    print(f"  Result RGB at center: {rgb[160, 160]}")
    result.save("test_blue.png")
    print("  Saved test_blue.png")
except Exception as e:
    print(f"  Error: {e}")