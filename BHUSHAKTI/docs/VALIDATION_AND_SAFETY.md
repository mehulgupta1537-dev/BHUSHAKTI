# Validation, safety and operational limitations

## Current status

BHUSHAKTI v2 is a functional research prototype that fetches live environmental context and computes an uncalibrated screening score. It is not a deployed or certified early-warning system.

## Why it cannot say “safe”

Landslide occurrence depends on local geology, discontinuities, weathering, groundwater, drainage blockage, cuts/fills, retaining structures, loading, antecedent rainfall history and triggering events. A 30 m DEM and gridded weather/soil products cannot resolve these at a building or road-cut scale. A low score only means the available coarse indicators are low.

## Minimum work before operational use

1. **Official data partnerships**: public IMD, NDMA/SDMA and GSI feeds are now read as context, but operational use still requires formal IMD/GSI/State DMA protocols, district control rooms and an authorised CAP recipient.
2. **Validated landslide inventory**: dated, located events with non-event samples, spatial/temporal splits and leakage control.
3. **Local calibration**: rainfall thresholds and susceptibility models per geological/geomorphological region.
4. **Ground truth**: rain gauges, piezometers, soil moisture sensors, inclinometers/displacement sensors where appropriate.
5. **High-resolution terrain**: surveyed DEM/LiDAR, road-cut geometry, drainage and structure mapping.
6. **Prospective evaluation**: precision/recall, false-alarm rate, lead time, missed-event analysis, calibration and uncertainty.
7. **Human-in-the-loop alerting**: authorised officials, escalation rules, audit logs, fail-safe communication and public messaging.
8. **Reliability**: redundancy, monitoring, stale-data failover, security review, accessibility and incident response.

## Data interpretation rules used here

- Missing inputs are not silently replaced with zero.
- Essential rainfall/slope inputs missing → `Insufficient data`.
- Cache age and source errors are exposed.
- Open-Meteo soil moisture is volumetric moisture, not saturation.
- DEM slope is a coarse proxy, not a site measurement.
- USGS events are context, not a seismic slope-stability analysis.
- NASA optional products are not blended into the score without calibration.
- Synthetic model metrics are labelled synthetic and never presented as real-world accuracy.

## Emergency guidance

If cracks, seepage, tilting, falling debris or rapid ground movement are observed, do not rely on this dashboard. Move away from the slope and contact local emergency services / disaster authorities. Follow official evacuation instructions.
