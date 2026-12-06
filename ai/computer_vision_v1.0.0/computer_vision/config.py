from pathlib import Path
from dataclasses import dataclass
from typing import Any
import hashlib
import json
import yaml


@dataclass(frozen=True)
class PipelineConfiguration:

    root: Path
    config_dir: Path
    model_path: Path

    model_config: dict[str, Any]
    video_config: dict[str, Any]
    tracker_config: dict[str, Any]
    association_config: dict[str, Any]
    temporal_config: dict[str, Any]
    incident_config: dict[str, Any]

    class_names: dict[int, str]

    model_sha256: str
    configuration_sha256: str


def sha256_file(path):

    path = Path(path)

    digest = hashlib.sha256()

    with path.open("rb") as stream:

        for block in iter(
            lambda: stream.read(1024 * 1024),
            b""
        ):

            digest.update(block)

    return digest.hexdigest()


def read_json(path):

    with Path(path).open(
        encoding="utf-8"
    ) as stream:

        return json.load(stream)


def read_yaml(path):

    with Path(path).open(
        encoding="utf-8"
    ) as stream:

        return yaml.safe_load(stream)


def load_configuration(
    package_root,
    model_path=None,
    config_dir=None
):

    root = Path(package_root).resolve()

    configs = (
        Path(config_dir).resolve()
        if config_dir is not None
        else root / "configs"
    )

    model_file = (
        Path(model_path).resolve()
        if model_path is not None
        else root / "models"
        / "ppe_yolo11n_exp04_v1.0.0.pt"
    )

    if not model_file.is_file():

        raise FileNotFoundError(model_file)

    model_config_path = (
        configs
        / "final_model_config_v1.0.0.json"
    )

    model_config = read_json(
        model_config_path
    )

    video_config = read_json(
        configs
        / "video_pipeline_config_v1.0.0.json"
    )

    tracker_config = read_yaml(
        configs
        / "bytetrack_person_v1.0.0.yaml"
    )

    association_config = read_json(
        configs
        / "ppe_association_v1.0.0.json"
    )

    temporal_config = read_json(
        configs
        / "temporal_verification_v1.0.0.json"
    )

    incident_config = read_json(
        configs
        / "incident_management_v1.0.0.json"
    )

    class_names = {

        int(key): value

        for key, value
        in model_config["classes"].items()
    }

    video_config["class_thresholds"] = {

        int(key): float(value)

        for key, value
        in video_config[
            "class_thresholds"
        ].items()
    }

    expected_classes = {
        0: "helmet",
        1: "no-helmet",
        2: "no-vest",
        3: "person",
        4: "vest"
    }

    if class_names != expected_classes:

        raise ValueError(
            "Invalid model class mapping."
        )

    model_sha256 = sha256_file(
        model_file
    )

    if model_sha256 != model_config[
        "model"
    ]["sha256"]:

        raise ValueError(
            "Model SHA256 verification failed."
        )

    if model_config["model"]["id"] != "EXP04":

        raise ValueError(
            "Unexpected model identifier."
        )

    if model_config[
        "configuration_version"
    ] != "1.0.0":

        raise ValueError(
            "Unexpected configuration version."
        )

    if not model_config["decision"][
        "thresholds_frozen"
    ]:

        raise ValueError(
            "Violation thresholds are not frozen."
        )

    if model_config["decision"][
        "production_approved"
    ]:

        raise ValueError(
            "Unexpected production approval."
        )

    frozen_thresholds = model_config[
        "violation_thresholds"
    ]

    if video_config["class_thresholds"][1] != (
        frozen_thresholds[
            "no-helmet"
        ]["candidate"]
    ):

        raise ValueError(
            "No-helmet threshold mismatch."
        )

    if video_config["class_thresholds"][2] != (
        frozen_thresholds[
            "no-vest"
        ]["candidate"]
    ):

        raise ValueError(
            "No-vest threshold mismatch."
        )

    if video_config[
        "no_helmet_high_confidence"
    ] != frozen_thresholds[
        "no-helmet"
    ]["high_confidence"]:

        raise ValueError(
            "High-confidence threshold mismatch."
        )

    inference_config = model_config[
        "inference"
    ]

    for key in [
        "imgsz",
        "minimum_confidence",
        "nms_iou",
        "max_det",
        "agnostic_nms"
    ]:

        if video_config[key] != inference_config[key]:

            raise ValueError(
                f"Inference configuration mismatch: {key}"
            )

    for config in [
        video_config,
        temporal_config,
        incident_config
    ]:

        if config.get("automatic_alerts") is not False:

            raise ValueError(
                "Automatic alerts must remain disabled."
            )

        if config.get("system_mode") != (
            "experimental_human_supervised"
        ):

            raise ValueError(
                "Invalid system mode."
            )

    for config in [
        temporal_config,
        incident_config
    ]:

        if config.get(
            "human_review_required"
        ) is not True:

            raise ValueError(
                "Human review must remain enabled."
            )

    if incident_config.get(
        "automatic_confirmation"
    ) is not False:

        raise ValueError(
            "Automatic confirmation must remain disabled."
        )

    configuration_sha256 = sha256_file(
        model_config_path
    )

    evaluation_path = (
        root / "reports"
        / "final_evaluation_summary.json"
    )

    evaluation = read_json(
        evaluation_path
    )

    if evaluation["checkpoint_sha256"] != model_sha256:

        raise ValueError(
            "Evaluation checkpoint hash mismatch."
        )

    if evaluation["configuration_sha256"] != configuration_sha256:

        raise ValueError(
            "Evaluation configuration hash mismatch."
        )

    acceptance = evaluation["acceptance"]

    if acceptance["production_approved"]:

        raise ValueError(
            "Unexpected production approval."
        )

    if not acceptance["human_review_required"]:

        raise ValueError(
            "Human review required."
        )

    if not acceptance["prototype_integration_allowed"]:

        raise ValueError(
            "Prototype integration is not authorized."
        )

    return PipelineConfiguration(

        root=root,

        config_dir=configs,

        model_path=model_file,

        model_config=model_config,

        video_config=video_config,

        tracker_config=tracker_config,

        association_config=association_config,

        temporal_config=temporal_config,

        incident_config=incident_config,

        class_names=class_names,

        model_sha256=model_sha256,

        configuration_sha256=configuration_sha256
    )
