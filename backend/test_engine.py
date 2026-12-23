import cv2
import numpy as np
import pytest

from engine.glyph_renderer import (
    DEFAULT_GLYPHS,
    _edge_orientation_features,
    _prepare_luminance,
    _ranked_glyph_atlas,
    _source_luminance,
    render_glyph_image,
)
from engine.media import reconstruct_frame


def sample_frame(height=64, width=96):
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, width // 4:3 * width // 4] = 220
    frame[height // 4:3 * height // 4, width // 2:] = 110
    return frame


def cell_density(output, columns, cell_width=10, cell_height=16):
    rows = output.shape[0] // cell_height
    return output.reshape(rows, cell_height, columns, cell_width).mean(axis=(1, 3)) / 255.0


def silhouette_iou(frame, subject_mask, columns, dark_subject):
    output = render_glyph_image(frame, columns=columns)
    density = cell_density(output, columns)
    mask = cv2.resize(
        subject_mask.astype(np.float32),
        (columns, density.shape[0]),
        interpolation=cv2.INTER_AREA,
    )
    subject_cells = mask > 0.9
    background_cells = mask < 0.1
    assert subject_cells.any() and background_cells.any()

    subject_density = density[subject_cells].mean()
    background_density = density[background_cells].mean()
    assert (
        subject_density < background_density
        if dark_subject
        else subject_density > background_density
    )

    cutoff = (subject_density + background_density) / 2
    predicted = density < cutoff if dark_subject else density > cutoff
    truth = mask > 0.5
    intersection = np.logical_and(predicted, truth).sum()
    union = np.logical_or(predicted, truth).sum()
    return intersection / union


def dark_circle_scene():
    frame = np.full((240, 360, 3), 255, dtype=np.uint8)
    mask = np.zeros((240, 360), dtype=np.uint8)
    cv2.circle(frame, (180, 120), 72, (0, 0, 0), -1)
    cv2.circle(mask, (180, 120), 72, 1, -1)
    return frame, mask


def white_object_scene():
    frame = np.zeros((240, 360, 3), dtype=np.uint8)
    mask = np.zeros((240, 360), dtype=np.uint8)
    cv2.ellipse(frame, (180, 120), (105, 72), 0, 0, 360, (255, 255, 255), -1)
    cv2.ellipse(mask, (180, 120), (105, 72), 0, 0, 360, 1, -1)
    return frame, mask


def blue_cap_scene():
    height, width = 240, 360
    frame = np.full((height, width, 3), 255, dtype=np.uint8)
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.ellipse(mask, (180, 112), (133, 82), 0, 180, 360, 1, -1)
    cv2.fillPoly(mask, [np.array([[48, 116], [311, 116], [356, 173], [36, 173]])], 1)

    yy, xx = np.mgrid[:height, :width]
    blue = np.zeros_like(frame)
    blue[:, :, 0] = np.clip(174 + yy * 0.22 + xx * 0.06, 0, 255)
    blue[:, :, 1] = np.clip(45 + yy * 0.12, 0, 255)
    blue[:, :, 2] = np.clip(18 + yy * 0.08, 0, 255)
    frame[mask > 0] = blue[mask > 0]
    cv2.line(frame, (180, 36), (180, 113), (215, 120, 55), 2)
    cv2.line(frame, (74, 130), (284, 130), (150, 43, 20), 2)
    return frame, mask


@pytest.mark.parametrize("mode", ["ascii", "binary"])
def test_reconstruction_is_monochrome_and_keeps_source_aspect(mode):
    frame = sample_frame()
    output = reconstruct_frame(frame, mode=mode, columns=32)

    assert output.ndim == 2
    assert output.dtype == np.uint8
    assert output.min() == 0
    if mode == "ascii":
        assert output.max() == 255
    else:
        # OpenCV LINE_AA intentionally gives small 0/1 glyphs smoothed edges;
        # visible intermediate gray levels are expected, not a rendering defect.
        assert 0 < output.max() <= 255
        assert np.count_nonzero(output) > 0
        assert np.unique(output).size > 2
    assert output.shape[1] > 0 and output.shape[0] > 0
    assert abs(output.shape[1] / output.shape[0] - frame.shape[1] / frame.shape[0]) < 0.12


@pytest.mark.parametrize("mode", ["ascii", "binary"])
def test_inversion_changes_reconstruction(mode):
    frame = sample_frame()
    normal = reconstruct_frame(frame, mode=mode, columns=32)
    inverted = reconstruct_frame(frame, mode=mode, columns=32, invert=True)

    assert not np.array_equal(normal, inverted)


def test_binary_output_uses_expected_character_cell_width():
    output = reconstruct_frame(sample_frame(48, 64), mode="binary", columns=20)
    assert output.shape[1] == 20 * 4 * 5


@pytest.mark.parametrize(
    ("mode", "columns", "threshold"),
    [
        ("ascii", 0, 127),
        ("ascii", 301, 127),
        ("binary", 24, -1),
        ("binary", 24, 256),
    ],
)
def test_invalid_render_parameters_raise(mode, columns, threshold):
    with pytest.raises(ValueError):
        reconstruct_frame(sample_frame(), mode=mode, columns=columns, threshold=threshold)


@pytest.mark.parametrize(
    "frame",
    [
        np.empty((0, 0), dtype=np.uint8),
        np.zeros((2, 2), dtype=np.float32),
        np.zeros((2, 2, 2), dtype=np.uint8),
    ],
)
def test_invalid_frames_raise(frame):
    with pytest.raises(ValueError):
        reconstruct_frame(frame)


def test_unknown_mode_raises():
    with pytest.raises(ValueError, match="mode must be ascii or binary"):
        reconstruct_frame(sample_frame(), mode="unknown")


def test_oversized_render_is_rejected():
    with pytest.raises(ValueError, match="output would be too large"):
        reconstruct_frame(np.zeros((5000, 100, 3), dtype=np.uint8), columns=300)


def test_glyph_tonal_ramp_is_sorted_by_actual_font_coverage():
    ranked_glyphs, atlas, coverage = _ranked_glyph_atlas(DEFAULT_GLYPHS, 10, 16)

    assert ranked_glyphs[0] == " "
    assert len(set(ranked_glyphs)) == len(ranked_glyphs)
    assert np.all(np.diff(coverage) >= 0)
    assert np.allclose(coverage, atlas.mean(axis=(1, 2)))
    assert coverage[-1] > coverage[0]


@pytest.mark.parametrize("columns", [52, 80, 120])
def test_ascii_preserves_dark_subject_silhouette_across_resolutions(columns):
    frame, mask = dark_circle_scene()
    assert silhouette_iou(frame, mask, columns, dark_subject=True) > 0.94


def test_ascii_inversion_reverses_subject_and_background_density():
    frame, mask = dark_circle_scene()
    normal = cell_density(render_glyph_image(frame, columns=52), 52)
    inverted = cell_density(render_glyph_image(frame, columns=52, invert=True), 52)
    mask = cv2.resize(mask.astype(np.float32), (52, normal.shape[0]), interpolation=cv2.INTER_AREA)
    subject = mask > 0.9
    background = mask < 0.1

    assert normal[subject].mean() < normal[background].mean()
    assert inverted[subject].mean() > inverted[background].mean()


@pytest.mark.parametrize("columns", [52, 80, 120])
def test_ascii_preserves_white_subject_silhouette_across_resolutions(columns):
    frame, mask = white_object_scene()
    assert silhouette_iou(frame, mask, columns, dark_subject=False) > 0.94


@pytest.mark.parametrize("columns", [52, 80, 120])
def test_saturated_blue_cap_stays_distinct_from_white_background(columns):
    frame, mask = blue_cap_scene()
    assert silhouette_iou(frame, mask, columns, dark_subject=True) > 0.9


def test_landscape_tones_separate_sky_mountains_and_foreground():
    height, width = 240, 360
    frame = np.full((height, width, 3), (205, 190, 160), dtype=np.uint8)
    cv2.fillPoly(
        frame,
        [np.array([[0, 145], [65, 72], [145, 153], [232, 60], [359, 143], [359, 239], [0, 239]])],
        (85, 100, 115),
    )
    cv2.rectangle(frame, (0, 184), (359, 239), (22, 65, 34), -1)
    density = cell_density(render_glyph_image(frame, columns=80), 80)

    assert density[:5].mean() > density[7:11].mean() > density[-3:].mean()


def test_detailed_scene_retains_local_highlights_shadows_and_tonal_order():
    height, width = 240, 360
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    gradient = np.tile(np.linspace(45, 205, width, dtype=np.uint8), (height, 1))
    frame[:] = gradient[:, :, None]
    cv2.ellipse(frame, (180, 125), (85, 65), 0, 0, 360, (105, 105, 105), -1)
    cv2.ellipse(frame, (157, 105), (27, 21), 0, 0, 360, (240, 240, 240), -1)
    cv2.ellipse(frame, (205, 158), (48, 13), -12, 0, 360, (28, 28, 28), -1)

    output = render_glyph_image(frame, columns=80)
    density = cell_density(output, 80)
    expected = _prepare_luminance(_source_luminance(frame))
    expected = cv2.resize(expected, (output.shape[1], output.shape[0]), interpolation=cv2.INTER_AREA)
    rows = density.shape[0]
    expected = expected.reshape(rows, 16, 80, 10).mean(axis=(1, 3)) / 255.0
    correlation = np.corrcoef(expected.ravel(), density.ravel())[0, 1]

    assert np.isfinite(correlation)
    assert correlation > 0.9
    assert density.max() > density.min() + 0.1


def test_edge_orientation_features_distinguish_horizontal_and_vertical_edges():
    patterns = np.zeros((2, 4, 4), dtype=np.float32)
    patterns[0, :, 2:] = 1.0
    patterns[1, 2:, :] = 1.0
    features = _edge_orientation_features(patterns.reshape(2, 16))

    assert features[0, 0] > features[0, 2]
    assert features[1, 2] > features[1, 0]
    assert not np.allclose(features[0], features[1])
