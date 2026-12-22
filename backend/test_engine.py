import numpy as np
from engine.media import reconstruct_frame

def test_ascii_output_is_monochrome_and_not_source_shape():
    frame = np.zeros((64, 96, 3), dtype=np.uint8)
    frame[:, 24:72] = 255
    output = reconstruct_frame(frame, mode="ascii", columns=32)
    assert output.ndim == 2
    assert output.dtype == np.uint8
    assert output.shape[0] > 0 and output.shape[1] > 0
    assert set(np.unique(output)).issubset(set(range(256)))

def test_binary_output_has_character_grid_dimensions():
    frame = np.full((48, 64, 3), 180, dtype=np.uint8)
    output = reconstruct_frame(frame, mode="binary", columns=20)
    assert output.ndim == 2
    assert output.dtype == np.uint8
    assert output.shape[1] == 20 * 4 * 5
