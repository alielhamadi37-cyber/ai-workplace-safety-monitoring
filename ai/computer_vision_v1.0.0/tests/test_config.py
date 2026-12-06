import json
import shutil

import pytest

from computer_vision.config import (
    load_configuration,
    sha256_file
)


EXPECTED_MODEL_HASH = (
    "1151a7a70dc658f19b4745d5b43fd6e7d"
    "3acf0878ef9385b8e43fda348de364d"
)


def test_model_exists(configuration):

    assert configuration.model_path.is_file()


def test_frozen_model_hash(configuration):

    assert configuration.model_sha256 == EXPECTED_MODEL_HASH

    assert sha256_file(
        configuration.model_path
    ) == EXPECTED_MODEL_HASH


def test_class_mapping(configuration):

    assert configuration.class_names == {
        0: "helmet",
        1: "no-helmet",
        2: "no-vest",
        3: "person",
        4: "vest"
    }


def test_inference_resolution(configuration):

    assert configuration.video_config["imgsz"] == 960


def test_processing_frequency(configuration):

    assert configuration.video_config["processing_fps"] == 5.0


def test_frozen_violation_thresholds(configuration):

    thresholds = configuration.video_config["class_thresholds"]

    assert thresholds[1] == 0.06

    assert thresholds[2] == 0.13

    assert configuration.video_config[
        "no_helmet_high_confidence"
    ] == 0.29


def test_human_review_required(configuration):

    assert configuration.incident_config[
        "human_review_required"
    ] is True


def test_automatic_alerts_disabled(configuration):

    assert configuration.incident_config[
        "automatic_alerts"
    ] is False


def test_automatic_confirmation_disabled(configuration):

    assert configuration.incident_config[
        "automatic_confirmation"
    ] is False


def test_missing_checkpoint_rejected(package_root, tmp_path):

    with pytest.raises(FileNotFoundError):

        load_configuration(
            package_root,
            model_path=tmp_path / "missing.pt"
        )


def test_corrupted_checkpoint_rejected(
    package_root,
    configuration,
    tmp_path
):

    corrupted_model = tmp_path / "corrupted.pt"

    shutil.copy2(
        configuration.model_path,
        corrupted_model
    )

    with corrupted_model.open("ab") as stream:

        stream.write(b"corruption_test")

    with pytest.raises(ValueError):

        load_configuration(
            package_root,
            model_path=corrupted_model
        )


def test_modified_threshold_rejected(package_root, tmp_path):

    config_dir = tmp_path / "configs"

    shutil.copytree(
        package_root / "configs",
        config_dir
    )

    path = config_dir / "video_pipeline_config_v1.0.0.json"

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    data["class_thresholds"]["1"] = 0.99

    path.write_text(
        json.dumps(data),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):

        load_configuration(
            package_root,
            config_dir=config_dir
        )


def test_automatic_alerts_cannot_be_enabled(
    package_root,
    tmp_path
):

    config_dir = tmp_path / "configs"

    shutil.copytree(
        package_root / "configs",
        config_dir
    )

    path = config_dir / "incident_management_v1.0.0.json"

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    data["automatic_alerts"] = True

    path.write_text(
        json.dumps(data),
        encoding="utf-8"
    )

    with pytest.raises(ValueError):

        load_configuration(
            package_root,
            config_dir=config_dir
        )
