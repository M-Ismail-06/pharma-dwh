"""Generate Milestone 5 (Phase 4 Bonus / All Integrated) Excel workbooks and PDF Report in deliverables/."""
from pathlib import Path
import textwrap

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages

ROOT = Path(__file__).resolve().parent.parent
DELIV = ROOT / "deliverables"
DELIV.mkdir(parents=True, exist_ok=True)

HDR_FILL = PatternFill("solid", fgColor="1F4E78")
HDR_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10)
THIN = Side(border_style="thin", color="D9D9D9")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def add_sheet(wb, name, headers, rows):
    ws = wb.create_sheet(title=name)
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        c = ws.cell(row=1, column=col_idx)
        c.fill = HDR_FILL
        c.font = HDR_FONT
        c.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        c.border = BORDER
    for r in rows:
        ws.append(list(r))
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row, max_col=len(headers)):
        for c in row:
            c.font = BODY_FONT
            c.alignment = Alignment(vertical="top", wrap_text=True)
            c.border = BORDER
    for col_idx in range(1, len(headers) + 1):
        max_len = max([len(str(ws.cell(row=r, column=col_idx).value or "")) for r in range(1, ws.max_row + 1)] + [12])
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len + 4, 48)
    ws.freeze_panes = "A2"
    return ws


def build_dwh_sheets(wb):
    add_sheet(wb, "ReadMe", ["Item", "Details"], [
        ("Project", "Pharmaceutical Cold Supply Chain - Automated DWH + BI Pipeline"),
        ("Milestone", "Milestone 5 (Phase 4 Bonus): All Integrated (AI) Enterprise Fact Constellation & BI"),
        ("Team", "Muhammad Ismail (30917), Aftab Ahmed (30526)"),
        ("Master Orchestrator", "Apache Airflow 2.10.5 (DAG: phase4_ai_constellation_pipeline)"),
        ("24/7 Simulator", "src/simulate_24x7.py (ThreadPoolExecutor across SDI, IER, and EET streams)"),
        ("Staging / BI Store", "PostgreSQL 15 (7 stg_* tables + bi_ai_* + bi_* tables)"),
        ("DWH / OLAP Engine", "DuckDB (data/warehouse/pharma_dwh.duckdb) - 7 Fact Tables + Conformed Dimensions"),
        ("BI Dashboards", "Grafana: BI-9 (360-Degree Inventory Intelligence) & DE-5 (Unified DE Observability)"),
    ])

    add_sheet(wb, "Business.Req.XRay", ["Req ID", "Business Requirement", "Marts Unified", "KPI / Metric", "Dashboard"], [
        ("BR-AI-01", "Unify supply (production & replenishment) with downstream demand (pharmacy & hospital)", "SDI + IER", "Produced vs Replenished vs Sold vs Consumed Packs", "BI-9"),
        ("BR-AI-02", "Identify regional warehouse bottlenecks across stockouts, OTIF, and cold-chain excursions", "SDI + IER + EET", "Avg Closing Stock, Stockouts, Inbound/Outbound OTIF %, Degree-Hours", "BI-9"),
        ("BR-AI-03", "Trace individual production batches from plant release through storage & cold-chain to pharmacy sale", "SDI + IER + EET", "Released Qty, Shipped Qty, Closing/Expired Qty, IoT Breaches, Net Sales $", "BI-9"),
        ("BR-AI-04", "Monitor end-to-end DE pipeline health, SLA compliance, storage, and query optimization", "All (DE-1..DE-4)", "Batch Success %, Drop Rate %, DuckDB MB, Avg Query ms, SLA Met %", "DE-5"),
    ])

    add_sheet(wb, "OLTP.XRay", ["Source File", "Domain / Mart", "Granularity / PK", "Validation Rules"], [
        ("01_master_data.csv", "Conformed Master", "1 row = 1 SKU (MedicineID)", "M01 - M06"),
        ("02_manufacturing_data.csv", "IER (Phase 2)", "1 row = 1 Order (ManufacturingOrderID)", "MFG01 - MFG07"),
        ("03_manufacturer_delivery_data.csv", "IER (Phase 2)", "1 row = 1 Line (ShipmentID + LineNo)", "DLV01 - DLV06"),
        ("04_warehouse_data.csv", "IER (Phase 2)", "1 row = 1 Lot Snapshot (InventorySnapshotID)", "WH01 - WH07"),
        ("05_pharmacy_sales_data.csv", "SDI (Phase 1)", "1 row = 1 Transaction (SalesTransactionID)", "S01 - S15"),
        ("06_hospital_demand_data.csv", "SDI (Phase 1)", "1 row = 1 Hosp-Med-Month (HospitalDemandRecordID)", "H01 - H08"),
        ("07_iot_streaming_data.csv", "EET (Phase 3)", "1 row = 1 Sensor Reading (SensorReadingID)", "IOT01 - IOT07"),
    ])

    add_sheet(wb, "Transform.OLTP", ["Constellation Table", "Source Fact / Summary Tables", "Join / Conformed Keys", "Aggregation & Grain Logic"], [
        ("sum_ai_medicine_360_month", "fact_pharmacy_sales, fact_hospital_demand, fact_batch_production, fact_replenishment, fact_inventory_snapshot", "dim_date (year_month) + dim_medicine (medicine_id)", "Outer union of (year_month, medicine_id); averages daily closing stock to respect semi-additivity"),
        ("sum_ai_warehouse_360_month", "sum_ier_warehouse_daily, sum_ier_fefo_warehouse, sum_ier_replenishment_month, sum_delivery_otif, fact_sensor_reading", "dim_date (year_month) + dim_warehouse (warehouse_id)", "Unifies warehouse stockouts/overstocks/FEFO with inbound OTIF, outbound OTIF, and IoT degree-hours"),
        ("sum_ai_batch_lifecycle", "fact_batch_production, fact_replenishment, fact_inventory_snapshot, sum_batch_cold_chain_trace, fact_pharmacy_sales", "dim_batch (production_batch_id)", "End-to-end batch lineage from plant release to retail revenue"),
        ("ai_pipeline_sla_log", "Airflow DAG context + DuckDB row counts", "run_id", "Records master DAG duration vs 600s SLA target (MET/BREACHED) and row counts per mart"),
    ])

    add_sheet(wb, "Dim.Tables", ["Conformed Dimension", "Type", "Natural Key", "Shared Across Marts"], [
        ("dim_date", "Role-playing (12+ views)", "full_date", "SDI + IER + EET (All 7 facts)"),
        ("dim_medicine", "SCD Type 2", "medicine_id + valid_from", "SDI + IER"),
        ("dim_warehouse", "Type 1", "warehouse_id", "IER + EET (+ SDI source_warehouse_id)"),
        ("dim_batch", "Type 1", "production_batch_id", "IER + EET (+ SDI degenerate batch)"),
        ("dim_carrier", "Type 1", "(carrier_id, transport_mode)", "IER + EET (dim_vehicle)"),
        ("dim_storage_zone", "Type 1", "storage_zone_id", "IER + EET"),
        ("dim_geography", "Type 1", "(city, state, country_code)", "SDI + IER"),
    ])

    add_sheet(wb, "Fact.Table", ["Fact Table", "Mart", "Fact Type", "Grain"], [
        ("fact_pharmacy_sales", "SDI (Phase 1)", "Transaction Fact", "1 Pharmacy Sale Transaction"),
        ("fact_hospital_demand", "SDI (Phase 1)", "Periodic Snapshot", "1 Hospital x 1 Medicine x 1 Month"),
        ("fact_inventory_snapshot", "IER (Phase 2)", "Periodic Snapshot", "1 Warehouse Lot x 1 Day"),
        ("fact_replenishment", "IER (Phase 2)", "Transaction Fact", "1 Inbound Shipment Line"),
        ("fact_batch_production", "IER (Phase 2)", "Accumulating Snapshot", "1 Manufacturing Order"),
        ("fact_sensor_reading", "EET (Phase 3)", "Transaction / Stream Fact", "1 IoT Sensor Reading (3-hr interval)"),
        ("fact_shipment_excursion", "EET (Phase 3)", "Accumulating Episode Fact", "1 Consecutive Excursion Episode"),
    ])

    add_sheet(wb, "Constellation.Schema", ["Constellation Object", "Type", "Primary Key", "Purpose"], [
        ("sum_ai_medicine_360_month", "Pre-aggregated Constellation Table", "(year_month, medicine_id)", "Cross-mart supply vs demand vs inventory balance"),
        ("sum_ai_warehouse_360_month", "Pre-aggregated Constellation Table", "(year_month, warehouse_id)", "Unified warehouse health: stockouts, OTIF, FEFO, IoT"),
        ("sum_ai_batch_lifecycle", "Pre-aggregated Constellation Table", "production_batch_id", "Full batch genealogy from plant to patient/pharmacy"),
        ("ai_pipeline_sla_log", "Observability Table", "run_id", "Master DAG SLA & cross-mart volume tracking"),
    ])

    add_sheet(wb, "Bus.Matrix", ["Fact Table", "dim_date", "dim_medicine", "dim_warehouse", "dim_batch", "dim_carrier", "dim_storage_zone", "dim_hospital", "dim_pharmacy", "dim_device"], [
        ("fact_pharmacy_sales", "X", "X", "(id)", "(id)", "", "", "X", "X", ""),
        ("fact_hospital_demand", "X", "X", "", "", "", "", "X", "", ""),
        ("fact_inventory_snapshot", "X", "X", "X", "X", "", "X", "", "", ""),
        ("fact_replenishment", "X", "X", "X", "X", "X", "", "", "", ""),
        ("fact_batch_production", "X", "X", "", "X", "", "", "", "", ""),
        ("fact_sensor_reading", "X", "", "X", "", "(vehicle)", "X", "", "", "X"),
        ("fact_shipment_excursion", "X", "", "X", "", "", "X", "", "", "X"),
    ])

    add_sheet(wb, "Dashboard.Plan", ["Dashboard ID", "Title", "Target Audience", "Postgres Source Tables"], [
        ("BI-9", "360-Degree Inventory Intelligence (Enterprise Fact Constellation)", "Supply Chain & Executive Leadership", "bi_ai_medicine_360_month, bi_ai_warehouse_360_month, bi_ai_batch_lifecycle"),
        ("DE-5", "Unified Data Engineering Observability", "Data Engineering & Platform Ops", "ingestion_log, v_batch_quality, v_storage_latest, query_log, bi_ai_sla_log"),
    ])

    add_sheet(wb, "SLA.Orchestration", ["DAG / Component", "Feature", "Configuration", "Purpose"], [
        ("phase4_ai_constellation_pipeline", "Retry Policy", "retries=2, retry_delay=30s", "Automatic recovery from transient Postgres/IO errors"),
        ("phase4_ai_constellation_pipeline", "SLA Monitoring", "sla=10 min + sla_miss_callback + ai_pipeline_sla_log", "Alerts on missed SLAs and logs run duration vs target"),
        ("verify_cross_mart_sensors", "Cross-Mart Dependency Sensor", "PythonSensor checking all 6 core fact tables > 0 rows", "Prevents constellation build if any upstream mart is empty"),
        ("simulate_24x7.py", "24/7 Multi-Threaded Generator", "ThreadPoolExecutor(max_workers=3) across 7 streams", "Simulates concurrent 24/7 operations across all marts"),
    ])


def save_dwh_excel():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    build_dwh_sheets(wb)
    out = DELIV / "Milestone.5.AI.DWH.Excel.xlsx"
    wb.save(out)
    print("Saved", out)


def save_bi_excel():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    build_dwh_sheets(wb)

    add_sheet(wb, "BI.AsBuilt", ["Dashboard", "Grafana UID", "Panels", "Postgres BI Tables", "Refresh Mechanism"], [
        ("BI-9 360-Degree Inventory Intelligence", "bi-ai-360", "11 panels", "bi_ai_medicine_360_month, bi_ai_warehouse_360_month, bi_ai_batch_lifecycle", "Auto-provisioned JSON + full-rebuild via publish_bi"),
        ("DE-5 Unified DE Observability", "de-ai-observability", "10 panels", "ingestion_log, v_batch_quality, v_storage_latest, query_log, bi_ai_sla_log", "Auto-provisioned JSON + live Postgres log queries"),
    ])

    add_sheet(wb, "BI.KPIs", ["KPI Name", "Dashboard", "SQL / Formula", "Business Meaning"], [
        ("Total Pharmacy Net Sales (USD)", "BI-9", "SUM(pharmacy_net_sales_usd)", "Total downstream retail/hospital/e-commerce revenue"),
        ("Hospital Consumption / Forecast %", "BI-9", "100 * SUM(hospital_consumed_packs) / SUM(hospital_forecast_packs)", "Accuracy of hospital demand planning vs actual usage"),
        ("Latest Avg Closing Stock (Packs)", "BI-9", "SUM(avg_daily_closing_stock) at MAX(year_month)", "Semi-additive current warehouse inventory level"),
        ("Inbound Replenishment OTIF %", "BI-9", "AVG(NULLIF(inbound_otif_pct, 0))", "Plant-to-warehouse delivery reliability"),
        ("Cold-Chain Degree-Hours", "BI-9", "SUM(iot_degree_hours)", "Cumulative thermal excursion severity across warehouses"),
        ("Master Pipeline SLA Compliance %", "DE-5", "100 * COUNT(sla_status='MET') / COUNT(*)", "Percentage of master DAG runs completing within 10-min SLA"),
    ])

    add_sheet(wb, "Refresh.Log", ["Phase / Run", "Scope", "Orchestration", "Expected Behavior on Refresh"], [
        ("Initial Load", "SDI + IER + EET (2023-01 to 2025-12)", "phase4_ai_constellation_pipeline (initial_load=true)", "Loads all 7 raw CSVs into staging, DuckDB marts, and builds BI-9/DE-5"),
        ("Refresh 1", "Concurrent 24/7 next month (e.g., +1 month)", "phase4_ai_constellation_pipeline (initial_load=false)", "24/7 simulator generates 7 files -> incremental load -> BI-9 & DE-5 update"),
        ("Refresh 2", "Concurrent 24/7 subsequent month (+1 month)", "phase4_ai_constellation_pipeline (initial_load=false)", "24/7 simulator generates 7 files -> incremental load -> BI-9 & DE-5 update"),
    ])

    add_sheet(wb, "BI.Assumptions", ["Topic", "Assumption"], [
        ("Conformed Medicine Grain", "sum_ai_medicine_360_month aggregates by medicine_id using the latest SCD2 generic_name and therapeutic_class."),
        ("Semi-Additive Stock", "avg_daily_closing_stock averages daily warehouse closing stock within each month rather than summing across days."),
        ("Batch Lineage Scope", "sum_ai_batch_lifecycle anchors on manufacturing batches (fact_batch_production) and left-joins downstream replenishment, warehouse, IoT, and sales."),
        ("Single-Writer DuckDB", "Master DAG runs mart syncs sequentially in DuckDB before parallel-safe sensor checks and BI publishing."),
    ])

    out = DELIV / "Milestone.5.AI.BI.Excel.xlsx"
    wb.save(out)
    print("Saved", out)


def render_page(pdf, title, subtitle, sections):
    fig = plt.figure(figsize=(8.27, 11.69))
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0.07, 0.05, 0.86, 0.90])
    ax.axis("off")

    y = 0.98
    ax.text(0.0, y, title, fontsize=14.5, fontweight="bold", color="#1F4E78", va="top")
    y -= 0.032
    ax.text(0.0, y, subtitle, fontsize=9.2, color="#555555", va="top")
    y -= 0.018
    ax.plot([0, 1], [y, y], color="#1F4E78", lw=1.2, transform=ax.transAxes)
    y -= 0.025

    for heading, blocks in sections:
        ax.text(0.0, y, heading, fontsize=11.2, fontweight="bold", color="#1F4E78", va="top")
        y -= 0.023
        for kind, content in blocks:
            if kind == "p":
                wrapped = textwrap.fill(content, width=102)
                n_lines = wrapped.count("\n") + 1
                ax.text(0.0, y, wrapped, fontsize=9.0, color="#222222", va="top", linespacing=1.35)
                y -= 0.0172 * n_lines + 0.008
            elif kind == "b":
                for item in content:
                    wrapped = textwrap.fill("• " + item, width=98, subsequent_indent="  ")
                    n_lines = wrapped.count("\n") + 1
                    ax.text(0.01, y, wrapped, fontsize=8.9, color="#222222", va="top", linespacing=1.32)
                    y -= 0.0168 * n_lines + 0.004
                y -= 0.006
            elif kind == "table":
                cols, rows = content
                col_w = 1.0 / len(cols)
                row_h = 0.024
                for ci, h in enumerate(cols):
                    ax.add_patch(plt.Rectangle((ci * col_w, y - row_h), col_w, row_h, facecolor="#1F4E78", edgecolor="#CCCCCC", lw=0.5))
                    ax.text(ci * col_w + 0.008, y - row_h / 2, h, fontsize=8.0, fontweight="bold", color="white", va="center")
                y -= row_h
                for ri, r in enumerate(rows):
                    bg = "#F5F8FB" if ri % 2 == 0 else "white"
                    for ci, val in enumerate(r):
                        ax.add_patch(plt.Rectangle((ci * col_w, y - row_h), col_w, row_h, facecolor=bg, edgecolor="#CCCCCC", lw=0.5))
                        ax.text(ci * col_w + 0.008, y - row_h / 2, str(val)[:34], fontsize=7.8, color="#222222", va="center")
                    y -= row_h
                y -= 0.014
        y -= 0.007

    pdf.savefig(fig)
    plt.close(fig)


def save_report_pdf():
    out = DELIV / "Milestone.5.Report.pdf"
    with PdfPages(out) as pdf:
        # Page 1
        render_page(
            pdf,
            "Milestone 5 Report: All Integrated (AI) Enterprise Fact Constellation",
            "Intelligent Data Architectures (Fall 2026) | Phase 4 Bonus | Team: Muhammad Ismail (30917), Aftab Ahmed (30526)",
            [
                ("1. Executive Summary", [
                    ("p", "Milestone 5 (Phase 4 Bonus) unifies all three specialized data marts—Sales & Demand Intelligence (SDI, Phase 1), Inventory, Expiry & Replenishment (IER, Phase 2), and End-to-End Traceability & Cold Chain (EET, Phase 3)—into a single Enterprise Fact Constellation Architecture. Orchestrated by a master Apache Airflow DAG (phase4_ai_constellation_pipeline) with 24/7 multi-threaded data simulation, cross-mart dependency sensors, retry policies, and SLA monitoring, the platform delivers a 360-degree Inventory Intelligence Dashboard (BI-9) and a Unified Data Engineering Observability Dashboard (DE-5) in Grafana."),
                ]),
                ("2. Brief Analysis of Data Engineering (DE) Dashboards", [
                    ("p", "Across all four phases, our automated observability suite in Grafana monitors every layer of the pipeline from PostgreSQL staging logs and DuckDB storage metadata:"),
                    ("b", [
                        "DE-1 (Batch Ingestion): Tracks file load durations, rows per batch, batch success rate (%), and validation drop rate across all 6 batch CSV sources, ensuring bad records are quarantined in rejected_records rather than silently corrupting facts.",
                        "DE-2 (Storage & Staging): Monitors physical MB footprint and min/max date coverage across Postgres staging tables and DuckDB dimensions, facts, and summaries—confirming incremental appends preserve 2023–2026 history.",
                        "DE-3 (Query Performance): Benchmarks 24+ baseline star-schema queries against pre-aggregated summary tables and DuckDB ART indexes (Q01–Q10 SDI, Q11–Q15 IER, Q21–Q29 EET, and Q31–Q35 AI Constellation), verifying identical results and sub-10ms optimized execution.",
                        "DE-4 (IoT Streaming Operations): Tracks micro-batch stream throughput, end-to-end event-to-DB latency, and suspect/rejected sensor readings.",
                        "DE-5 (Unified DE Observability - New): Consolidates batch success %, total warehouse fact rows, validation drop rate %, DuckDB file size, average query time across all marts, and Master DAG SLA compliance % (ai_pipeline_sla_log) into one executive engineering command center.",
                    ]),
                ]),
            ],
        )

        # Page 2
        render_page(
            pdf,
            "Problem-Solving Approach: AI DWH & AI BI Architecture",
            "Milestone 5 (Phase 4 Bonus) | Enterprise Fact Constellation & 360-Degree Intelligence",
            [
                ("3. Problem-Solving Approach for AI DWH (Fact Constellation)", [
                    ("p", "To solve the enterprise inventory management problem without duplicating data or breaking existing marts, we connected all 7 fact tables through conformed dimensions (dim_date, dim_medicine, dim_warehouse, dim_batch, dim_carrier, dim_storage_zone) and built three cross-mart constellation summary tables in DuckDB (sql/70_constellation_ddl.sql & 71_constellation_build.sql):"),
                    ("b", [
                        "Medicine 360 Constellation (sum_ai_medicine_360_month): Aligns upstream manufacturing releases and inbound replenishment with downstream pharmacy sales, hospital consumption, unfulfilled demand, average daily warehouse stock, and near-expiry at-risk USD per medicine and month.",
                        "Warehouse 360 Constellation (sum_ai_warehouse_360_month): Combines warehouse stockouts, overstocks, FEFO compliance %, inbound replenishment OTIF %, outbound pharmacy OTIF %, and IoT thermal breach degree-hours per warehouse and month.",
                        "End-to-End Batch Lifecycle (sum_ai_batch_lifecycle): Traces each production_batch_id from plant release cost/qty through inbound delivery OTIF, warehouse closing/expired stock, and cold-chain thermal exposure to final pharmacy packs sold and net revenue.",
                        "Master Orchestration & 24/7 Simulation: src/simulate_24x7.py uses ThreadPoolExecutor to concurrently generate monthly increments across SDI, IER, and EET. The master DAG enforces retries=2, a 10-minute SLA with sla_miss_callback, and a PythonSensor (verify_cross_mart_sensors) before building the constellation.",
                    ]),
                ]),
                ("4. Problem-Solving Approach for AI BI (BI-9 & DE-5)", [
                    ("p", "Grafana reads from PostgreSQL, so publish_bi.py materializes all constellation tables (bi_ai_medicine_360_month, bi_ai_warehouse_360_month, bi_ai_batch_lifecycle, bi_ai_sla_log) into Postgres on every master DAG run:"),
                    ("b", [
                        "BI-9 (360-Degree Inventory Intelligence): Displays 6 top-level KPIs spanning all 3 marts, an end-to-end supply vs. demand flow timeseries (produced vs. replenished vs. sold vs. consumed), therapeutic class shortfall vs. warehouse stockout comparison, a Warehouse 360 Health Matrix table, and a Top-25 Batch Lifecycle Traceability table.",
                        "DE-5 (Unified DE Observability): Gives platform operators a single pane of glass for ingestion health, storage distribution, baseline-vs-optimized query speedups across Q01–Q35, and SLA run history.",
                    ]),
                ]),
            ],
        )

        # Page 3
        render_page(
            pdf,
            "Implementation Problems Faced & Solutions",
            "Milestone 5 (Phase 4 Bonus) | Engineering Challenges in AI DWH & AI BI",
            [
                ("5. Implementation Problems in AI DWH & Solutions", [
                    ("table", (
                        ["Problem Encountered", "Root Cause", "Implemented Solution"],
                        [
                            ("DuckDB single-writer lock", "Parallel Airflow tasks writing to DuckDB simultaneously fail with lock errors", "Ran 24/7 simulator in parallel threads, then synced SDI->IER->EET sequentially in DuckDB"),
                            ("Mixed additivity across marts", "Sales/replenishment are additive; inventory snapshots are semi-additive", "Averaged daily closing stock per month in sum_ai_* and filtered MAX(year_month) for stock KPIs"),
                            ("Sparse cross-mart key overlap", "Not every medicine/month has both manufacturing and hospital rows", "Used outer key union CTEs with COALESCE(..., 0) so no mart's activity is dropped"),
                            ("Cross-mart race condition", "Building constellation before all 3 marts finish produces partial KPIs", "Added PythonSensor (verify_cross_mart_sensors) gating build_constellation"),
                        ],
                    )),
                ]),
                ("6. Implementation Problems in AI BI & Solutions", [
                    ("b", [
                        "Preventing Double-Counting in Multi-Fact BI Queries: Joining 7 raw fact tables directly in Grafana would cause fan-out (Cartesian multiplication of sales x inventory rows). Pre-aggregating each mart to a shared (year_month, medicine_id) or (year_month, warehouse_id) grain in sum_ai_* before joining completely eliminates fan-out and keeps BI-9 queries under 10 ms.",
                        "Unified SLA Visibility in Grafana: Airflow's internal metadata DB is separate from the staging Postgres DB. We added ai_pipeline_sla_log in DuckDB and published it to bi_ai_sla_log in Postgres so DE-5 charts SLA compliance alongside ingestion and query metrics.",
                        "Idempotent Multi-Mart Refreshes: All three generators maintain independent state files (generator_state.json, ier_generator_state.json, iot_generator_state.json), allowing simulate_24x7.py to advance all 7 streams concurrently without file or ID collisions.",
                    ]),
                ]),
            ],
        )

        # Page 4
        render_page(
            pdf,
            "Analytical Story, Assumptions & Verification Plan",
            "Milestone 5 (Phase 4 Bonus) | Solving the Inventory Management Problem",
            [
                ("7. How the Enterprise Fact Constellation Solves Inventory Management", [
                    ("b", [
                        "Connecting Demand Shortfalls to Upstream Causes: By placing hospital unfulfilled demand alongside warehouse stockouts, inbound OTIF %, and manufacturing releases in BI-9, supply chain teams can distinguish whether a shortage stems from plant capacity, carrier delays, or regional warehouse misallocation.",
                        "Protecting High-Value Cold-Chain Stock: Combining near-expiry financial exposure (IER) with IoT thermal degree-hours (EET) and retail revenue (SDI) in sum_ai_batch_lifecycle lets managers prioritize at-risk batches before they expire or suffer thermal excursions.",
                        "Sub-Second Cross-Mart Querying: Queries Q31–Q35 (src/queries_ai.py) benchmark multi-fact constellation joins against pre-aggregated sum_ai_* tables, ensuring interactive dashboard responsiveness even as historical data grows.",
                    ]),
                ]),
                ("8. Key Assumptions & Live Refresh Workflow", [
                    ("b", [
                        "Master Orchestration: Running phase4_ai_constellation_pipeline with initial_load=false triggers 24/7 concurrent simulation for the next calendar month across all 7 source files, validates all marts, updates DuckDB, rebuilds the constellation, publishes bi_ai_* tables, and logs SLA metrics.",
                        "Demo Refresh Verification: Triggering phase4_ai_constellation_pipeline twice in Airflow (Refresh 1 & Refresh 2) and refreshing BI-9 and DE-5 in Grafana demonstrates end-to-end live updates across supply, demand, stock, cold-chain, and DE observability.",
                    ]),
                ]),
            ],
        )
    print("Saved", out)


if __name__ == "__main__":
    save_dwh_excel()
    save_bi_excel()
    save_report_pdf()
