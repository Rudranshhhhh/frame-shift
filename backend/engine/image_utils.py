import cv2
import numpy as np

MAX_FRAME_PIXELS = 25_000_000
MAX_OUTPUT_PIXELS = 50_000_000


def grayscale_frame(frame: np.ndarray) -> np.ndarray:
    if not isinstance(frame, np.ndarray) or frame.size == 0:
        raise ValueError("The image is empty or invalid.")
    if frame.dtype != np.uint8:
        raise ValueError("Image data must use 8-bit pixels.")
    if frame.ndim not in (2, 3) or frame.shape[0] == 0 or frame.shape[1] == 0:
        raise ValueError("Expected a grayscale, BGR, or BGRA image.")
    if frame.shape[0] * frame.shape[1] > MAX_FRAME_PIXELS:
        raise ValueError("The image exceeds the 25-megapixel processing limit.")
    if frame.ndim == 2:
        gray = frame
    elif frame.ndim == 3 and frame.shape[2] == 3:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    elif frame.ndim == 3 and frame.shape[2] == 4:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
    else:
        raise ValueError("Expected a grayscale, BGR, or BGRA image.")

    return gray


def validate_render_size(width: int, height: int) -> None:
    if width * height > MAX_OUTPUT_PIXELS:
        raise ValueError("The requested output would be too large to render.")
