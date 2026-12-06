import sys

from pathlib import Path

import pytest


PACKAGE_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PACKAGE_ROOT))


from computer_vision.config import load_configuration
from computer_vision.association import build_associator
from computer_vision.temporal_verifier import TemporalPPEVerifier
from computer_vision.incident_manager import IncidentManager


@pytest.fixture(scope="session")
def package_root():

    return PACKAGE_ROOT


@pytest.fixture
def configuration(package_root):

    return load_configuration(package_root)


@pytest.fixture
def associator(configuration):

    return build_associator(
        configuration.association_config
    )


@pytest.fixture
def verifier(configuration):

    return TemporalPPEVerifier(
        configuration.temporal_config
    )


@pytest.fixture
def incident_manager(configuration):

    return IncidentManager(
        config=configuration.incident_config,
        source_video="synthetic_pytest",
        session_id="synthetic_pytest_session"
    )


@pytest.fixture
def worker():

    return {
        "track_id": 1,
        "class_id": 3,
        "class": "person",
        "confidence": 0.95,
        "bbox": [100, 100, 300, 500]
    }


@pytest.fixture
def helmet_detection():

    return {
        "class_id": 0,
        "class": "helmet",
        "confidence": 0.95,
        "bbox": [160, 110, 240, 165],
        "evidence_level": "standard"
    }


@pytest.fixture
def no_helmet_detection():

    return {
        "class_id": 1,
        "class": "no-helmet",
        "confidence": 0.85,
        "bbox": [160, 110, 240, 165],
        "evidence_level": "high_confidence"
    }


@pytest.fixture
def vest_detection():

    return {
        "class_id": 4,
        "class": "vest",
        "confidence": 0.95,
        "bbox": [135, 205, 265, 350],
        "evidence_level": "standard"
    }
