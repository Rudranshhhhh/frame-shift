from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont
import numpy as np
from .image_utils import grayscale_frame, validate_render_size

# Characters are deliberately ordered from visually sparse to dense.
DEFAULT_GLYPHS = " .,:;irsXA253hMHGS#9B&@"
MAX_COLUMNS = 300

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
    if not isinstance(columns, int) or isinstance(columns, bool) or not 1 <= columns <= MAX_COLUMNS:
        raise ValueError(f"Columns must be between 1 and {MAX_COLUMNS}.")
    if (
        not isinstance(cell_width, int) or isinstance(cell_width, bool)
        or not isinstance(cell_height, int) or isinstance(cell_height, bool)
    ):
        raise ValueError("Glyph cell dimensions must be integers.")
    if not 4 <= cell_width <= 32 or not 8 <= cell_height <= 48:
        raise ValueError("Glyph cell dimensions are outside the supported range.")
    if not isinstance(glyphs, str) or not glyphs:
        raise ValueError("At least one glyph is required.")
    if len(glyphs) > 64:
        raise ValueError("Use no more than 64 glyphs.")
    if len(set(glyphs)) != len(glyphs):
        raise ValueError("Glyphs must not contain duplicates.")

    import cv2
    gray = grayscale_frame(frame)
    if invert:
        gray = 255 - gray

    h, w = gray.shape[:2]
    rows = max(1, round(columns * h / w * (cell_width / cell_height)))
    output_width = columns * cell_width
    output_height = rows * cell_height
    validate_render_size(output_width, output_height)
    # Resize the source into a grid of glyph-sized tiles. Each tile is then
    # compared with the rasterized font atlas at exactly the same dimensions.
    tiled = cv2.resize(
        gray, (columns * cell_width, rows * cell_height),
        interpolation=cv2.INTER_AREA
    )
    patches = tiled.reshape(-1, cell_height * cell_width).astype(np.float32) / 255.0
    atlas = _glyph_atlas(glyphs, cell_width, cell_height)
    atlas_flat = atlas.reshape(len(glyphs), -1)
    atlas_means = atlas_flat.mean(axis=1)
    atlas_centered = atlas_flat - atlas_means[:, None]
    atlas_stds = np.sqrt(np.mean(atlas_centered * atlas_centered, axis=1))
    atlas_shapes = atlas_centered / np.maximum(atlas_stds[:, None], 1e-6)
    max_density = max(float(atlas_means.max()), 1e-6)

    patch_means = patches.mean(axis=1)
    patch_centered = patches - patch_means[:, None]
    patch_stds = np.sqrt(np.mean(patch_centered * patch_centered, axis=1))
    patch_shapes = patch_centered / np.maximum(patch_stds[:, None], 0.03)
    density_targets = patch_means * max_density
    density_scores = ((density_targets[:, None] - atlas_means[None, :]) / max_density) ** 2
    shape_weights = np.clip(patch_stds * 4.0, 0.0, 1.0) * 0.16
    selected = np.empty(len(patches), dtype=np.intp)
    shape_norms = np.mean(patch_shapes * patch_shapes, axis=1)
    atlas_norms = np.mean(atlas_shapes * atlas_shapes, axis=1)
    for start in range(0, len(patches), 4096):
        end = min(start + 4096, len(patches))
        similarity = (patch_shapes[start:end] @ atlas_shapes.T) / (cell_width * cell_height)
        shape_scores = np.maximum(
            shape_norms[start:end, None] + atlas_norms[None, :] - 2 * similarity,
            0.0,
        )
        scores = density_scores[start:end] + shape_scores * shape_weights[start:end, None]
        selected[start:end] = np.argmin(scores, axis=1)

    selected = selected.reshape(rows, columns)
    out = np.zeros((output_height, output_width), dtype=np.uint8)
    for y in range(rows):
        row_tiles = atlas[selected[y]]
        out[y * cell_height:(y + 1) * cell_height] = (
            row_tiles.transpose(1, 0, 2).reshape(cell_height, output_width) * 255
        ).astype(np.uint8)
    return out
