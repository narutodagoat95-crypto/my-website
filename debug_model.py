"""Debug script to check model output shape."""
import sys
sys.path.insert(0, '.')

import cv2
import numpy as np
from PIL import Image

# Create a test image
test_img = Image.new('RGB', (320, 320), (128, 128, 128))

# Import bgremove and check the model
from bgremove import bg_remover, _ensure_model, MODEL_PATH

# Ensure model is loaded
_ensure_model()

# Create the remover (this will initialize the model)
remover = bg_remover.__class__.__new__(bg_remover.__class__)
remover.state = "ready"
remover.backend = "opencv-dnn-u2netp"
remorer._ready = True  # Mark as ready

# Now test with a real image
rgb = np.asarray(test_img.convert("RGB"))
height, width = rgb.shape[:2]

# Create blob
blob = bg_remover._to_blob(rgb)
print(f"Blob shape: {blob.shape}")

# Run inference
with remover._lock:
    remover._net.setInput(blob)
    raw = remover._net.forward()

print(f"Raw output shape: {raw.shape}")
print(f"Raw output dtype: {raw.dtype}")

# Now do what _mask_to_alpha does
mask = np.squeeze(raw).astype(np.float32)
print(f"After squeeze mask shape: {mask.shape}")
print(f"Mask min: {mask.min()}, max: {mask.max()}")
print(f"Mask mean: {mask.mean()}")

# Check if squeeze is doing the right thing
if mask.ndim == 3:
    print(f"WARNING: mask is 3D after squeeze! Shape: {mask.shape}")
    print(f"  This means raw had extra dimensions that squeeze didn't fully remove")
    print(f"  mask.min() will min across axis 0, mask.max() max across axis 0")
elif mask.ndim == 2:
    print(f"OK: mask is 2D (H,W) after squeeze")
else:
    print(f"UNEXPECTED: mask has {mask.ndim} dimensions")

# Save the raw output for inspection
alpha_raw = (np.squeeze(raw) * 255).astype(np.uint8)
result_img = Image.fromarray(np.dstack((rgb, alpha_raw)), "RGBA")
result_img.save("raw_output_test.png")
print("Saved raw_output_test.png")
