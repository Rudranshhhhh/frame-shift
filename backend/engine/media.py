import cv2
import numpy as np
from .glyph_renderer import render_glyph_image
from .binary_renderer import render_binary_image

def reconstruct_frame(frame, mode="ascii", columns=100, threshold=127, invert=False):
    if mode == "ascii":
        return render_glyph_image(frame, columns=columns, invert=invert)
    if mode == "binary":
        return render_binary_image(
            frame, columns=columns, threshold=threshold, invert=invert
        )
    raise ValueError("mode must be ascii or binary")

def encode_png(frame):
    ok, encoded = cv2.imencode(".png", frame)
    if not ok:
        raise RuntimeError("Could not encode reconstructed image.")
    return encoded.tobytes()
