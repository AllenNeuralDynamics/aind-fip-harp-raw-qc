import json
import logging
import os

from aind_contraqctor_to_schema_export import (
    build_quality_control,
    results_folder_to_metrics,
)
from aind_data_schema_models.modalities import Modality
from aind_physiology_fip.data_qc import DataQcCli
from log_schema import setup_logging
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings

QC_TYPE = "FIP Harp QC Suite"


class InputSettings(BaseSettings, cli_parse_args=True):
    """
    Settings for Harp Fiber Data NWB Packaging
    """

    input_directory: Path = Field(
        default=Path("/data/fiber_raw_data"), description="Directory where data is"
    )
    output_directory: Path = Field(
        default=Path("/results/"), description="Output directory"
    )

def run() -> None:
    """
    Entrypoint for executing
    """
    settings = InputSettings()
    paths = tuple(settings.input_directory.glob("fib/fip*"))
    primary_data_path = [path for path in paths if path.is_dir()]
    if not primary_data_path:
        raise FileNotFoundError("No primary data asset attached")

    with open(settings.input_directory / "data_description.json", "r") as f:
        data_description = json.load(f)
    
    acquisition_name = data_description["name"]
    ### logging setup
    process_name = os.getenv("PROCESS_NAME", "aind-fip-harp-qc-raw")
    pipeline_name = os.getenv("PIPELINE_NAME", "")
    setup_logging(
        (Path(__file__).parent / "logging.yml").as_posix(),
        model={
            "acquisition_name": acquisition_name,
            "process_name": process_name,
            "pipeline_name": pipeline_name    
        },
    )

    logging.info("Begin processing...", extra={"event_type": "stage_start"})
    logging.info(f"Running qc on primary data {acquisition_name}")
    raw_qc_path = settings.output_directory / "qc-raw"
    DataQcCli(data_path=primary_data_path[0], output_path=raw_qc_path).cli_cmd()
    qc_json_path = settings.output_directory / "quality_control.json"
    metrics = results_folder_to_metrics(
        raw_qc_path, qc_json_path, qc_type=QC_TYPE, modality=Modality.FIB
    )
    # Failing checks are reported but never fail the asset.
    quality_control = build_quality_control(metrics, allow_tag_failures=[f"type:{QC_TYPE}"])
    qc_json_path.write_text(quality_control.model_dump_json(indent=2), encoding="utf-8")

    logging.info(f"Finished qc. Output saved to {settings.output_directory}")
    logging.info("Pipeline stage completed", extra={"event_type": "stage_complete"})

if __name__ == "__main__":
    try:
        run()
    except Exception as e:
        logging.exception("Pipeline stage failed", extra={"event_type": "stage_error"})
