# HA-SmartEMS 8.0.0 · Analyse structurelle

Commit 089df55. Code, tests et exemple YAML. Bibliothèques tierces et documentation exclues. Les liens inférés restent à vérifier. Le module Monitor coordonne les mesures. Control centralise les commandes. Ce graphe ne prouve pas le comportement à l’exécution.

# Graph Report - HA-SmartEMS  (2026-12-16)

## Corpus Check
- 40 files · ~16,078 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 453 nodes · 795 edges · 16 communities (15 shown, 1 thin omitted)
- Extraction: 96% EXTRACTED · 4% INFERRED · 0% AMBIGUOUS · INFERRED: 32 edges (avg confidence: 0.87)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- monitor.py
- test_smartems_v8.py
- SmartEMSPanel
- archive.py
- energy-flow.js
- button.py
- automation
- sequence
- ledger.py
- HTMLElement
- consumption-card.js
- __init__.py
- sensor.py
- config_flow.py
- manifest.json
- Control

## God Nodes (most connected - your core abstractions)
1. `Monitor` - 24 edges
2. `SmartEMSPanel` - 20 edges
3. `Archive` - 13 edges
4. `Control` - 13 edges
5. `finite()` - 13 edges
6. `timestamp()` - 11 edges
7. `sequence` - 11 edges
8. `EV` - 10 edges
9. `Planner` - 10 edges
10. `Guard` - 10 edges

## Surprising Connections (you probably didn't know these)
- `Guard` --uses--> `Control`  [INFERRED]
  tests/test_smartems_v8.py → custom_components/smartems/control.py
- `MonitorTest` --uses--> `Monitor`  [INFERRED]
  tests/test_monitor_v8.py → custom_components/smartems/monitor.py
- `EV` --uses--> `Archive`  [INFERRED]
  tests/test_smartems_ev72.py → custom_components/smartems/archive.py
- `Monitor` --uses--> `Archive`  [INFERRED]
  custom_components/smartems/monitor.py → custom_components/smartems/archive.py
- `Monitor` --uses--> `Control`  [INFERRED]
  custom_components/smartems/monitor.py → custom_components/smartems/control.py

## Import Cycles
- None detected.

## Communities (16 total, 1 thin omitted)

### Mesures et prévisions (monitor.py)
Cohesion: 0.09
Nodes (14): parse_hours(), finite(), peak_period(), quantity(), rates(), simulate(), hourly(), normalize() (+6 more)

### Tests du moteur et du pilotage (test_smartems_v8.py)
Cohesion: 0.05
Nodes (6): Coordinator, MonitorTest, Guard, peak(), Planner, row()

### Panneau et export CSV (SmartEMSPanel)
Cohesion: 0.11
Nodes (22): displayDate(), csv(), n(), names, node(), renderPlan(), sessions(), plot() (+14 more)

### Archives et bilan EV (archive.py)
Cohesion: 0.09
Nodes (12): Archive, decision_history(), ev_totals(), daily_consumption(), recommendations(), add(), charge(), finance() (+4 more)

### Flux et cartes énergie (energy-flow.js)
Cohesion: 0.07
Nodes (16): chargeDuration(), duration(), percent, power, SmartEMSBatterySummary, energyFormat, SmartEMSDailyProduction, number (+8 more)

### Boutons et stratégie (button.py)
Cohesion: 0.08
Nodes (8): require_admin_context(), async_setup_entry(), InputsReady, async_setup_entry(), Capture, Pilot, async_setup_entry(), Strategy

### Automatisation de secours (automation)
Cohesion: 0.06
Nodes (30): action, automation, actions, alias, conditions, id, mode, triggers (+22 more)

### Scripts de commande (sequence)
Cohesion: 0.08
Nodes (30): duration, option, value, script, smartems_apply, smartems_native, action, condition (+22 more)

### Arbitrage et comptabilité (ledger.py)
Cohesion: 0.16
Nodes (13): faults(), delayed(), evaluate(), goal(), add_interval(), empty(), rebuild(), report() (+5 more)

### Tests de l’interface (HTMLElement)
Cohesion: 0.10
Nodes (8): assert, customElements, document, fs, HTMLElement, assert, { chromium }, fs

### Consommation et dates (consumption-card.js)
Cohesion: 0.16
Nodes (7): adjacentDate(), ConsumptionCard, decimal, integer, lengths, summarize(), SmartEMSDateDisplay

### Intégration et historique (__init__.py)
Cohesion: 0.15
Nodes (6): can_view(), consumption_history(), async_setup(), async_setup_entry(), history(), reload_entry()

### Capteurs Home Assistant (sensor.py)
Cohesion: 0.15
Nodes (3): async_setup_entry(), Power, Snapshot

### Configuration (config_flow.py)
Cohesion: 0.26
Nodes (4): errors_for(), schema(), SmartEMSConfigFlow, SmartEMSOptions

### Manifeste (manifest.json)
Cohesion: 0.17
Nodes (11): codeowners, config_flow, dependencies, documentation, domain, integration_type, iot_class, issue_tracker (+3 more)

## Knowledge Gaps
- **1 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Monitor` connect `monitor.py` to `archive.py`, `test_smartems_v8.py`, `__init__.py`, `Control`?**
  _High betweenness centrality (0.045) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `Monitor` (e.g. with `Archive` and `Control`) actually correct?**
  _`Monitor` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `monitor.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08506493506493507 - nodes in this community are weakly interconnected._
- **Why does `Control` connect `Control` to `monitor.py`, `test_smartems_v8.py`, `archive.py`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `Archive` (e.g. with `Monitor` and `EV`) actually correct?**
  _`Archive` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Should `test_smartems_v8.py` be split into smaller, more focused modules?**
  _Cohesion score 0.05357142857142857 - nodes in this community are weakly interconnected._
- **Why does `Archive` connect `archive.py` to `monitor.py`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._