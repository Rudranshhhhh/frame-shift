from functools import lru_cache
import cv2
import numpy as np
from .image_utils import grayscale_frame, validate_render_size

MAX_COLUMNS = 300


@lru_cache(maxsize=1)
def _binary_atlas():
    glyphs = []
    for char in ("0", "1"):
        tile = np.zeros((8, 5), dtype=np.uint8)
        cv2.putText(tile, char, (0, 7), cv2.FONT_HERSHEY_PLAIN, 0.48, 255, 1, cv2.LINE_AA)
        glyphs.append(tile)
    return np.stack(glyphs)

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
    if not isinstance(columns, int) or isinstance(columns, bool) or not 1 <= columns <= MAX_COLUMNS:
        raise ValueError(f"Columns must be between 1 and {MAX_COLUMNS}.")
    if not isinstance(threshold, int) or isinstance(threshold, bool) or not 0 <= threshold <= 255:
        raise ValueError("Threshold must be between 0 and 255.")
    if not isinstance(bits_per_cell_x, int) or not isinstance(bits_per_cell_y, int):
        raise ValueError("Binary cell dimensions must be integers.")
    if not 1 <= bits_per_cell_x <= 12 or not 1 <= bits_per_cell_y <= 12:
        raise ValueError("Binary cell dimensions are outside the supported range.")
    gray = grayscale_frame(frame)
    if invert:
        gray = 255 - gray

    h, w = gray.shape[:2]
    cell_w, cell_h = bits_per_cell_x * 5, bits_per_cell_y * 8
    rows = max(1, round(columns * h / w * (cell_w / cell_h)))
    output_width = columns * cell_w
    output_height = rows * cell_h
    validate_render_size(output_width, output_height)
    small = cv2.resize(
        gray,
        (columns * bits_per_cell_x, rows * bits_per_cell_y),
        interpolation=cv2.INTER_AREA
    )
    local_mean = cv2.boxFilter(
        small, -1, (5, 5), normalize=True, borderType=cv2.BORDER_REPLICATE
    )
    global_mean = float(small.mean())
    local_threshold = np.clip(
        threshold + 0.18 * (local_mean.astype(np.float32) - global_mean),
        0,
        255,
    )
    softened = cv2.GaussianBlur(small, (3, 3), 0)
    enhanced = cv2.addWeighted(small, 1.2, softened, -0.2, 0)
    bits = (enhanced >= local_threshold).astype(np.uint8)

    atlas = _binary_atlas()
    out = np.zeros((output_height, output_width), dtype=np.uint8)
    for y in range(bits.shape[0]):
        row_tiles = atlas[bits[y]]
        out[y * 8:(y + 1) * 8] = row_tiles.transpose(1, 0, 2).reshape(8, output_width)
    return out
