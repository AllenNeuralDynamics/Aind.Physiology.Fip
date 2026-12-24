import dataclasses
import json
import logging
import typing as t
from pathlib import Path

import numpy as np
from aind_behavior_services.session import Session
from contraqctor.contract import (
    Collection,
    ContractVersions,
    Dataset,
    Metadata,
    Paths,
    Reader,
    VersionRange,
    csv,
    optional,
)
from contraqctor.contract.json import PydanticModel, SoftwareEvents

from aind_physiology_fip import __semver__
from aind_physiology_fip.extra_types import RoiSettings
from aind_physiology_fip.rig import AindPhysioFipRig
from aind_physiology_fip.task_logic import AindPhysioFipTaskLogic

logger = logging.getLogger(__name__)


_DTYPES: dict[str, type[np.unsignedinteger]] = {"U8": np.uint8, "U16": np.uint16}
"""Numpy type of each ``Depth`` value of a raw frame metadata file."""


@dataclasses.dataclass(frozen=True)
class FipFrames:
    """Lazy access to the frames of a raw FIP ``.bin`` file."""

    path: Path
    width: int
    height: int
    dtype: type[np.unsignedinteger] = np.uint16
    layout: t.Literal["row_major", "column_major"] = "column_major"

    @property
    def frame_size_bytes(self) -> int:
        return self.width * self.height * np.dtype(self.dtype).itemsize

    @property
    def number_of_frames(self) -> int:
        if not self.path.exists():
            raise FileNotFoundError(f"File {self.path} does not exist.")
        return self.path.stat().st_size // self.frame_size_bytes

    def get_frames(self, frame_indices: list[int]) -> list[np.ndarray]:
        if not self.path.exists():
            raise FileNotFoundError(f"File {self.path} does not exist.")
        frames = []
        with open(self.path, "rb") as f:
            for idx in frame_indices:
                f.seek(idx * self.frame_size_bytes)
                frame_data = np.fromfile(f, dtype=self.dtype, count=self.width * self.height)
                if self.layout == "row_major":
                    frame = frame_data.reshape((self.height, self.width))
                else:
                    frame = frame_data.reshape((self.width, self.height)).T
                frames.append(frame)
        return frames


class FipRawFrame(Reader[FipFrames]):
    """Raw frames of one camera channel, described by the ``<stem>_metadata.json`` next to the file."""

    metadata_file: str | None = None

    def _read(self) -> FipFrames:
        frame_file = Path(self.resolved_path)
        if self.metadata_file is None:
            metadata_file = frame_file.with_name(f"{frame_file.stem}_metadata.json")
        else:
            metadata_file = frame_file.parent / self.metadata_file
        if not metadata_file.exists():
            raise FileNotFoundError(f"Metadata file {metadata_file} does not exist.")
        with open(metadata_file, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        width = metadata.get("Width")
        height = metadata.get("Height")
        if width is None or height is None:
            raise ValueError("Metadata file must contain 'Width' and 'Height' fields.")
        depth = metadata.get("Depth")
        if depth not in _DTYPES:
            raise ValueError(f"Unsupported depth {depth!r}. Supported depths are {sorted(_DTYPES)}.")
        return FipFrames(path=frame_file, width=width, height=height, dtype=_DTYPES[depth])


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
    metadata = Metadata(
        "Logs",
        session=Session,
        rig=AindPhysioFipRig,
        task=AindPhysioFipTaskLogic,
        task_path=Paths("task_output.json", "task_input.json"),
        description="Session, rig and task logic of the acquisition (the *_output.json files, else *_input.json).",
    )
    software_events = FipSoftwareEvents(
        "SoftwareEvents",
        name="SoftwareEvents",
        description="Software events generated by the workflow. The timestamps of these events are low precision and should not be used to align to physiology data.",
    )


versions = ContractVersions(
    VersionRange(">=0.5", FipDataset),
    VersionRange("<0.5", FipDataset, best_effort="no dedicated contract; loaded with the current contract"),
)
"""Contract registry: the version is read from the session's task file (sessions without one use the latest)."""

dataset = versions.open
