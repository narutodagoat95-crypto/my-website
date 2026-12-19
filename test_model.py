"""Test the model output shape and mask processing."""
import cv2
import numpy as np
from PIL import Image
import sys
sys.path.insert(0, '.')
from bgremove import bg_remover

# Test with a simple image
test_img = Image.new('RGB', (320, 320), (128, 128, 128))
print("Testing background removal...")

try:
    result, saved = bg_remover.remove(test_img, softness=0.35)
    print(f"Result size: {result.size}")
    print(f"Result mode: {result.mode}")
    
    # Check alpha channel statistics
    alpha = np.array(result)[:, :, 3]
    print(f"Alpha min: {alpha.min()}, max: {alpha.max()}, mean: {alpha.mean():.1f}")
    print(f"Alpha unique values count: {len(np.unique(alpha))}")
    
    # Check if there are any green-ish pixels in RGB
    rgb = np.array(result)[:, :, :3]
    print(f"RGB channels - R mean: {rgb[:,:,0].mean():.1f}, G mean: {rgb[:,:,1].mean():.1f}, B mean: {rgb[:,:,2].mean():.1f}")
    
    # Check for green outline - look at edge pixels
    # Find non-transparent pixels
    non_transparent = alpha > 0
    print(f"Non-transparent pixels: {non_transparent.sum()}")
    
    # Save result for inspection
    result.save("test_result.png")
    print("Saved test_result.png")
    
except Exception as e:
    print(f"Error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
