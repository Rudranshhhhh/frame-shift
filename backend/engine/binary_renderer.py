import cv2
import numpy as np

def render_binary_image(
    frame: np.ndarray,
    columns: int = 100,
    bits_per_cell_x: int = 4,
    bits_per_cell_y: int = 6,
    threshold: int = 127,
    invert: bool = False,
) -> np.ndarray:
    """
    Reconstruct the source as a dense grid of literal 0/1 glyphs.
    Each source tile is sampled into an 8x12 binary pattern; every output
    mark is drawn as a font glyph, not copied source pixels.
    """
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    if invert:
        gray = 255 - gray

    h, w = gray.shape[:2]
    cell_w, cell_h = bits_per_cell_x * 5, bits_per_cell_y * 8
    rows = max(1, round(columns * h / w * (cell_w / cell_h)))
    small = cv2.resize(
        gray,
        (columns * bits_per_cell_x, rows * bits_per_cell_y),
        interpolation=cv2.INTER_AREA
    )
    bits = (small >= threshold).astype(np.uint8)

    # Render each bit as a real monospace glyph, with spacing retained.
    out = np.zeros((rows * cell_h, columns * cell_w), dtype=np.uint8)
    font = cv2.FONT_HERSHEY_PLAIN
    for y in range(rows * bits_per_cell_y):
        for x in range(columns * bits_per_cell_x):
            char = "1" if bits[y, x] else "0"
            px = x * 5
            py = y * 8 + 7
            cv2.putText(out, char, (px, py), font, 0.48, 255, 1, cv2.LINE_AA)
    return out
