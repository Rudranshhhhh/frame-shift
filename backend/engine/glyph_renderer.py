from functools import lru_cache

import cv2
from PIL import Image, ImageDraw, ImageFont
import numpy as np

from .image_utils import grayscale_frame, validate_render_size

# The rasterized masks, rather than this input order, define the final tonal ramp.
DEFAULT_GLYPHS = r" .,:;!|/\()_-+*ox%#@"
MAX_COLUMNS = 300


@lru_cache(maxsize=16)
def _font(font_size: int):
    candidates = [
        "DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/cour.ttf",
        "C:/Windows/Fonts/lucon.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, font_size)
        except OSError:
            continue
    return ImageFont.load_default()


@lru_cache(maxsize=32)
def _glyph_atlas(glyphs: str, cell_w: int, cell_h: int):
    """Rasterize each actual font glyph in its final fixed-size output cell."""
    font = _font(max(8, int(cell_h * 0.86)))
    atlas = []
    for char in glyphs:
        tile = Image.new("L", (cell_w, cell_h), 0)
        draw = ImageDraw.Draw(tile)
        box = draw.textbbox((0, 0), char, font=font)
        glyph_width, glyph_height = box[2] - box[0], box[3] - box[1]
        x = (cell_w - glyph_width) // 2 - box[0]
        y = (cell_h - glyph_height) // 2 - box[1]
        draw.text((x, y), char, fill=255, font=font)
        atlas.append(np.asarray(tile, dtype=np.float32) / 255.0)
    return np.stack(atlas, axis=0)


@lru_cache(maxsize=32)
def _ranked_glyph_atlas(glyphs: str, cell_w: int, cell_h: int):
    atlas = _glyph_atlas(glyphs, cell_w, cell_h)
    coverage = atlas.mean(axis=(1, 2))
    order = np.argsort(coverage, kind="stable")
    ordered_coverage = coverage[order]
    return (
        "".join(glyphs[index] for index in order),
        atlas[order],
        ordered_coverage,
    )


def _source_luminance(frame: np.ndarray) -> np.ndarray:
    gray = grayscale_frame(frame).astype(np.float32)
    if frame.ndim == 3:
        color = frame[:, :, :3]
        saturation = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)[:, :, 1].astype(np.float32) / 255.0
        value = color.max(axis=2).astype(np.float32)
        # Standard luma makes saturated blues unusually dark; modestly restore
        # chroma brightness without changing neutral backgrounds.
        gray += (value - gray) * saturation * 0.38
    return np.clip(gray, 0, 255).astype(np.uint8)


def _prepare_luminance(gray: np.ndarray, invert: bool = False) -> np.ndarray:
    working = gray.astype(np.float32)
    if invert:
        working = 255.0 - working

    low, high = np.percentile(working, (0.5, 99.5))
    if high - low >= 24:
        working = np.clip((working - low) * (255.0 / (high - low)), 0, 255)
    normalized = working / 255.0
    normalized = np.power(normalized, 0.9)
    return np.clip(normalized * 255.0, 0, 255).astype(np.uint8)


def _coarse_spatial_features(tiles: np.ndarray) -> np.ndarray:
    if tiles.shape[1:] == (4, 4):
        features = tiles.reshape(len(tiles), 16).astype(np.float32, copy=False)
    else:
        features = np.empty((len(tiles), 16), dtype=np.float32)
        for index, tile in enumerate(tiles):
            features[index] = cv2.resize(tile, (4, 4), interpolation=cv2.INTER_AREA).reshape(-1)
    centered = features - features.mean(axis=1, keepdims=True)
    scale = np.sqrt(np.mean(centered * centered, axis=1, keepdims=True))
    return centered / np.maximum(scale, 0.04)


def _edge_orientation_features(spatial: np.ndarray) -> np.ndarray:
    grid = spatial.reshape(-1, 4, 4)
    gx = np.diff(grid, axis=2)[:, :, :3]
    gy = np.diff(grid, axis=1)[:, :3, :]
    gradients_x = np.concatenate(
        (gx.reshape(len(grid), -1), np.zeros_like(gy).reshape(len(grid), -1)),
        axis=1,
    )
    gradients_y = np.concatenate(
        (np.zeros_like(gx).reshape(len(grid), -1), gy.reshape(len(grid), -1)),
        axis=1,
    )

    magnitude = np.hypot(gradients_x, gradients_y)
    angle = np.mod(np.arctan2(gradients_y, gradients_x), np.pi)
    bins = np.minimum((angle * (4.0 / np.pi)).astype(np.intp), 3)
    histogram = np.stack(
        [np.sum(magnitude * (bins == index), axis=1) for index in range(4)],
        axis=1,
    )
    total = histogram.sum(axis=1, keepdims=True)
    return histogram / np.maximum(total, 1e-6)


def render_glyph_image(
    frame: np.ndarray,
    columns: int = 100,
    cell_width: int = 10,
    cell_height: int = 16,
    glyphs: str = DEFAULT_GLYPHS,
    invert: bool = False,
) -> np.ndarray:
    """
    Reconstruct a frame using font glyphs, prioritizing luminance before local shape.

    Structural and edge features only distinguish glyphs near the correct measured
    density, so texture cannot turn a dark subject into an unrelated dense pattern.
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

    source = _prepare_luminance(_source_luminance(frame), invert)
    height, width = source.shape
    rows = max(1, round(columns * height / width * (cell_width / cell_height)))
    output_width = columns * cell_width
    output_height = rows * cell_height
    validate_render_size(output_width, output_height)

    # Work at final cell resolution. Mild local sharpening retains silhouette edges
    # without placing any source pixels in the final glyph image.
    small = cv2.resize(
        source,
        (output_width, output_height),
        interpolation=cv2.INTER_AREA,
    )
    softened = cv2.GaussianBlur(small, (3, 3), 0).astype(np.float32)
    small = np.clip(small.astype(np.float32) + 0.18 * (small - softened), 0, 255).astype(np.uint8)
    patches = (
        small.reshape(rows, cell_height, columns, cell_width)
        .transpose(0, 2, 1, 3)
        .reshape(-1, cell_height, cell_width)
        .astype(np.float32) / 255.0
    )

    _, atlas, coverage = _ranked_glyph_atlas(glyphs, cell_width, cell_height)
    atlas_coarse = _coarse_spatial_features(atlas)
    atlas_edges = _edge_orientation_features(atlas_coarse)
    atlas_contrast = atlas.std(axis=(1, 2))
    atlas_complexity = np.abs(np.diff(atlas, axis=1)).mean(axis=(1, 2)) + np.abs(
        np.diff(atlas, axis=2)
    ).mean(axis=(1, 2))

    target_coverage = patches.mean(axis=(1, 2)) * coverage[-1]
    nearest = np.argmin(
        np.abs(target_coverage[:, None] - coverage[None, :]),
        axis=1,
    )
    candidate_indices = np.clip(
        nearest[:, None] + np.array([-1, 0, 1]),
        0,
        len(coverage) - 1,
    )
    candidate_coverage = coverage[candidate_indices]
    density_step = max(coverage[-1] / max(len(coverage) - 1, 1), 1e-3)
    density_error = np.minimum(
        np.abs(candidate_coverage - target_coverage[:, None]) / density_step,
        2.0,
    )
    tone_score = density_error * density_error

    spatial_patches = cv2.resize(
        small,
        (columns * 4, rows * 4),
        interpolation=cv2.INTER_AREA,
    )
    spatial_patches = (
        spatial_patches.reshape(rows, 4, columns, 4)
        .transpose(0, 2, 1, 3)
        .reshape(-1, 16)
        .astype(np.float32) / 255.0
    )
    patch_spatial = _coarse_spatial_features(spatial_patches.reshape(-1, 4, 4))
    patch_edges = _edge_orientation_features(patch_spatial)
    patch_contrast = patches.std(axis=(1, 2))

    selected = np.empty(len(patches), dtype=np.intp)
    for start in range(0, len(patches), 4096):
        end = min(start + 4096, len(patches))
        indices = candidate_indices[start:end]
        spatial_similarity = np.einsum(
            "bd,bkd->bk",
            patch_spatial[start:end],
            atlas_coarse[indices],
        ) / 16.0
        spatial_score = np.clip(1.0 - spatial_similarity, 0.0, 2.0) / 2.0

        edge_similarity = np.einsum(
            "bd,bkd->bk",
            patch_edges[start:end],
            atlas_edges[indices],
        )
        edge_score = 1.0 - edge_similarity

        contrast_score = np.abs(
            patch_contrast[start:end, None] - atlas_contrast[indices]
        ) / np.maximum(atlas_contrast[indices], 0.1)
        contrast_score = np.clip(contrast_score, 0.0, 1.0)
        complexity_score = atlas_complexity[indices] / max(float(atlas_complexity.max()), 1e-6)

        total_score = (
            0.76 * tone_score[start:end]
            + 0.11 * spatial_score
            + 0.07 * edge_score
            + 0.03 * contrast_score
            + 0.03 * complexity_score
        )
        best_candidate = np.argmin(total_score, axis=1)
        selected[start:end] = np.take_along_axis(
            indices,
            best_candidate[:, None],
            axis=1,
        )[:, 0]

    selected = selected.reshape(rows, columns)
    output = np.zeros((output_height, output_width), dtype=np.uint8)
    for row in range(rows):
        row_tiles = atlas[selected[row]]
        output[row * cell_height:(row + 1) * cell_height] = (
            row_tiles.transpose(1, 0, 2).reshape(cell_height, output_width) * 255
        ).astype(np.uint8)
    return output
