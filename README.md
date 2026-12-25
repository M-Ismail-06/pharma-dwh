

https://github.com/user-attachments/assets/340a4f66-eeec-407d-94bb-edaaabceef54

# Pharma Cold Chain DWH + BI Pipeline

Intelligent Data Architectures, Fall 2026 | Phase 1: Sales & Demand Intelligence (SDI) data mart | **Milestone 1** (pipeline up to the query layer)

An automated data engineering pipeline for a pharmaceutical cold supply chain. Apache Airflow orchestrates synthetic data generation, file-watcher ingestion into Postgres staging, validation, a DuckDB star schema, an optimised query layer, and Grafana dashboards that monitor each stage.

**Team:** Muhammad Ismail(30917), Aftab Ahmed(30526) 

##Demo

https://github.com/user-attachments/assets/e1322bf1-36d3-4cb8-8be2-09473847f8b0



## Milestone 1 status

| Spec layer | Status | Where to look |
|---|---|---|
| Data oversampling (generator as an Airflow task) | Done | `src/generator.py`, task `generate_data` |
| Ingestion (file-watcher + API) and batch dashboard | Done | `src/watcher.py`, `src/ingest_api.py`, `src/ingest.py`, DE-1 |
| Storage & staging (Postgres) and storage dashboard | Done | `src/create_staging.py`, DE-2 |
| Transformation & dimensional modeling (DuckDB) | Done | `sql/`, `src/load_warehouse.py` |
| Query layer & optimisation and query dashboard | Done | `src/queries.py`, `src/run_queries.py`, `sql/40_build_summaries.sql`, DE-3 |
| BI dashboard and two live refreshes | Milestone 2 (25 Nov) | n/a |
| Streaming ingestion dashboard | Phase 3 (IoT data) | n/a |

## Architecture

```mermaid
flowchart LR
  G[generator.py] --> D[(data/dropzone)]
  D --> W[watcher.py] --> A[FastAPI /ingest] --> S[(Postgres staging)]
  D -. DAG task .-> S
  S --> V[validate.py] --> L[load_warehouse.py] --> M[(DuckDB star schema)]
  M --> Q[summary tables and 10 queries]
  Q -- query_log, storage_metrics --> S
  S --> GR[Grafana DE-1, DE-2, DE-3]
```

## Airflow DAG `phase1_pipeline`

| Task | What it does |
|---|---|
| `generate_data` | Writes the next month of data to the drop zone, or copies the original CSVs when triggered with `{"initial_load": true}` |
| `ingest_to_staging` | Loads every CSV in the drop zone into Postgres, logging duration, rows and status in `ingestion_log` |
| `validate` | Applies SQL rules; failing rows go to `rejected_records` with the rule name and the raw row |
| `load_dimensions` | Builds and updates the DuckDB dimensions, including the SCD Type 2 pass for `dim_medicine` |
| `load_facts` | Appends new validated sales and hospital demand facts (incremental, history is never replaced) |
| `build_summaries` | Rebuilds the six pre-aggregated summary tables |
| `log_metrics` | Records storage metrics and times the analytical queries (feeds DE-2 and DE-3) |

## Quick start

```bash
# 1. Put the three instructor-provided files in data/raw/:
#    01_master_data.csv, 05_pharmacy_sales_data.csv, 06_hospital_demand_data.csv

# 2. Start Airflow, Postgres staging and Grafana
docker compose up -d --build

# 3. Python dependencies for scripts run on your machine
pip install -r requirements.txt pandas numpy psycopg2-binary

# 4. Create the staging and log tables (Postgres is exposed on localhost:5433)
python src/create_staging.py
```

5. Open Airflow at http://localhost:8080 (admin / admin), unpause `phase1_pipeline` and use **Trigger DAG w/ config** with `{"initial_load": true}`. **Always run the initial load first**: sales and demand rows are validated against the master data.
6. Trigger the DAG again without config for refresh 1 (Jan 2026), and once more for refresh 2 (Feb 2026).
7. Open Grafana at http://localhost:3000 (admin / admin). The **Phase 1** folder is provisioned automatically from `grafana/`.

Optional live file watcher (any CSV dropped in `data/dropzone` is sent to the API):

```bash
cd src
uvicorn ingest_api:app --port 8000   # terminal 1
python watcher.py                    # terminal 2
```

Useful scripts:

```bash
python src/check_warehouse.py                  # reconciliation checks (staging vs warehouse, SCD2 integrity)
python src/quality_report.py                   # validation results per batch and per rule
python src/make_test_file.py                   # drops a file with 8 deliberately bad sales rows
python src/run_queries.py baseline --replace   # time the queries on the base star schema
python src/run_queries.py optimized --replace  # time them with summary tables and the index
python src/run_queries.py compare
python src/reset_environment.py                # wipe staging, warehouse, logs and state for a clean run
```

## Data model (DuckDB star schema)

- `fact_pharmacy_sales`: transaction fact, one row per sale. Transaction, order, delivery, lot, production batch and prescription IDs are kept as degenerate dimensions.
- `fact_hospital_demand`: periodic snapshot fact, one row per hospital, medicine and month.
- `dim_date`: role-playing (sales date, delivery date, batch expiry date).
- `dim_medicine`: SCD Type 2 on manufacturing cost, wholesale price, retail price and product status; other attributes are Type 1.
- `dim_pharmacy`, `dim_hospital` (with a bed-size band), `dim_geography`: Type 1.
- `dim_sales_profile` and `dim_demand_flags`: junk dimensions for low-cardinality flags.
- Every dimension has an unknown member with key -1. `dim_date`, `dim_medicine`, `dim_hospital` and `dim_geography` are shared by both facts, which is the basis for the Phase 4 fact constellation.

## Validation

Rules live in `src/validate.py` as SQL predicates (M01-M06 master, H01-H08 hospital demand, S01-S15 sales). They cover non-blank keys, unique IDs, valid dd-mm-yy dates, price above zero, non-negative quantities, net and margin formulas, expiry after the sale date, delivery before the sale date, and known medicines and hospitals. Failing rows never reach the warehouse; they stay in `rejected_records` with the rule, the reason and the raw row as JSON. Dropped record rate = rejected rows / staged rows.

## Query layer

Ten analytical queries (`src/queries.py`): monthly sales and margin by channel, channel by pharmacy type margin, top 10 fast and bottom 10 slow movers, hospital forecast vs actual consumption, unfulfilled demand, delivery OTIF, e-commerce returns, pharmacy league table, and a batch trace.

Optimisation: six pre-aggregated summary tables rebuilt on every run (`sql/40_build_summaries.sql`), plus an index on `fact_pharmacy_sales(production_batch_id)` for the selective batch trace (Q10). Each query runs in a baseline form (star schema) and an optimised form (summary table), five repetitions each, and the results are checked to be identical. Every execution is timed into `query_log`.

## Dashboards (Milestone 1)

| Dashboard | Metrics | Main chart |
|---|---|---|
| DE-1 Batch ingestion | Load duration, rows per batch, batch success rate, records dropped by validation | Horizontal bar: load duration per file |
| DE-2 Storage | Row count per table, storage footprint (MB), date coverage, storage by source domain | Donut: storage by domain |
| DE-3 Query performance | Average query time, queries executed, error rate, baseline vs optimised time | Bar: average time per query |

Dashboards are code: `src/make_dashboards.py` defines them, `src/export_dashboards.py` writes `grafana/dashboards/*.json`, and `grafana/provisioning/` loads the data source and dashboards when Grafana starts. They read only from the Postgres log tables, so no manual Grafana setup is needed.

## Assumptions

- Source dates are `dd-mm-yy`. The hospital file has a mislabelled header (`MED003` instead of `MedicineID`), renamed on load.
- Staging keeps every column as text plus audit columns (`batch_id`, `source_file`, `load_timestamp`); typing and cleaning happen in DuckDB.
- Invalid rows are rejected, not repaired.
- A medicine gets a new SCD2 version only when cost, price or status changes; other attribute changes overwrite the existing row.
- Facts use the medicine version valid on the sale date (the demand month for hospital demand); earlier dates use the first version.
- Only sales made by a hospital pharmacy carry a hospital key; all others use the unknown member (-1).
- OTIF flag, warehouse and delivery date are assumed identical on every line of a delivery (checked in `build_summaries.py`).
- Generator: each refresh adds 5% of the existing sales rows, one month of hospital demand, and 5 price revisions. Revised retail price = revised wholesale x 1.32 and sales tax = 6% of net, both inferred from the original data.
- DuckDB table sizes are estimated from storage blocks; Postgres sizes use `pg_total_relation_size`.

## Repository layout

```
dags/phase1_pipeline.py       Airflow DAG
src/                          generator, ingestion (watcher, API), validation, warehouse load,
                              queries, metrics, dashboards, reset and check scripts
sql/                          validation functions, star schema DDL, SCD2, dimension and fact loads, summaries
grafana/                      provisioning (data source, dashboard provider) and dashboard JSON
docs/                         data profile and Phase 1 data generation report
deliverables/                 generated Phase 1 data files
docker-compose.yml            Airflow, Postgres (airflow + staging) and Grafana
```




## Roadmap

- **Milestone 2 (28 Nov):** BI dashboards (forecast vs actual and unfulfilled demand, channel revenue and margin, fast vs slow movers) and two live refreshes.
- **Phase 2 (5 Dec):** inventory, expiry and replenishment mart.
- **Phase 3 (12 Dec):** traceability and IoT cold chain mart.
- **Demo (14 Dec):**
- **Bonus:** unified fact constellation and master DAG.

## Milestone 2 status

| Spec layer | Status | Where to look |
| :--- | :--- | :--- |
| BI publish task (`publish_bi`) | Done | `src/publish_bi.py`, `src/pipeline_tasks.py`, `dags/phase1_pipeline.py` |
| BI dashboards in Grafana (`BI-1`, `BI-2`, `BI-3`) | Done | `src/make_bi_dashboards.py`, `grafana/dashboards/bi-*.json` |
| Milestone 2 PDF report & Excel deliverables | Done | `deliverables/Milestone.2.SDI.BI.Report.pdf`, `deliverables/Milestone.2.SDI.BI.Excel.xlsx` |

### BI pipeline & DAG update (`phase1_pipeline`)

- **`publish_bi`** (between `build_summaries` and `log_metrics`): Full-rebuilds the six DuckDB `sum_*` tables into Postgres as `bi_*` tables (`bi_hospital_month`, `bi_monthly_sales`, `bi_medicine_month`, `bi_pharmacy_month`, `bi_channel_segment_month`, `bi_delivery_otif`) on every run.

### Dashboards (Milestone 2 — 22 panels in Grafana folder `Phase 1`)

- **BI-1 (Hospital forecast vs actual and unfulfilled demand):** Reads `bi_hospital_month`; shows ~100.9% consumption-to-forecast ratio, 2,593 unfulfilled packs (0.04%), 162 stockout days, monthly trends, and shortfalls by hospital and therapeutic class.
- **BI-2 (Channel revenue split and gross margin):** Reads `bi_monthly_sales`; shows ~$6.59M net sales, ~$1.54M gross margin (~23.4%), Physical Pharmacy (~83.1%) vs Ecommerce (~16.9%) split, monthly trends, and channel/pharmacy-type comparison.
- **BI-3 (Fast vs slow moving medicines by therapeutic class):** Reads `bi_medicine_month`; shows top 10 fast and bottom 10 slow movers by packs sold, volume by therapeutic class, fastest/slowest medicine per class, and top-5 monthly trends.

### Refresh progression (Initial load + two refreshes)

- **Initial load (`{"initial_load": true}`, Jan 2023 – Dec 2025):** 500,000 sales rows; 27,216 hospital demand rows.
- **Refresh 1 (`{"initial_load": false}`, Jan 2026):** 525,000 cumulative sales rows (+25,000); 27,972 cumulative hospital rows (+756).
- **Refresh 2 (`{"initial_load": false}`, Feb 2026):** 551,250 cumulative sales rows (+26,250); 28,728 cumulative hospital rows (+756).

- **Milestone 2 Demo Video:** [Milestone.2.SDI.BI.Video.mp4](https://drive.google.com/file/d/1Gmm4mZDOfILJoa48fK3Ec92JABuD5oF_/view?usp=sharing)

### Assumptions & notes

- Grafana queries Postgres, so `publish_bi` copies `sum_*` tables from DuckDB into `bi_*` tables in Postgres after `build_summaries`.
- Ratios (margin % and consumption-to-forecast ratio) use `SUM / SUM` over selected rows rather than averaging monthly percentages.
- Gross margin is ~23.4% across channels and pharmacy types in the source and generated data.

---

## Milestone 3 status (Phase 2 Milestone 1: IER Data Mart & BI)

| Spec layer | Status | Where to look |
| :--- | :--- | :--- |
| IER data oversampling (`generator_ier.py`) | Done | `src/generator_ier.py`, `data/ier_generator_state.json` |
| IER staging & validation (`MFG01-07`, `DLV01-06`, `WH01-07`) | Done | `src/config.py`, `src/validate.py` |
| IER star schema ETL & pre-aggregated summaries | Done | `sql/50_ier_ddl.sql` – `sql/53_ier_build_summaries.sql`, `src/load_ier_warehouse.py` |
| IER analytical queries & benchmarking (`Q11-Q15`) | Done | `src/queries_ier.py`, `src/run_queries_ier.py` |
| IER Airflow DAG (`phase2_ier_pipeline`) | Done | `dags/phase2_ier_pipeline.py`, `src/pipeline_tasks_ier.py` |
| IER BI dashboards in Grafana (`BI-4`, `BI-5`, `BI-6`) | Done | `src/make_ier_dashboards.py`, `grafana/dashboards/bi-4-*.json`, `bi-5-*.json`, `bi-6-*.json` |
| Milestone 3 Report & Excel deliverables | Done | `deliverables/Milestone.3.Report.pdf`, `deliverables/Milestone.3.IER.DWH.Excel.xlsx`, `deliverables/Milestone.3.IER.BI.Excel.xlsx` |

### IER Refresh Progression (Initial Load + Two Live Refreshes)

- **Initial Load (`{"initial_load": true}`, 2023-01 to 2025-12-31):** 112,184 warehouse snapshots; 999 delivery lines; 561 manufacturing orders. Latest closing stock: 683,906 packs; FEFO: 96.43%; OTIF: 88.99%.
- **Refresh 1 (`{"initial_load": false}`, Jan 2026):** 115,749 cumulative warehouse snapshots (+3,565); 1,027 delivery lines (+28); 581 manufacturing orders (+20). Latest closing stock: 418,473 packs; FEFO: 96.40%; OTIF: 87.93%.
- **Refresh 2 (`{"initial_load": false}`, Feb 2026):** 118,969 cumulative warehouse snapshots (+3,220); 1,055 delivery lines (+28); 601 manufacturing orders (+20). Latest closing stock: 321,371 packs; FEFO: 96.40%; OTIF: 86.54%; <=90d at-risk value: $257,986.75.

---

## Milestone 4: End-to-End Traceability (EET) Data Mart and BI

**Demo video:** [Milestone.4.EET.DWH.BI.Video](https://www.veed.io/view/eb606de3-99fb-45d3-99ac-f3a473934a28?panel=share)

We track warehouse temperature and humidity to see when and where storage went out of range, and which batches were stored there. The IoT stream and the refresh months are **simulated**.

### Pipeline
Airflow DAG `phase3_iot_pipeline` (one run per month setting):

`ingest_iot -> validate_iot -> load_iot_dimensions -> load_iot_facts -> publish_bi -> log_iot_metrics`

### Data warehouse (DuckDB)
| Type | Tables |
|---|---|
| New dimensions | `dim_device`, `dim_vehicle`, `dim_time_of_day`, `dim_reading_flags` |
| Reused dimensions | date, warehouse, storage zone, carrier, batch |
| Facts | `fact_sensor_reading` (1 reading), `fact_shipment_excursion` (1 excursion episode) |
| Summaries | hourly thermal exposure, excursion heatmap, stream daily, carrier-warehouse, batch trace |
| Validation | rules IOT01 to IOT07; rejected rows are kept in `rejected_records` |

### What we added (our ideas)
- **Degree-hours score:** degrees outside the range x 3 hours. It shows how serious a problem is, not only how often.
- **Excursion episodes:** readings out of range in a row are grouped into one event.
- **Batch trace:** links a batch to storage conditions, carriers and OTIF.
- **Dynamic range check:** each reading is checked against its own zone limits.
- **Dashboards as code:** Python generates the Grafana JSON, and queries are checked first.
- **Replay script:** `src/reset_iot_refreshes.py` resets the data so both refreshes can be shown again.
- **Query tuning:** 9 queries (Q21 to Q29); optimized results match the baseline, speedup 1.0x to 10.5x.

### Dashboards
| Dashboard | Shows |
|---|---|
| DE-2, DE-3 (updated) | IoT storage size and query speed |
| DE-4 | Streaming load: rows, latency, data quality, batch log |
| BI-7 | Excursion heatmaps, degree-hours, worst excursions, batch trace |
| BI-8 | Carrier OTIF, freight cost, cold-chain exposure at destination warehouses |

### Results after two refreshes
| Run | Readings | Valid breaches | Critical alerts | Degree-hours |
|---|---|---|---|---|
| Initial (to Dec 2025) | 72,174 | 264 | 75 | 1,750.95 |
| Refresh 1 (Jan 2026) | 74,406 | 274 | 83 | 1,826.13 |
| Refresh 2 (Feb 2026) | 76,422 | 284 | 97 | 1,946.67 |

The simulated cooling failure gives a 24-hour excursion, 7.84 C outside range.

### Deliverables
| File | Content |
|---|---|
| `deliverables/Milestone.4.Report.pdf` | Data engineering dashboard analysis, problems and solutions, approach for DWH and BI |
| `deliverables/Milestone.4.EET.DWH.Excel.xlsx` | Requirements, source profile, transformation rules, dimensions, facts, star schema, bus matrix, refresh log |
| `deliverables/Milestone.4.EET.BI.Excel.xlsx` | Requirements, dashboard plan and queries, as-built dashboards, KPI values, assumptions, refresh log |

### How to run
```bash
bash run_dag.sh                       # after the initial run: triggers Jan and Feb
python3 src/reset_iot_refreshes.py    # go back to the initial state
```

### Limits
Sensors are only in three warehouses, not in vehicles. A batch trace shows exposure, not proven product damage. Delivery data did not change in this phase.

---

## Milestone 5 (Bonus): All Integrated (AI) Enterprise Fact Constellation & BI

Unifies all three specialized Data Marts (**Phase 1 SDI**, **Phase 2 IER**, **Phase 3 EET**) into an Enterprise Fact Constellation Architecture via conformed dimensions (`dim_date`, `dim_medicine`, `dim_warehouse`, `dim_batch`, `dim_carrier`, `dim_storage_zone`).

### Architecture & Components

| Component | Status | Where to look |
| :--- | :--- | :--- |
| Enterprise Fact Constellation DDL & Build (`sum_ai_*`, `ai_pipeline_sla_log`) | Done | `sql/70_constellation_ddl.sql`, `sql/71_constellation_build.sql`, `src/load_ai_constellation.py` |
| 24/7 Multi-Threaded Operational Simulator (7 streams) | Done | `src/simulate_24x7.py` |
| Master Airflow DAG (`phase4_ai_constellation_pipeline`) w/ Sensors, Retries & SLA | Done | `dags/phase4_ai_constellation_pipeline.py`, `src/pipeline_tasks_ai.py` |
| Cross-Mart Constellation Queries & Benchmarks (`Q31`–`Q35`) | Done | `src/queries_ai.py`, `src/run_queries_ai.py` |
| Unified Dashboards (`BI-9` 360-Degree Intelligence & `DE-5` Unified Observability) | Done | `src/make_ai_dashboards.py`, `grafana/dashboards/bi-9-*.json`, `de-5-*.json` |
| Milestone 5 PDF Report & Excel Deliverables | Done | `deliverables/Milestone.5.Report.pdf`, `deliverables/Milestone.5.AI.DWH.Excel.xlsx`, `deliverables/Milestone.5.AI.BI.Excel.xlsx` |

### Master DAG (`phase4_ai_constellation_pipeline`)
`simulate_24x7_data -> ingest_all_to_staging -> validate_all_marts -> sync_sdi_mart -> sync_ier_mart -> sync_eet_mart -> verify_cross_mart_sensors -> build_constellation -> publish_bi -> log_constellation_metrics`

- **Retry & SLA Policy:** `retries=2`, `retry_delay=30s`, `sla=10 min` with `sla_miss_callback` and persistent logging in `ai_pipeline_sla_log` (`bi_ai_sla_log`).
- **Cross-Mart Dependency Sensor:** `verify_cross_mart_sensors` (`PythonSensor`) verifies all 6 core fact tables across SDI, IER, and EET are populated before building `sum_ai_medicine_360_month`, `sum_ai_warehouse_360_month`, and `sum_ai_batch_lifecycle`.
