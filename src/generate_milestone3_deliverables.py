"""Generate Milestone 3 Excel workbooks and PDF Report in deliverables/."""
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
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F4E78")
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
        ("Milestone", "Milestone 3 (Phase 2 Milestone 1): Inventory, Expiry & Replenishment (IER) Data Mart"),
        ("Team", "Muhammad Ismail (30917), Aftab Ahmed (30526)"),
        ("Orchestrator", "Apache Airflow 2.10.5 (DAG: phase2_ier_pipeline)"),
        ("Staging / BI Store", "PostgreSQL 15 (stg_manufacturing, stg_manufacturer_delivery, stg_warehouse_inventory, bi_ier_*)"),
        ("DWH / OLAP Engine", "DuckDB (data/warehouse/pharma_dwh.duckdb)"),
        ("BI Tool", "Grafana (BI-4, BI-5, BI-6 in Phase 1/2 folder)"),
    ])

    add_sheet(wb, "Business.Req.XRay", ["Req ID", "Business Requirement", "Target Grain", "KPI / Metric", "BI Dashboard"], [
        ("BR-IER-01", "Monitor regional warehouse stockouts and overstocking (>85% bin capacity)", "Warehouse x Lot x Day", "Closing Qty, Stockout Events, Overstock Events, Utilization %", "BI-4"),
        ("BR-IER-02", "Track near-expiry inventory across 30/60/90 day buckets and financial exposure", "Warehouse x Medicine x Expiry Bucket", "At-Risk Value USD, Expired Packs, Near-Expiry Packs", "BI-5"),
        ("BR-IER-03", "Measure FEFO (First-Expired, First-Out) compliance across warehouses", "Warehouse x Storage Condition x Month", "FEFO Compliance %", "BI-6"),
        ("BR-IER-04", "Evaluate manufacturer-to-warehouse replenishment OTIF and freight efficiency", "Shipment Line", "OTIF %, Delay Days, Damaged/Short Qty, Freight Cost USD", "BI-6"),
        ("BR-IER-05", "Track batch manufacturing yield, cycle delays, and cost per released pack", "Manufacturing Order", "Yield %, Released Qty, Total Manufacturing Cost USD", "BI-6"),
    ])

    add_sheet(wb, "OLTP.XRay", ["Source File", "Grain / PK", "Initial Rows", "After R1 (Jan 26)", "After R2 (Feb 26)", "Date Format"], [
        ("01_master_data.csv", "1 row = 1 SKU (MedicineID)", "63 (73 SCD2)", "63 (73 SCD2)", "63 (73 SCD2)", "DD-MM-YY"),
        ("02_manufacturing_data.csv", "1 row = 1 Order (ManufacturingOrderID)", "561", "581", "601", "YYYY-MM-DD"),
        ("03_manufacturer_delivery_data.csv", "1 row = 1 Line (ShipmentID + LineNo)", "999", "1,027", "1,055", "YYYY-MM-DD"),
        ("04_warehouse_data.csv", "1 row = 1 Lot Snapshot (InventorySnapshotID)", "112,184", "115,749", "118,969", "YYYY-MM-DD"),
    ])

    add_sheet(wb, "Transform.OLTP", ["Source Column", "Staging Table", "Target Table", "Target Column", "Transformation Rule"], [
        ("SnapshotDate, OrderDate, DispatchDate", "stg_warehouse_inventory / mfg / dlv", "All IER Facts", "*_date_key", "Parse ISO YYYY-MM-DD via TRY_CAST -> YYYYMMDD integer FK to dim_date"),
        ("DaysToExpiry", "stg_warehouse_inventory", "fact_inventory_snapshot", "expiry_bucket_key", "Range join against dim_expiry_bucket (<=0 Expired, 1-30, 31-60, 61-90, 90+)"),
        ("ClosingQuantityPacks * UnitCost", "stg_warehouse_inventory + dim_medicine", "fact_inventory_snapshot", "at_risk_value_usd", "Lookup SCD2 unit_manufacturing_cost_usd on snapshot_date; multiply by closing_qty"),
        ("Stockout/NearExpiry/FEFO/Cycle/Status", "stg_warehouse_inventory", "dim_inventory_flags", "flag_key", "Junk dimension deduplicating 5 low-cardinality flags into 1 surrogate key"),
        ("StorageZoneID, StorageCondition", "stg_warehouse_inventory", "dim_storage_zone", "zone_type", "Derive 'Cold Chain' if COLD in StorageZoneID or 2-8 C else 'Ambient'"),
        ("PromisedDeliveryDate, ActualDeliveryDate", "stg_manufacturer_delivery", "fact_replenishment", "delay_days, otif_flag", "GREATEST(0, date_diff('day', promised, actual)); OTIFFlag Y->1 else 0"),
    ])

    add_sheet(wb, "Dim.Tables", ["Dimension Table", "Type", "Natural Key", "Surrogate Key", "Conformed?", "Final Rows"], [
        ("dim_date", "Role-playing (8 views)", "full_date", "date_key", "Yes (Phase 1+2)", "3,288"),
        ("dim_medicine", "SCD Type 2", "medicine_id + valid_from", "medicine_key", "Yes (Phase 1+2)", "74"),
        ("dim_warehouse", "Type 1", "warehouse_id", "warehouse_key", "Yes (Phase 2+3)", "7"),
        ("dim_plant", "Type 1", "plant_id", "plant_key", "Phase 2", "5"),
        ("dim_carrier", "Type 1", "(carrier_id, transport_mode)", "carrier_key", "Phase 2+3", "6"),
        ("dim_batch", "Type 1", "production_batch_id", "batch_key", "Phase 2+3", "602"),
        ("dim_storage_zone", "Type 1", "storage_zone_id", "zone_key", "Phase 2", "85"),
        ("dim_inventory_flags", "Junk Dimension", "5 boolean/status cols", "flag_key", "Phase 2", "29"),
        ("dim_expiry_bucket", "Static Bucket", "expiry_bucket_key", "expiry_bucket_key", "Phase 2", "6"),
    ])

    add_sheet(wb, "Fact.Table", ["Fact Table", "Fact Type", "Grain", "Key Measures", "Additivity", "Final Rows"], [
        ("fact_inventory_snapshot", "Periodic Snapshot", "1 Warehouse Lot x 1 Day", "closing_qty, available_qty, days_to_expiry, at_risk_value_usd, expired_qty", "Semi-additive (not across time)", "118,969"),
        ("fact_replenishment", "Transaction Fact", "1 Shipment Line", "shipped_qty, received_qty, damaged_qty, short_qty, otif_flag, freight_cost_usd", "Fully additive", "1,055"),
        ("fact_batch_production", "Accumulating Snapshot", "1 Manufacturing Order", "planned_qty, actual_qty, rejected_qty, released_qty, yield_pct, total_cost_usd", "Additive (qty/cost), non-additive (yield%)", "601"),
    ])

    add_sheet(wb, "Star.Schema", ["Fact Table", "Linked Dimensions (FKs)", "Degenerate Dimensions"], [
        ("fact_inventory_snapshot", "dim_snapshot_date, dim_expiry_date, dim_medicine, dim_warehouse, dim_batch, dim_storage_zone, dim_inventory_flags, dim_expiry_bucket", "inventory_snapshot_id, warehouse_lot_id"),
        ("fact_replenishment", "dim_dispatch_date, dim_promised_date, dim_delivery_date, dim_medicine, dim_warehouse, dim_plant, dim_carrier, dim_batch", "shipment_id, line_no"),
        ("fact_batch_production", "dim_order_date, dim_completion_date, dim_release_date, dim_expiry_date, dim_medicine, dim_plant, dim_batch", "manufacturing_order_id"),
    ])

    add_sheet(wb, "Bus.Matrix", ["Business Process / Fact", "dim_date", "dim_medicine", "dim_warehouse", "dim_plant", "dim_carrier", "dim_batch", "dim_storage_zone", "dim_inventory_flags", "dim_expiry_bucket"], [
        ("Pharmacy Sales (Phase 1)", "X", "X", "", "", "", "", "", "", ""),
        ("Hospital Demand (Phase 1)", "X", "X", "", "", "", "", "", "", ""),
        ("Inventory Snapshot (Phase 2)", "X", "X", "X", "", "", "X", "X", "X", "X"),
        ("Replenishment Delivery (Phase 2)", "X", "X", "X", "X", "X", "X", "", "", ""),
        ("Batch Production (Phase 2)", "X", "X", "", "X", "", "X", "", "", ""),
    ])

    add_sheet(wb, "Dashboard.Plan", ["Dashboard ID", "Title", "Source Table (Postgres)", "Key Visuals"], [
        ("BI-4", "Regional Warehouse Stockout & Overstock Monitoring", "bi_ier_warehouse_daily", "Latest Closing Stock KPI, Stockout/Overstock Stats, Daily Stock Timeseries, Warehouse Utilization Table"),
        ("BI-5", "Near-Expiry Risk Matrix (30/60/90 Days)", "bi_ier_expiry_matrix", "At-Risk USD KPIs (<=90d, 1-30, 31-60, 61-90), Expiry Bucket Donut, Therapeutic Class Bar, Risk Matrix Table"),
        ("BI-6", "FEFO Compliance, Replenishment OTIF & Batch Yield", "bi_ier_fefo_warehouse, bi_ier_replenishment_month, bi_ier_batch_production", "FEFO %, OTIF %, Freight USD, Yield %, FEFO by Warehouse Bar, Carrier OTIF Table, Plant Yield Trend"),
    ])

    add_sheet(wb, "Profile.Findings", ["Dataset", "Finding", "Impact on IER Design"], [
        ("02_manufacturing_data.csv", "ISO dates YYYY-MM-DD (unlike Phase 1 DD-MM-YY); 561 orders across 4 plants, 63 medicines", "Used safe_iso_date() in Postgres validation and TRY_CAST in DuckDB"),
        ("03_manufacturer_delivery_data.csv", "999 lines across 897 shipments; CarrierID + TransportMode forms unique carrier service", "Composite natural key (carrier_id, transport_mode) on dim_carrier"),
        ("04_warehouse_data.csv", "112,184 daily snapshots; FEFOComplianceFlag ~96.4% Y; StorageCondition 15-25 C / 2-8 C", "Semi-additive periodic snapshot fact; dim_expiry_bucket & dim_inventory_flags"),
    ])


def save_dwh_excel():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    build_dwh_sheets(wb)
    out = DELIV / "Milestone.3.IER.DWH.Excel.xlsx"
    wb.save(out)
    print("Saved", out)


def save_bi_excel():
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    build_dwh_sheets(wb)

    add_sheet(wb, "BI.AsBuilt", ["Dashboard", "Grafana UID", "Panels", "Postgres BI Tables", "Refresh Mode"], [
        ("BI-4 Stockout & Overstock", "bi-ier-stock", "8 panels", "bi_ier_warehouse_daily", "Auto-provisioned JSON + full-rebuild on DAG run"),
        ("BI-5 Near-Expiry Risk Matrix", "bi-ier-expiry", "8 panels", "bi_ier_expiry_matrix", "Auto-provisioned JSON + full-rebuild on DAG run"),
        ("BI-6 FEFO & Replenishment OTIF", "bi-ier-fefo", "9 panels", "bi_ier_fefo_warehouse, bi_ier_replenishment_month, bi_ier_batch_production", "Auto-provisioned JSON + full-rebuild on DAG run"),
    ])

    add_sheet(wb, "BI.KPIs", ["KPI Name", "Formula / SQL Logic", "Initial Load (Dec 25)", "Refresh 1 (Jan 26)", "Refresh 2 (Feb 26)"], [
        ("Latest Active Closing Stock (Packs)", "SUM(total_closing_qty) at MAX(snapshot_date)", "683,906", "418,473", "321,371"),
        ("Cumulative Stockout Events", "SUM(stockout_events)", "541", "859", "1,310"),
        ("Cumulative Overstock Events (>85% bin)", "SUM(overstock_events)", "3,803", "3,866", "3,946"),
        ("Overall FEFO Compliance %", "100 * SUM(fefo_compliant) / SUM(total_snapshots)", "96.43%", "96.40%", "96.40%"),
        ("Replenishment OTIF %", "100 * SUM(otif_lines) / SUM(shipment_lines)", "88.99%", "87.93%", "86.54%"),
        ("Latest <=90d At-Risk Value (USD)", "SUM(at_risk_value_usd) for buckets 1-4 at latest date", "N/A (historic)", "Updated", "$257,986.75"),
    ])

    add_sheet(wb, "Refresh.Log", ["Run", "Period", "MFG Rows", "DLV Rows", "WH Snapshots", "Validation Violations", "DuckDB Size (MB)"], [
        ("Initial Load", "2023-01 to 2025-12", "561", "999", "112,184", "0", "95.76"),
        ("Refresh 1", "2026-01", "+20 (581)", "+28 (1,027)", "+3,565 (115,749)", "0", "99.26"),
        ("Refresh 2", "2026-02", "+20 (601)", "+28 (1,055)", "+3,220 (118,969)", "0", "97.01"),
    ])

    add_sheet(wb, "BI.Assumptions", ["Topic", "Assumption"], [
        ("Semi-Additive Inventory", "Closing stock and at-risk value are summed across lots/warehouses on a single snapshot_date, never summed across days."),
        ("Overstock Threshold", "Overstock is defined as lot closing_qty > 85% of allocated bin_capacity_qty."),
        ("At-Risk Valuation", "at_risk_value_usd = closing_qty * unit_manufacturing_cost_usd (from SCD2 dim_medicine valid on snapshot_date)."),
        ("Expiry Buckets", "Expired (<=0 days), 1-30 days, 31-60 days, 61-90 days, 90+ days."),
        ("Grafana Datasource", "Grafana queries Postgres bi_ier_* tables populated by publish_bi after DuckDB summary rebuild."),
    ])

    out = DELIV / "Milestone.3.IER.BI.Excel.xlsx"
    wb.save(out)
    print("Saved", out)


def render_page(pdf, title, subtitle, sections):
    fig = plt.figure(figsize=(8.27, 11.69))  # A4
    fig.patch.set_facecolor("white")
    ax = fig.add_axes([0.07, 0.05, 0.86, 0.90])
    ax.axis("off")

    y = 0.98
    ax.text(0.0, y, title, fontsize=15, fontweight="bold", color="#1F4E78", va="top")
    y -= 0.032
    ax.text(0.0, y, subtitle, fontsize=9.5, color="#555555", va="top")
    y -= 0.018
    ax.plot([0, 1], [y, y], color="#1F4E78", lw=1.2, transform=ax.transAxes)
    y -= 0.025

    for heading, blocks in sections:
        ax.text(0.0, y, heading, fontsize=11.5, fontweight="bold", color="#1F4E78", va="top")
        y -= 0.024
        for kind, content in blocks:
            if kind == "p":
                wrapped = textwrap.fill(content, width=102)
                n_lines = wrapped.count("\n") + 1
                ax.text(0.0, y, wrapped, fontsize=9.2, color="#222222", va="top", linespacing=1.35)
                y -= 0.0175 * n_lines + 0.008
            elif kind == "b":
                for item in content:
                    wrapped = textwrap.fill("• " + item, width=98, subsequent_indent="  ")
                    n_lines = wrapped.count("\n") + 1
                    ax.text(0.01, y, wrapped, fontsize=9.0, color="#222222", va="top", linespacing=1.32)
                    y -= 0.017 * n_lines + 0.004
                y -= 0.006
            elif kind == "table":
                cols, rows = content
                col_w = 1.0 / len(cols)
                row_h = 0.024
                # Header
                for ci, h in enumerate(cols):
                    ax.add_patch(plt.Rectangle((ci * col_w, y - row_h), col_w, row_h, facecolor="#1F4E78", edgecolor="#CCCCCC", lw=0.5))
                    ax.text(ci * col_w + 0.008, y - row_h / 2, h, fontsize=8.2, fontweight="bold", color="white", va="center")
                y -= row_h
                for ri, r in enumerate(rows):
                    bg = "#F5F8FB" if ri % 2 == 0 else "white"
                    for ci, val in enumerate(r):
                        ax.add_patch(plt.Rectangle((ci * col_w, y - row_h), col_w, row_h, facecolor=bg, edgecolor="#CCCCCC", lw=0.5))
                        ax.text(ci * col_w + 0.008, y - row_h / 2, str(val)[:32], fontsize=8.0, color="#222222", va="center")
                    y -= row_h
                y -= 0.014
        y -= 0.008

    pdf.savefig(fig)
    plt.close(fig)


def save_report_pdf():
    out = DELIV / "Milestone.3.Report.pdf"
    with PdfPages(out) as pdf:
        # Page 1
        render_page(
            pdf,
            "Milestone 3 Report: Inventory, Expiry & Replenishment (IER)",
            "Intelligent Data Architectures (Fall 2026) | Team: Muhammad Ismail (30917), Aftab Ahmed (30526)",
            [
                ("1. Executive Summary", [
                    ("p", "This report documents the design, implementation, and live verification of Phase 2 Milestone 1: the Inventory, Expiry & Replenishment (IER) Data Mart and BI Dashboards (BI-4, BI-5, BI-6) orchestrated via Apache Airflow (phase2_ier_pipeline). Building additively on the Phase 1 Sales & Demand Intelligence (SDI) platform, the pipeline ingests manufacturing orders, inbound plant-to-warehouse deliveries, and daily warehouse lot snapshots into PostgreSQL staging, validates all records, loads a Kimball star schema in DuckDB, builds pre-aggregated summary tables, and publishes BI tables to Grafana across an initial load (2023-2025) and two live monthly refreshes (Jan 2026 and Feb 2026)."),
                ]),
                ("2. Brief Analysis of Data Engineering (DE) Dashboards", [
                    ("p", "Our pipeline includes three automated observability dashboards in Grafana reading directly from PostgreSQL log tables (ingestion_log, rejected_records, storage_metrics, query_log):"),
                    ("b", [
                        "DE-1 Batch Ingestion Operations: Tracks file load duration, rows per batch, batch success rate, and validation drop rate. During IER initial load and refreshes, 04_warehouse_data.csv (112,184 rows, 5.41s) was the heaviest batch, while incremental monthly refreshes (3,220-3,565 rows) completed in <2.0s with 100% batch success and 0 rejected rows.",
                        "DE-2 Storage & Staging Analytics: Monitors row counts, physical MB footprint, and date coverage across Postgres staging and DuckDB warehouse layers. Total DuckDB file size stabilized at 97.01 MB across both SDI and IER marts, with Postgres staging holding 118,969 warehouse snapshots (94.56 MB), 1,055 delivery lines (1.16 MB), and 601 manufacturing orders (0.60 MB).",
                        "DE-3 Query Performance & Optimization: Compares baseline star-schema SQL against pre-aggregated summary tables (sum_ier_*) and DuckDB ART indexes across 5 repetitions per query. All 5 IER analytical queries (Q11-Q15) achieved 1.7x to 3.2x speedups (3.7-5.9 ms optimized vs 6.7-14.8 ms baseline) with 100% identical result sets.",
                    ]),
                    ("table", (
                        ["Query ID", "Baseline (ms)", "Optimized (ms)", "Speedup", "Identical?"],
                        [
                            ("Q11_ier_stockout_overstock_wh", "12.1", "5.9", "2.1x", "YES"),
                            ("Q12_ier_expiry_risk_matrix", "8.4", "4.7", "1.8x", "YES"),
                            ("Q13_ier_fefo_compliance_wh", "14.8", "4.6", "3.2x", "YES"),
                            ("Q14_ier_replenishment_otif", "6.7", "3.7", "1.8x", "YES"),
                            ("Q15_ier_batch_yield_by_plant", "7.4", "4.4", "1.7x", "YES"),
                        ],
                    )),
                ]),
            ],
        )

        # Page 2
        render_page(
            pdf,
            "Problem-Solving Approach: IER DWH & IER BI Architecture",
            "Milestone 3 (Phase 2 Milestone 1) | Dimensional Modeling & Orchestration",
            [
                ("3. Problem-Solving Approach for IER DWH", [
                    ("p", "We applied Kimball's 4-step dimensional modeling methodology across three distinct supply chain business processes, sharing conformed dimensions (dim_date, dim_medicine SCD Type 2) with Phase 1 to prepare for the Phase 4 Enterprise Fact Constellation:"),
                    ("b", [
                        "Three Complementary Fact Grains: (1) fact_inventory_snapshot (Periodic Snapshot: 1 warehouse lot x 1 day, semi-additive closing stock and at-risk USD); (2) fact_replenishment (Transaction Fact: 1 inbound shipment line with OTIF, delay days, and freight cost); (3) fact_batch_production (Accumulating Snapshot: 1 manufacturing order tracking order -> completion -> release milestones and yield %).",
                        "Conformed & Specialized Dimensions: Reused dim_date (via 8 role-playing views such as dim_snapshot_date, dim_expiry_date, dim_dispatch_date) and dim_medicine (SCD2). Added dim_warehouse, dim_plant, dim_carrier, dim_batch, dim_storage_zone, dim_inventory_flags (junk dimension), and dim_expiry_bucket (static 30/60/90-day banding).",
                        "Incremental Idempotent ETL: Used etl_loaded_batches in DuckDB combined with SHA-256 file deduplication in ingest.py and NOT EXISTS guards in SQL so re-runs never duplicate facts or wipe historical snapshots.",
                    ]),
                ]),
                ("4. Problem-Solving Approach for IER BI", [
                    ("p", "Because Grafana connects to PostgreSQL rather than DuckDB directly, we extended publish_bi.py to materialize five pre-aggregated DuckDB summary tables (sum_ier_warehouse_daily, sum_ier_expiry_matrix, sum_ier_fefo_warehouse, sum_ier_replenishment_month, sum_ier_batch_production) into Postgres bi_ier_* tables at the end of every DAG run."),
                    ("b", [
                        "BI-4 (Stockout & Overstock Monitoring): Uses latest snapshot_date filtering for point-in-time closing stock and capacity utilization, paired with daily time-series trends and warehouse-level stockout/overstock bar charts.",
                        "BI-5 (Near-Expiry Risk Matrix): Surfaces financial exposure (closing_qty * SCD2 unit_manufacturing_cost_usd) across 1-30, 31-60, 61-90, and 90+ day buckets by warehouse and therapeutic class.",
                        "BI-6 (FEFO Compliance & Replenishment OTIF): Tracks FEFO adherence %, carrier/mode OTIF %, freight cost, and plant batch yield %.",
                    ]),
                ]),
            ],
        )

        # Page 3
        render_page(
            pdf,
            "Implementation Problems Faced & Solutions",
            "Milestone 3 (Phase 2 Milestone 1) | Engineering Challenges & Resolutions",
            [
                ("5. Implementation Problems in IER DWH & Solutions", [
                    ("table", (
                        ["Problem Encountered", "Root Cause", "Implemented Solution"],
                        [
                            ("Date format mismatch (Phase 1 vs 2)", "Phase 1 used DD-MM-YY; IER CSVs use ISO YYYY-MM-DD", "Used safe_iso_date() in validate.py and TRY_CAST in DuckDB SQL"),
                            ("Semi-additive inventory trap", "Summing closing_qty across days inflates stock 30x", "Kept daily grain in sum_ier_warehouse_daily; KPIs filter MAX(snapshot_date)"),
                            ("Carrier natural key collisions", "Same CarrierID operates across Air and Road modes", "Defined composite natural key (carrier_id, transport_mode) on dim_carrier"),
                            ("Dynamic expiry bucketing", "DaysToExpiry changes daily per lot", "Created static dim_expiry_bucket with min_days/max_days range join"),
                            ("Missing city/state in WH CSV", "04_warehouse_data lacks city/state columns", "Merged 03_manufacturer_delivery + 04_warehouse_data in etl_wh_agg"),
                        ],
                    )),
                ]),
                ("6. Implementation Problems in IER BI & Solutions", [
                    ("b", [
                        "DuckDB-to-Postgres Boolean & Decimal Typing: Grafana's PostgreSQL plugin requires standard SQL types. publish_bi.py inspects DuckDB DESCRIBE metadata and casts HUGEINT/DECIMAL to DOUBLE PRECISION, integers to BIGINT, and booleans/strings to TEXT ('true'/'false'), ensuring zero query errors in Grafana.",
                        "Multi-Month Refresh Realism in Synthetic Data: Naive random sampling breaks lot continuity and expiry countdowns. generator_ier.py persists active warehouse lots in ier_generator_state.json, decrements DaysToExpiry daily, injects new replenished lots from generated deliveries, and triggers realistic stockouts and near-expiry transitions.",
                        "Dashboard Provisioning Without Manual UI Edits: Defined all 25 IER panels as Python code in make_ier_dashboards.py exporting to grafana/dashboards/bi-*.json, so Grafana auto-loads BI-4, BI-5, and BI-6 within 30 seconds.",
                    ]),
                ]),
            ],
        )

        # Page 4
        render_page(
            pdf,
            "Live Refresh Progression, Dashboard Story & Assumptions",
            "Milestone 3 (Phase 2 Milestone 1) | Verification Across Initial Load + 2 Refreshes",
            [
                ("7. Live Refresh Verification (Initial Load + 2 Refreshes)", [
                    ("p", "The phase2_ier_pipeline DAG was executed for the Initial Load (2023-2025) and two live monthly refreshes (Jan 2026 and Feb 2026). All batches passed validation with 0 violations and updated BI-4, BI-5, and BI-6 in Grafana:"),
                    ("table", (
                        ["Metric", "Initial Load (Dec 25)", "Refresh 1 (Jan 26)", "Refresh 2 (Feb 26)"],
                        [
                            ("Warehouse Snapshots (cum.)", "112,184", "115,749 (+3,565)", "118,969 (+3,220)"),
                            ("Replenishment Lines (cum.)", "999", "1,027 (+28)", "1,055 (+28)"),
                            ("Manufacturing Orders (cum.)", "561", "581 (+20)", "601 (+20)"),
                            ("Latest Closing Stock (packs)", "683,906", "418,473", "321,371"),
                            ("Cumulative Stockout Events", "541", "859", "1,310"),
                            ("Cumulative Overstock Events", "3,803", "3,866", "3,946"),
                            ("Overall FEFO Compliance %", "96.43%", "96.40%", "96.40%"),
                            ("Replenishment OTIF %", "88.99%", "87.93%", "86.54%"),
                        ],
                    )),
                ]),
                ("8. Key Assumptions & Analytical Story", [
                    ("b", [
                        "Overstock Threshold: A lot is flagged as overstocked when closing_qty > 85% of allocated_bin_capacity_packs.",
                        "Financial At-Risk Valuation: Computed at ETL load time as closing_qty * unit_manufacturing_cost_usd from the SCD2 dim_medicine version active on snapshot_date. As of 2026-02-28, total <=90-day at-risk value is $257,986.75 (60,310 packs), with $219,582.10 in the critical 1-30 day window.",
                        "Operational Story: While FEFO compliance remains strong at 96.40%, declining OTIF (88.99% -> 86.54%) and rising stockout events (541 -> 1,310) highlight specific warehouse/carrier bottlenecks that BI-4 and BI-6 pinpoint for replenishment prioritization.",
                    ]),
                ]),
            ],
        )
    print("Saved", out)


if __name__ == "__main__":
    save_dwh_excel()
    save_bi_excel()
    save_report_pdf()
