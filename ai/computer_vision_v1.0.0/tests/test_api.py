import numpy as np
import pytest

from computer_vision import PPEPipeline
from computer_vision.detector import resolve_device


@pytest.fixture(scope="module")
def pipeline(package_root, tmp_path_factory):

    return PPEPipeline(
        package_root=package_root,
        device="cpu",
        output_dir=tmp_path_factory.mktemp("ppe_runs")
    )


def test_cpu_device_selection():

    assert resolve_device("cpu") == "cpu"


def test_invalid_device_rejected():

    with pytest.raises(ValueError):

        resolve_device("invalid_device")


def test_model_information(pipeline):

    info = pipeline.model_info()

    assert info["model_id"] == "EXP04"

    assert info["model_version"] == "1.0.0"

    assert info["inference_resolution"] == 960


def test_prototype_safety_restrictions(pipeline):

    info = pipeline.model_info()

    assert info["human_review_required"] is True

    assert info["automatic_alerts"] is False

    assert info["automatic_confirmation"] is False

    assert info["production_approved"] is False


def test_configuration_isolation(pipeline):

    external = pipeline.configuration

    external.video_config[
        "class_thresholds"
    ][1] = 0.99

    assert pipeline.configuration.video_config[
        "class_thresholds"
    ][1] == 0.06


def test_none_frame_rejected(pipeline):

    with pytest.raises(ValueError):

        pipeline.detect(None)


def test_grayscale_frame_rejected(pipeline):

    with pytest.raises(ValueError):

        pipeline.detect(
            np.zeros(
                (100, 100),
                dtype=np.uint8
            )
        )


def test_empty_frame_rejected(pipeline):

    with pytest.raises(ValueError):

        pipeline.detect(
            np.zeros(
                (0, 0, 3),
                dtype=np.uint8
            )
        )


def test_missing_video_rejected(pipeline, tmp_path):

    with pytest.raises(FileNotFoundError):

        pipeline.process_video(
            tmp_path / "missing.mp4"
        )


@pytest.mark.parametrize(
    "fps",
    [0, -1, 61, float("nan"), float("inf")]
)
def test_invalid_processing_fps(
    pipeline,
    tmp_path,
    fps
):

    placeholder = tmp_path / "placeholder.mp4"

    placeholder.touch()

    with pytest.raises(ValueError):

        pipeline.process_video(
            placeholder,
            processing_fps=fps
        )
