from enum import IntFlag
from typing import Annotated, Literal

from aind_behavior_services import rig
from aind_behavior_services.common import Point2f
from aind_behavior_services.rig import harp
from pydantic import BaseModel, Field

from . import __semver__


class ZmqConnection(BaseModel):
    """ZeroMQ connection settings."""

    connection_string: str = Field(
        default="@tcp://localhost:5556", description="The connection string for the ZMQ socket."
    )
    topic: str = Field(default="")


class FipCamera(rig.Device):
    """Camera device configuration for FIP photometry system."""

    device_type: Literal["FipCamera"] = "FipCamera"
    serial_number: str = Field(description="Camera serial number")
    gain: float = Field(default=0, ge=0, description="Gain")
    offset: Point2f = Field(default=Point2f(x=0, y=0), description="Offset (px)", validate_default=True)


class WebCamera(rig.Device):
    """UVC webcam used to take a picture of the experimental setup when the workflow starts."""

    device_type: Literal["WebCamera"] = "WebCamera"
    serial_number: str = Field(description="USB serial number of the camera")
    focus: int | None = Field(
        default=None,
        description="Manual focus value. If None, the camera keeps its current focus setting.",
    )
    exposure: int | None = Field(
        default=None,
        description="Manual exposure (log2 seconds). If None, the camera keeps its current exposure setting.",
    )


class Networking(BaseModel):
    """Network configuration settings for ZeroMQ communication."""

    zmq_publisher: ZmqConnection = Field(
        default=ZmqConnection(connection_string="@tcp://localhost:5556", topic="fip"), validate_default=True
    )
    zmq_subscriber: ZmqConnection = Field(
        default=ZmqConnection(connection_string="@tcp://localhost:5557", topic="fip"), validate_default=True
    )


LightSourcePower = Annotated[float, Field(ge=0, description="Power (uW)")]
DutyCycle = Annotated[float, Field(ge=0, le=1, description="Duty cycle (0-100%)")]


class LightSourceCalibration(BaseModel):
    """Calibration model for converting light source duty cycle to power output."""

    power_lut: dict[DutyCycle, LightSourcePower] = Field(
        description="Look-up table for LightSource power vs. duty cycle"
    )


class Ports(IntFlag):
    """Available hardware ports in the FIP cuttlefish board."""

    NONE = 0
    IO0 = 1 << 0
    IO1 = 1 << 1
    IO2 = 1 << 2
    IO3 = 1 << 3
    IO4 = 1 << 4
    IO5 = 1 << 5
    IO6 = 1 << 6
    IO7 = 1 << 7


class FipTask(BaseModel):
    """Task configuration for FIP timing and triggering parameters."""

    delta_1: int = Field(default=15650, ge=0, description="Delta 1 (us)")
    delta_2: int = Field(default=666, ge=0, description="Delta 2 (us)")
    delta_3: int = Field(default=300, ge=0, description="Delta 3 (us)")
    delta_4: int = Field(default=50, ge=0, description="Delta 4 (us)")
    light_source_port: Ports = Field(description="Port that triggers the light source.")
    camera_port: Ports = Field(description="Port that triggers the camera.")
    events_enabled: bool = Field(
        default=True,
        description="Whether to enable events for the task. If False, the task will not trigger any events.",
    )
    mute_output: bool = Field(
        default=False,
        description="Whether to mute the output of the task. If True, the task will not trigger any outputs but timing will be preserved.",
    )
    pwm_frequency: float = Field(default=10000, ge=10000, description="PWM frequency (Hz) of the light source output.")


class LightSource(rig.Device):
    """Light source device configuration with power control and timing tasks."""

    device_type: Literal["LightSource"] = "LightSource"
    calibration: LightSourceCalibration | None = Field(
        default=None,
        title="Calibration",
        description="Calibration for the LightSource, converting duty cycle to power (uW).",
    )
    task: FipTask = Field(title="Task", description="Task for the light source")


class AindPhysioFipRig(rig.Rig):
    """Complete rig configuration model for AIND FIP photometry system."""

    version: Literal[__semver__] = __semver__
    camera_green_iso: FipCamera = Field(title="G/Iso Camera", description="Camera for the green and iso channels")
    camera_red: FipCamera = Field(title="Red Camera", description="Red camera")
    webcam: WebCamera | None = Field(
        default=None,
        title="Webcam",
        description="Webcam used to take a picture when the workflow starts. If None, the webcam is disabled.",
    )
    light_source_uv: LightSource = Field(title="UV light source", description="UV (415nm) light source")
    light_source_blue: LightSource = Field(title="Blue light source", description="Blue (470nm) light source")
    light_source_lime: LightSource = Field(title="Lime light source", description="Lime (560nm) light source")
    cuttlefish_fip: harp.HarpCuttlefishfip = Field(
        title="CuttlefishFip",
        description="CuttlefishFip board for controlling the trigger of cameras and light-sources",
    )
    networking: Networking = Field(Networking(), title="Networking", description="Networking settings")
