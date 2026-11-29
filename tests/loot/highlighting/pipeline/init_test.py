from src.loot.highlighting import pipeline


def test_highlighting_pipeline_public_interface() -> None:
    expected = [
        "FilterEvaluation",
        "FilterOutcome",
        "ItemRoi",
        "MarkerLocationResult",
        "Point",
        "RenderCommand",
        "TargetCenterSelection",
        "TooltipConfirmation",
        "TooltipConfirmationStatus",
        "as_item_roi",
        "classify_filter_outcome",
        "confirm_stable_tooltip",
        "locate_markers_with_retry",
        "select_target_center",
    ]

    assert pipeline.__all__ == expected
    assert all(hasattr(pipeline, name) for name in expected)
