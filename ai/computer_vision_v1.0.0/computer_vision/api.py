"""Public computer vision pipeline interface."""

from pathlib import Path
from copy import deepcopy
from threading import RLock
from math import isfinite

from .config import (
    load_configuration,
    sha256_file
)

from .detector import build_detector
from .association import build_associator
from .pipeline import build_video_processor


_PROCESSING_LOCK = RLock()


class PPEPipeline:

    def __init__(
        self,
        package_root=None,
        config_dir=None,
        model_path=None,
        device="auto",
        output_dir=None
    ):

        if package_root is None:

            package_root = (
                Path(__file__)
                .resolve()
                .parents[1]
            )

        self._configuration = load_configuration(
            package_root=package_root,
            model_path=model_path,
            config_dir=config_dir
        )

        self._output_dir = (

            Path(output_dir).resolve()

            if output_dir is not None

            else self._configuration.root / "runs"
        )

        self._output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        self._detector, self._device = build_detector(
            self._configuration,
            device=device
        )

        self._associator = build_associator(
            self._configuration.association_config
        )

        self._processor = build_video_processor(
            configuration=self._configuration,
            detector=self._detector,
            associator=self._associator,
            device=self._device,
            output_dir=self._output_dir
        )


    @property
    def configuration(self):

        return deepcopy(
            self._configuration
        )


    @property
    def device(self):

        return self._device


    @property
    def output_dir(self):

        return self._output_dir


    def model_info(self):

        return {
            "model_id":
                self._configuration.model_config[
                    "model"
                ]["id"],

            "model_version": "1.0.0",

            "model_sha256":
                self._configuration.model_sha256,

            "configuration_sha256":
                self._configuration.configuration_sha256,

            "class_names":
                deepcopy(
                    self._configuration.class_names
                ),

            "inference_resolution":
                self._configuration.video_config["imgsz"],

            "device":
                str(self._device),

            "system_mode":
                "experimental_human_supervised",

            "human_review_required": True,

            "automatic_alerts": False,

            "automatic_confirmation": False,

            "production_approved": False
        }


    def detect(self, frame):

        if frame is None:

            raise ValueError(
                "Input frame cannot be None."
            )

        if frame.ndim != 3 or frame.shape[2] != 3:

            raise ValueError(
                "Expected a three-channel BGR image."
            )

        if frame.size == 0:

            raise ValueError(
                "Input frame is empty."
            )

        with _PROCESSING_LOCK:

            return self._detector(frame)


    def process_video(
        self,
        video_path,
        processing_fps=None,
        save_video=True
    ):

        video_path = Path(
            video_path
        ).resolve()

        if not video_path.is_file():

            raise FileNotFoundError(
                video_path
            )

        if processing_fps is None:

            processing_fps = (
                self._configuration.video_config[
                    "processing_fps"
                ]
            )

        processing_fps = float(
            processing_fps
        )

        if not isfinite(processing_fps):

            raise ValueError(
                "Processing FPS must be finite."
            )

        if not 0 < processing_fps <= 60:

            raise ValueError(
                "Invalid processing FPS."
            )

        if sha256_file(
            self._configuration.model_path
        ) != self._configuration.model_sha256:

            raise RuntimeError(
                "Model checkpoint integrity changed."
            )

        with _PROCESSING_LOCK:

            result = self._processor(
                video_path=video_path,
                processing_fps=processing_fps,
                save_video=save_video
            )

        return result
