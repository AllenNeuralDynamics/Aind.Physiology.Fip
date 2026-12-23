import dataclasses
import json
import logging
import os
import typing as t
from pathlib import Path

import numpy as np
from aind_behavior_services.session import Session
from contraqctor.contract import Collection, Dataset, Reader, csv, optional
from contraqctor.contract.json import PydanticModel, SoftwareEvents

from aind_physiology_fip import __semver__
from aind_physiology_fip.extra_types import RoiSettings
from aind_physiology_fip.rig import AindPhysioFipRig

logger = logging.getLogger(__name__)


@dataclasses.dataclass
class _FipFrameReaderParams:
    path: Path
    layout: t.Literal["row_major", "column_major"] = "column_major"
    bit_depth: t.Literal[np.uint16, np.uint8, np.float32] = np.uint16
    width: int = 200
    height: int = 200


@dataclasses.dataclass
class FipFrameReader:
    params: _FipFrameReaderParams

    def __post_init__(self):
        self.frame_size_bytes = self.params.width * self.params.height * np.dtype(self.params.bit_depth).itemsize

    def get_frames(self, frame_indices: list[int]) -> list[np.ndarray]:
        file_path = Path(self.params.path)
        if not file_path.exists():
            raise FileNotFoundError(f"File {file_path} does not exist.")
        frames = []
        with open(file_path, "rb") as f:
            for idx in frame_indices:
                f.seek(idx * self.frame_size_bytes)

                frame_data = np.fromfile(f, dtype=self.params.bit_depth, count=self.params.width * self.params.height)

                if self.params.layout == "row_major":
                    frame = frame_data.reshape((self.params.height, self.params.width))
                else:
                    frame = frame_data.reshape((self.params.width, self.params.height)).T
                frames.append(frame)
        return frames

    @property
    def number_of_frames(self) -> int:
        file_path = Path(self.params.path)
        if not file_path.exists():
            raise FileNotFoundError(f"File {file_path} does not exist.")
        file_size = file_path.stat().st_size
        return file_size // self.frame_size_bytes


class FipRawFrame(Reader[FipFrameReader]):
    metadata_file: str | None = None

    def _read(self) -> FipFrameReader:
        frame_file = Path(self.resolved_path)
        if self.metadata_file is None:
            metadata_file = frame_file.with_name(f"{frame_file.stem}_metadata.json")
        else:
            metadata_file = frame_file.parent / self.metadata_file
        if not metadata_file.exists():
            raise FileNotFoundError(f"Metadata file {metadata_file} does not exist.")
        with open(metadata_file, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        width = metadata.get("Width", None)
        height = metadata.get("Height", None)
        if width is None or height is None:
            raise ValueError("Metadata file must contain 'width' and 'height' fields.")
        depth = metadata.get("Depth", None)
        if depth is None:
            raise ValueError("Metadata file must contain 'Depth' field.")

        bit_depth: t.Literal[np.uint16, np.uint8]
        if depth not in ["U8", "U16"]:
            raise ValueError(f"Unsupported depth {depth}. Supported depths are 'U8' and 'U16'.")
        if depth == "U8":
            bit_depth = np.uint8
        elif depth == "U16":
            bit_depth = np.uint16

        return FipFrameReader(
            _FipFrameReaderParams(
                path=frame_file, layout="column_major", bit_depth=bit_depth, width=width, height=height
            )
        )


class FipSoftwareEvents(Collection):
    start_session_time = SoftwareEvents(
        "StartSessionTime.json",
        name="StartSessionTime",
        description="An event emitted at the start of the session. Data contains a UTC timestamp of the session start time.",
    )
    end_session_time = SoftwareEvents(
        "EndSessionTime.json",
        name="EndSessionTime",
        description="An event emitted at the end of the session. Data contains a UTC timestamp of the session end time.",
    )
    annotations = optional(
        SoftwareEvents(
            "Annotations.json",
            name="Annotations",
            description="An event emitted whenever an annotation is made during the session.",
        )
    )
    regions = SoftwareEvents(
        "Regions.json",
        name="Regions",
        description="An event emitted whenever a new region is defined during the session.",
    )
    hardware_qa = optional(
        SoftwareEvents(
            "HardwareQA.json",
            name="HardwareQA",
            description="An event emitted whenever a hardware QA check warning is emitted during the session.",
        )
    )
    light_source_output = SoftwareEvents(
        "LightSourceOutput.json",
        name="LightSourceOutput",
        description="Stores the power of each light source (blue, uv, lime) used during the acquisition, and whether it is calibrated (power in uW) or driven by raw duty cycle (power is the duty cycle fraction, 0-1).",
    )


class FipDataset(Dataset):
    version = __semver__

    raw_green = FipRawFrame("green.bin", description="Green camera channel raw frames.")
    raw_red = FipRawFrame("red.bin", description="Red camera channel raw frames.")
    raw_iso = FipRawFrame("iso.bin", description="Iso camera channel raw frames.")
    background_raw_green = FipRawFrame(
        "background_green.bin",
        metadata_file="green_metadata.json",
        description="Green camera channel raw background frames. This file is optional.",
    )
    background_raw_red = FipRawFrame(
        "background_red.bin",
        metadata_file="red_metadata.json",
        description="Red camera channel raw background frames. This file is optional.",
    )
    background_raw_iso = FipRawFrame(
        "background_iso.bin",
        metadata_file="iso_metadata.json",
        description="Iso camera channel raw background frames. This file is optional.",
    )
    green = csv.Csv(
        "green.csv",
        index="ReferenceTime",
        description="Timeseries of integrated fluorescence for green camera channel.",
    )
    red = csv.Csv(
        "red.csv", index="ReferenceTime", description="Timeseries of integrated fluorescence for red camera channel."
    )
    iso = csv.Csv(
        "iso.csv", index="ReferenceTime", description="Timeseries of integrated fluorescence for iso camera channel."
    )
    background_green = csv.Csv(
        "background_green.csv",
        index="ReferenceTime",
        description="Timeseries of integrated fluorescence for background green camera channel.",
    )
    background_red = csv.Csv(
        "background_red.csv",
        index="ReferenceTime",
        description="Timeseries of integrated fluorescence for background red camera channel.",
    )
    background_iso = csv.Csv(
        "background_iso.csv",
        index="ReferenceTime",
        description="Timeseries of integrated fluorescence for background iso camera channel.",
    )
    camera_green_iso_metadata = csv.Csv(
        "camera_green_iso_metadata.csv",
        index="ReferenceTime",
        description="Metadata for the camera that acquires the iso and green channels",
    )
    camera_red_metadata = csv.Csv(
        "camera_red_metadata.csv",
        index="ReferenceTime",
        description="Metadata for the camera that acquires the red channel",
    )
    regions = PydanticModel(
        "regions.json",
        model=RoiSettings,
        description="Regions of interest used to integrate fluorescence in the raw frames.",
    )
    session_input = PydanticModel(
        "Logs/session_input.json", model=Session, description="Session input parameters for the FIP experiment."
    )
    rig_input = PydanticModel(
        "Logs/rig_input.json", model=AindPhysioFipRig, description="Rig input parameters for the FIP experiment."
    )
    software_events = FipSoftwareEvents(
        "SoftwareEvents",
        name="SoftwareEvents",
        description="Software events generated by the workflow. The timestamps of these events are low precision and should not be used to align to physiology data.",
    )


def dataset(root: os.PathLike) -> FipDataset:
    return FipDataset(root, name="fip")


def render_dataset() -> str:
    """Render the declared data contract for the documentation."""
    from contraqctor.contract import describe_contract
    from contraqctor.contract.render import to_html

    return to_html(describe_contract(FipDataset))
