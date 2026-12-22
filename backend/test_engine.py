import numpy as np
import pytest

from engine.media import reconstruct_frame


def sample_frame(height=64, width=96):
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, width // 4:3 * width // 4] = 220
    frame[height // 4:3 * height // 4, width // 2:] = 110
    return frame


@pytest.mark.parametrize("mode", ["ascii", "binary"])
def test_reconstruction_is_monochrome_and_keeps_source_aspect(mode):
    frame = sample_frame()
    output = reconstruct_frame(frame, mode=mode, columns=32)

    assert output.ndim == 2
    assert output.dtype == np.uint8
    assert output.min() == 0
    assert output.max() == 255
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
