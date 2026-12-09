# HA SmartEMS roadmap

## V7 planned feature set

1. Verify and correct inverter 2 measurement semantics. **Inverter 2 AC output includes battery output**; do not treat it as PV-only. Keep raw Huawei counters intact pending energy-meter validation.
2. Import and migrate existing V6.1 Solcast/Open-Meteo forecast collectors, P10/P50/P90, reference snapshots and hourly history without losing archives.
3. Historical forecast selection by date with persisted snapshots and actual-versus-forecast comparisons.
4. Local Apache ECharts dashboards with individually toggled series, compact FusionSolar-inspired legend, bar/line modes, touch tooltips and dual axes.
5. Belgian time-of-use periods, manually editable contract costs; decisions prioritize solar capture and battery availability during peak tariffs.
6. Simulation and audit trails before any active battery optimization.
7. Optional manual battery grid-charge controls only after safety review; **no automatic grid battery charging**.
8. Huawei native autonomy and safe recovery on Home Assistant restart or loss of control.
9. Future Smappee/EV provider out of scope for V7.

## Preview architecture

The first integration scaffold is **read-only**, sources entities from Huawei Solar already configured in HA, and exposes PV DC input, battery, and grid power indicators. It does not yet include historical archives, tariffs, EMS optimization or ECharts. Do not deploy it as a stable release.
