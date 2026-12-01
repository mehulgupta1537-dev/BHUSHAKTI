from datetime import datetime
from pydantic import BaseModel, Field
from typing import Literal

FEATURES = ["rainfall_24h", "soil_moisture", "slope_angle", "seismic_activity",
            "vegetation_cover", "drainage_density", "antecedent_rainfall_7d", "elevation"]
LIMITS = {"rainfall_24h": (0, 500), "soil_moisture": (0, 100), "slope_angle": (0, 90),
          "seismic_activity": (0, 1), "vegetation_cover": (0, 100), "drainage_density": (0, 10),
          "antecedent_rainfall_7d": (0, 1000), "elevation": (0, 9000)}

class RiskInput(BaseModel):
    rainfall_24h: float | None = Field(default=None, ge=0, le=500)
    soil_moisture: float | None = Field(default=None, ge=0, le=100)
    slope_angle: float | None = Field(default=None, ge=0, le=90)
    seismic_activity: float | None = Field(default=None, ge=0, le=1)
    vegetation_cover: float | None = Field(default=None, ge=0, le=100)
    drainage_density: float | None = Field(default=None, ge=0, le=10)
    antecedent_rainfall_7d: float | None = Field(default=None, ge=0, le=1000)
    elevation: float | None = Field(default=None, ge=0, le=9000)

class LocationInput(BaseModel):
    lat: float = Field(ge=6.0, le=37.5)
    lon: float = Field(ge=68.0, le=97.5)
    name: str = Field(default="Custom location", min_length=1, max_length=120)

class Coordinates(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)

SensorType = Literal["rain_gauge", "soil_moisture", "pore_pressure", "inclinometer", "tiltmeter", "crack_meter", "other"]

class SensorInput(BaseModel):
    sensor_id: str = Field(pattern=r"^[A-Za-z0-9_-]{3,64}$")
    name: str = Field(min_length=1, max_length=120)
    sensor_type: SensorType
    zone_id: str | None = Field(default=None, max_length=80)
    lat: float | None = Field(default=None, ge=6.0, le=37.5)
    lon: float | None = Field(default=None, ge=68.0, le=97.5)

class SensorMeasurement(BaseModel):
    metric: Literal["rainfall_24h", "antecedent_rainfall_7d", "soil_moisture", "pore_pressure", "tilt", "displacement", "crack_width"]
    value: float = Field(ge=-100000, le=100000)
    unit: str = Field(min_length=1, max_length=20)

class SensorReadingInput(BaseModel):
    collected_at: datetime
    measurements: list[SensorMeasurement] = Field(min_length=1, max_length=20)

class DispatchInput(BaseModel):
    channels: list[Literal["email", "sms", "push", "cap"]] = Field(default_factory=lambda: ["email", "sms", "push", "cap"])
    note: str = Field(default="", max_length=500)
