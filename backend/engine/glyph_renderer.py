from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
import numpy as np

# Characters are deliberately ordered from visually sparse to dense.
DEFAULT_GLYPHS = " .,:;irsXA253hMHGS#9B&@"

@lru_cache(maxsize=16)
def _font(font_size: int):
    candidates = [
        "DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/cour.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, font_size)
        except OSError:
            continue
    return ImageFont.load_default()

@lru_cache(maxsize=32)
def _glyph_atlas(glyphs: str, cell_w: int, cell_h: int):
    """Build actual rasterized glyph masks at the final output cell size."""
    font = _font(max(8, int(cell_h * 0.86)))
    atlas = []
    for char in glyphs:
        tile = Image.new("L", (cell_w, cell_h), 0)
        draw = ImageDraw.Draw(tile)
        box = draw.textbbox((0, 0), char, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        x = (cell_w - tw) // 2 - box[0]
        y = (cell_h - th) // 2 - box[1]
        draw.text((x, y), char, fill=255, font=font)
        atlas.append(np.asarray(tile, dtype=np.float32) / 255.0)
    return np.stack(atlas, axis=0)

def render_glyph_image(
    frame: np.ndarray,
    columns: int = 100,
    cell_width: int = 10,
    cell_height: int = 16,
    glyphs: str = DEFAULT_GLYPHS,
    invert: bool = False,
) -> np.ndarray:
    """
    Reconstruct a grayscale frame exclusively from rasterized font glyphs.
    For each source tile, choose the glyph whose bitmap best matches its
    normalized luminance pattern. The source pixels are never copied to output.
    """
    if not glyphs:
        raise ValueError("At least one glyph is required.")
    if len(glyphs) > 64:
        raise ValueError("Use no more than 64 glyphs.")

    import cv2
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
    if invert:
        gray = 255 - gray

    h, w = gray.shape[:2]
    rows = max(1, round(columns * h / w * (cell_width / cell_height)))
    # Resize the source into a grid of glyph-sized tiles. Each tile is then
    # compared with the rasterized font atlas at exactly the same dimensions.
    tiled = cv2.resize(
        gray, (columns * cell_width, rows * cell_height),
        interpolation=cv2.INTER_AREA
    )
    patches = (
        tiled.reshape(rows, cell_height, columns, cell_width)
        .transpose(0, 2, 1, 3)
        .astype(np.float32) / 255.0
    )
    atlas = _glyph_atlas(glyphs, cell_width, cell_height)

    # Map each tile's average luminance to the available glyph density range,
    # then retain local structure for actual glyph-shape matching.
    density = patches.mean(axis=(2, 3), keepdims=True)
    centered = patches - patches.mean(axis=(2, 3), keepdims=True)
    target = np.clip(density + centered * 0.72, 0.0, 1.0)

    # Mean squared distance against the rasterized font atlas.
    diff = target[:, :, None, :, :] - atlas[None, None, :, :, :]
    scores = np.mean(diff * diff, axis=(3, 4))
    selected = np.argmin(scores, axis=2)

    out = np.zeros((rows * cell_height, columns * cell_width), dtype=np.uint8)
    for y in range(rows):
        for x in range(columns):
            out[
                y * cell_height:(y + 1) * cell_height,
                x * cell_width:(x + 1) * cell_width
            ] = (atlas[selected[y, x]] * 255).astype(np.uint8)
    return out
