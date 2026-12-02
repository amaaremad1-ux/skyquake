from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class StationCreate(BaseModel):
    station_code: str = Field(min_length=3, max_length=48, pattern=r"^[A-Za-z0-9_.-]+$")
    name: str = Field(min_length=2, max_length=160)
    network: str = Field(default="LOCAL", max_length=80)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    elevation_m: float = Field(default=0.0, ge=-500, le=9000)
    country: str = Field(default="", max_length=80)
    station_kind: str = Field(default="array", pattern=r"^(array|single|camera|virtual)$")
    modalities: list[str] = Field(default_factory=list)
    status: str = Field(default="active", pattern=r"^(active|degraded|offline|maintenance)$")
    operator: str = Field(default="", max_length=160)
    time_accuracy_ms: float = Field(default=10.0, ge=0, le=60000)
    is_synthetic: bool = True
    is_virtual: bool = False
    description: str = ""
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("modalities")
    @classmethod
    def valid_modalities(cls, value: list[str]) -> list[str]:
        allowed = {"infrasound", "seismic", "optical", "satellite", "environmental", "magnetic", "gnss", "radar"}
        invalid = set(value) - allowed
        if invalid:
            raise ValueError(f"Unsupported modalities: {sorted(invalid)}")
        return sorted(set(value))


class StationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    status: str | None = Field(default=None, pattern=r"^(active|degraded|offline|maintenance)$")
    modalities: list[str] | None = None
    operator: str | None = None
    time_accuracy_ms: float | None = Field(default=None, ge=0, le=60000)
    description: str | None = None
    metadata_json: dict[str, Any] | None = None


class SensorCreate(BaseModel):
    station_id: int
    sensor_code: str = Field(min_length=2, max_length=64)
    sensor_type: str = Field(pattern=r"^(infrasound|seismic|optical|satellite|environmental|magnetic|gnss|radar)$")
    manufacturer: str = ""
    model: str = ""
    sample_rate_hz: float = Field(default=100.0, gt=0, le=100000)
    units: str = Field(default="Pa", max_length=24)
    frequency_min_hz: float = Field(default=0.001, gt=0)
    frequency_max_hz: float = Field(default=50.0, gt=0)
    calibration_factor: float = Field(default=1.0, gt=0)
    calibration_uncertainty_pct: float = Field(default=2.0, ge=0, le=100)
    status: str = Field(default="online", pattern=r"^(online|degraded|offline|maintenance)$")
    is_synthetic: bool = True
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("frequency_max_hz")
    @classmethod
    def frequency_order(cls, value: float, info):
        minimum = info.data.get("frequency_min_hz", 0)
        if value <= minimum:
            raise ValueError("frequency_max_hz must exceed frequency_min_hz")
        return value


class SensorHealthCreate(BaseModel):
    status: str = Field(default="ok", pattern=r"^(ok|warning|critical|offline)$")
    battery_pct: float | None = Field(default=None, ge=0, le=100)
    temperature_c: float | None = None
    clock_offset_ms: float = 0.0
    data_loss_pct: float = Field(default=0.0, ge=0, le=100)
    latency_ms: float = Field(default=0.0, ge=0)
    message: str = ""


class EventCreate(BaseModel):
    event_code: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.:-]+$")
    title: str = Field(min_length=3, max_length=240)
    event_type: str = "Unknown"
    status: str = "candidate"
    origin_time: datetime
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    altitude_km: float | None = Field(default=None, ge=0, le=1000)
    depth_km: float | None = Field(default=None, ge=0, le=1000)
    energy_joules: float | None = Field(default=None, ge=0)
    magnitude: float | None = None
    summary: str = ""
    is_synthetic: bool = True
    source: str = ""
    source_url: str = ""
    provenance: dict[str, Any] = Field(default_factory=dict)


class EventUpdate(BaseModel):
    title: str | None = None
    status: str | None = None
    event_type: str | None = None
    summary: str | None = None
    review_status: str | None = None


class SignalProcessRequest(BaseModel):
    observation_id: int
    detrend: Literal["none", "constant", "linear"] = "linear"
    demean: bool = True
    bandpass: bool = True
    low_cut_hz: float = Field(default=0.2, gt=0, le=5000)
    high_cut_hz: float = Field(default=8.0, gt=0, le=5000)
    notch_hz: float | None = Field(default=None, ge=0, le=5000)
    window: str = "hann"
    nperseg: int = Field(default=512, ge=64, le=16384)
    max_frequency_hz: float | None = Field(default=None, gt=0, le=5000)

    @field_validator("high_cut_hz")
    @classmethod
    def cutoff_order(cls, value: float, info):
        low = info.data.get("low_cut_hz")
        if low is not None and value <= low:
            raise ValueError("high_cut_hz must exceed low_cut_hz")
        return value


class WaveletRequest(BaseModel):
    observation_id: int
    wavelet: Literal["ricker"] = "ricker"
    min_frequency_hz: float = Field(default=0.2, gt=0)
    max_frequency_hz: float = Field(default=10.0, gt=0)
    n_frequencies: int = Field(default=36, ge=8, le=128)


class SimulationRequest(BaseModel):
    lab_key: str
    params: dict[str, Any] = Field(default_factory=dict)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    name: str | None = None


class SimulationBatchRequest(BaseModel):
    lab_key: str
    base_params: dict[str, Any] = Field(default_factory=dict)
    parameter: str
    values: list[float] = Field(min_length=2, max_length=50)
    seed: int = 42


class FusionRequest(BaseModel):
    event_id: int
    observation_ids: list[int] | None = None
    include_ablation: bool = True


class CounterfactualRequest(BaseModel):
    event_id: int
    remove_modalities: list[str] = Field(default_factory=list)
    unavailable_station_codes: list[str] = Field(default_factory=list)
    clock_offset_ms: float = 0.0
    noise_factor: float = 1.0


class BenchmarkRequest(BaseModel):
    name: str = "SKYQUAKE synthetic multimodal benchmark"
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    n_events: int = Field(default=240, ge=80, le=1200)
    test_size: float = Field(default=0.3, ge=0.15, le=0.5)
    missing_modality_rate: float = Field(default=0.0, ge=0, le=0.8)
    label_noise_rate: float = Field(default=0.0, ge=0, le=0.25)


class ModelDriftRequest(BaseModel):
    reference_seed: int = Field(default=42, ge=0, le=2**31 - 1)
    current_seed: int = Field(default=43, ge=0, le=2**31 - 1)
    n_events: int = Field(default=240, ge=80, le=1200)
    reference_missing_modality_rate: float = Field(default=0.0, ge=0, le=0.8)
    current_missing_modality_rate: float = Field(default=0.0, ge=0, le=0.8)
    reference_label_noise_rate: float = Field(default=0.0, ge=0, le=0.25)
    current_label_noise_rate: float = Field(default=0.0, ge=0, le=0.25)


class WorkflowExecuteRequest(BaseModel):
    workflow_id: int | None = None
    graph: dict[str, Any]
    input_observation_id: int | None = None
    seed: int = 42


class CoverageRequest(BaseModel):
    grid_step_deg: float = Field(default=8.0, ge=2, le=30)
    sensing_radius_km: float = Field(default=2500.0, ge=100, le=12000)
    include_virtual: bool = True
    proposed_sites: list[dict[str, float]] = Field(default_factory=list)


class ReviewCreate(BaseModel):
    reviewer: str = Field(min_length=2, max_length=120)
    status: str = Field(default="pending", pattern=r"^(pending|in_review|approved|rejected|needs_changes)$")
    decision: str = ""
    comments: str = ""


class AnnotationCreate(BaseModel):
    event_id: int | None = None
    project_id: int | None = None
    author: str = "demo"
    kind: str = "note"
    text: str = Field(min_length=1, max_length=10000)


class ProjectCreate(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    objective: str = ""
    owner: str = "demo"
    linked_event_codes: list[str] = Field(default_factory=list)


class NoteCreate(BaseModel):
    project_id: int | None = None
    title: str = Field(min_length=3, max_length=240)
    body: str = Field(min_length=1)
    author: str = "demo"


class ReportRequest(BaseModel):
    title: str = Field(min_length=3, max_length=240)
    subject_id: str


class LoginRequest(BaseModel):
    email: str
    password: str


class UserCreate(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=200)
    role: Literal["administrator", "researcher", "analyst", "reviewer", "viewer"] = "viewer"


class DataImportRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=200)
    import_events: bool = False
    start_date: str | None = None
    end_date: str | None = None
    min_magnitude: float | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class ConnectorTestRequest(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


class SimulationCenterRunRequest(BaseModel):
    scenario_type: Literal["meteor", "earthquake", "background"] = "meteor"
    name: str | None = Field(default=None, max_length=240)
    params: dict[str, Any] = Field(default_factory=dict)
    advanced: dict[str, Any] = Field(default_factory=dict)
    earthquake: dict[str, Any] | None = None
    stations: list[dict[str, Any]] | None = Field(default=None, max_length=16)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)


class SimulationResourceProbeRequest(BaseModel):
    resource_keys: list[str] | None = Field(default=None, max_length=32)

