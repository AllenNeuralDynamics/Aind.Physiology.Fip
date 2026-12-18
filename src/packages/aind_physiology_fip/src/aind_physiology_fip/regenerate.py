import typing as t
from pathlib import Path

import pydantic
from aind_behavior_services.schema import BonsaiSgenSerializers, convert_pydantic_to_bonsai
from aind_behavior_services.session import Session

from aind_physiology_fip import rig
from aind_physiology_fip.extra_types import FipCircle, RoiSettings
from aind_physiology_fip.task_logic import AindPhysioFipTaskLogic

SCHEMA_ROOT = Path("./schema/")
EXTENSIONS_ROOT = Path("./src/Extensions/")
SPRIG_CONFIG = Path("./sprig.toml")
NAMESPACE_PREFIX = "AindPhysiologyFip"


def main():
    from sprig.codegen.cli import generate as generate_sprig_protocols

    models = [
        rig.AindPhysioFipRig,
        FipCircle,
        RoiSettings,
        AindPhysioFipTaskLogic,
        Session,
    ]

    model = pydantic.RootModel[t.Union[tuple(models)]]  # noqa: UP007
    convert_pydantic_to_bonsai(
        model,
        model_name="aind_physiology_fip",
        root_element="Root",
        cs_namespace=NAMESPACE_PREFIX,
        json_schema_output_dir=SCHEMA_ROOT,
        cs_output_dir=EXTENSIONS_ROOT,
        cs_serializer=[BonsaiSgenSerializers.JSON],
    )

    if generate_sprig_protocols(SPRIG_CONFIG, check=False) != 0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
