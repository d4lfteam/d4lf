import numpy as np
import pytest

from src.perception.matching import SearchArgs, SearchResult


@pytest.mark.parametrize("supply_image", [True, False])
def test_search_captures_only_when_no_image_is_supplied(mocker, supply_image) -> None:
    image = np.zeros((2, 2, 3), dtype=np.uint8)
    grab = mocker.patch("src.perception.matching.query.Cam.grab", return_value=image)
    search = mocker.patch("src.perception.matching.query.search", return_value=SearchResult())

    SearchArgs(ref=image).detect(image if supply_image else None)

    assert search.call_args.kwargs["inp_img"] is image
    assert grab.call_count == int(not supply_image)
