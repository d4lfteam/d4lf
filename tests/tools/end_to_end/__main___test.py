import sys

import pytest

if sys.platform != "win32":
    pytest.skip("The end-to-end benchmark requires Windows", allow_module_level=True)

from src.tools.end_to_end.__main__ import count, nearest_rank


def test_p95_uses_the_nearest_rank():
    assert nearest_rank([float(value) for value in range(20, 0, -1)], 95) == 19
    assert nearest_rank([3.0], 95) == 3


def test_count_groups_marks():
    assert count({(0, 0): "junk", (1, 0): "unmarked", (2, 0): "junk"}) == {"junk": 2, "unmarked": 1}
