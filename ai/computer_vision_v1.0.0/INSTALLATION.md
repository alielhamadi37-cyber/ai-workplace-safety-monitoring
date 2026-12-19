# Installation Guide

## Computer Vision Package v1.0.0

### Reference validation environment

- Python 3.13.16
- Ultralytics 8.4.220
- PyTorch 2.14.1+cu130
- Torchvision 0.29.1+cu130
- CUDA 13.0
- Tesla T4
- OpenCV runtime 4.14.0

The reference environment is recorded in
environment_snapshot.json.

## 1. Extract the deployment archive

Keep the following directories together:

- computer_vision/
- configs/
- models/
- fixtures/
- reports/
- tests/

The configuration loader expects these assets.

## 2. Create a virtual environment

Linux/macOS:

    python -m venv .venv
    source .venv/bin/activate

Windows PowerShell:

    python -m venv .venv
    .venv\Scripts\Activate.ps1

## 3. Install PyTorch

Select a PyTorch and torchvision installation compatible
with your operating system, Python version and hardware.

Use the official installation selector:

https://pytorch.org/get-started/locally/

CPU execution is supported by the package interface.
The measured video throughput is based on a Tesla T4 GPU.

## 4. Install application dependencies

    python -m pip install --upgrade pip
    python -m pip install -r requirements-dev.txt
    python -m pip check

Install only one OpenCV distribution.

The original Colab environment contained multiple OpenCV
distributions sharing the cv2 namespace. Do not reproduce
that conflict deliberately.

## 5. Verify the installation

From the extracted package root:

    python -m pytest tests -q

Expected reference result:

    49 passed

## 6. Execute a demonstration

    python demo.py --video /path/to/video.mp4 --device auto

For CPU:

    python demo.py --video /path/to/video.mp4 --device cpu

For an NVIDIA GPU:

    python demo.py --video /path/to/video.mp4 --device 0

## 7. Optional video conversion

FFmpeg is required only when converting annotated output
videos to a browser-compatible H.264 format.

## Compatibility limitations

The package passed independent subprocess validation
inside the reference Colab environment.

Installation in a completely clean environment and on
other operating systems has not yet been verified.

Dependency compatibility must therefore be checked
before integration.

## Safety restrictions

This software is an experimental, human-supervised
prototype. It is not approved for autonomous workplace
safety monitoring or enforcement.
