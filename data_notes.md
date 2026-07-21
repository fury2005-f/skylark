# Phase 1 — Data Audit Notes

> Audit performed on the raw CSV exports before monday.com import.  
> These findings drive all normalization logic, column-type decisions, and data-quality caveats in the agent.

---

## 1. Deals Board (`Deal funnel Data.xlsx - Deal tracker.csv`)

### 1.1 Shape
- **346 rows** (including 2 embedded duplicate header rows — lines 52 and 181)
- **12 columns**: Deal Name, Owner code, Client Code, Deal Status, Close Date (A), Closure Probability, Masked Deal value, Tentative Close Date, Deal Stage, Product deal, Sector/service, Created Date

### 1.2 Embedded Header Rows (Critical)
Lines 52 and 181 repeat the header row verbatim inside the data. These must be **filtered out** during ingestion — they are not real deals. They appear to be section separators from the original Excel file.

### 1.3 Column-by-Column Findings

| Column | Content | Issues |
|--------|---------|--------|
| **Deal Name** | Masked anime/cartoon character names | 2 rows with empty name (lines 194, 199). These still have valid data otherwise. |
| **Owner code** | `OWNER_001` through `OWNER_008` | 17 rows (4.9%) missing. Some won entries and some dead entries lack owner. |
| **Client Code** | `COMPANY001` through `COMPANY200` | 2 rows missing (same as embedded headers). |
| **Deal Status** | Categorical | Values: `Open` (49), `Won` (165), `Dead` (127), `On Hold` (2), 2 are header duplicates, 1 empty. **Clean set — use as Status column.** |
| **Close Date (A)** | Actual close date | **91.9% missing** (318/346). Only populated for some Won deals. Format is consistent `YYYY-MM-DD` when present. |
| **Closure Probability** | Text label | Values: `High` (48), `Medium` (22), `Low` (16). **74.6% missing** — mostly Won/Dead deals and Won-Lead Generated entries. 2 values are header duplicates. |
| **Masked Deal value** | Numeric (rupees, no currency symbol) | **52.3% missing** (181/346). Nearly all "Won - A. Lead Generated" entries have no value. When present, values are clean floats (no commas, no ₹ symbol). Range: ~53K to ~751M. |
| **Tentative Close Date** | Target close date | 21.4% missing. Consistent `YYYY-MM-DD` format. |
| **Deal Stage** | Pipeline stage with alpha prefix | 17 distinct values (see below). Well-structured with letter prefixes (A through O, plus "Project Completed"). 2 are header duplicates. |
| **Product deal** | Product mix | Values: `Pure Service` (151), `Service + Spectra` (12), `Spectra Deal` (3), `Hardware` (1), various Dock/DMO combos. **49.1% missing.** |
| **Sector/service** | Business vertical | 12 distinct values (see below). **2.3% missing** (8 rows). Casing is consistent (Title Case). |
| **Created Date** | Deal creation date | 1 missing. Consistent `YYYY-MM-DD` format. |

### 1.4 Deal Stage Values (Full List)
Ordered by pipeline progression:
1. `A. Lead Generated` (74)
2. `B. Sales Qualified Leads` (14)
3. `C. Demo Done` (9)
4. `D. Feasibility` (4)
5. `E. Proposal/Commercials Sent` (28)
6. `F. Negotiations` (13)
7. `G. Project Won` (27)
8. `H. Work Order Received` (46)
9. `I. POC` (3)
10. `J. Invoice sent` (6)
11. `K. Amount Accrued` (2)
12. `L. Project Lost` (42)
13. `M. Projects On Hold` (20)
14. `N. Not relevant at the moment` (19)
15. `O. Not Relevant at all` (18)
16. `Project Completed` (19)

> **Note**: Stages L–O and "Project Completed" are terminal states. G–K represent won/active stages. A–F are pipeline stages.

### 1.5 Sector Values
| Sector | Count |
|--------|-------|
| Mining | 106 |
| Renewables | 111 |
| Railways | 40 |
| Powerline | 26 |
| Others | 28 |
| Construction | 9 |
| DSP | 7 |
| Tender | 5 |
| Manufacturing | 2 |
| Security and Surveillance | 1 |
| Aviation | 1 |

> Casing is consistent. No trailing spaces detected. "Tender" appears to be a deal type rather than a sector — it cross-cuts other sectors.

### 1.6 Key Data Quality Observations
- **Close Date (A) is 91.9% empty** — cannot be used as a reliable filter for most queries. Tentative Close Date is the more useful date for pipeline analysis.
- **Deal value missing for 52.3% of rows** — heavily skewed: almost all "Won - Lead Generated" entries have no value. Pipeline totals will be understated if these are included without caveat.
- **2 embedded header rows** must be excluded or they'll corrupt counts/filters.
- **2 rows with no Deal Name** — still valid records, should be preserved.
- **Dates are all YYYY-MM-DD** — no format inconsistency (clean export).
- **No currency symbols or commas** in numeric fields — direct float parsing works.

---

## 2. Work Orders Board (`Work_Order_Tracker Data.xlsx - work order tracker (1).csv`)

### 2.1 Shape
- **176 data rows** (after header on row 2; row 1 is entirely empty commas)
- **38 columns** — significantly wider than Deals
- Row 1 is an empty row of commas (not a header, not data)

### 2.2 Column Inventory

**Identification:**
| Column | Notes |
|--------|-------|
| `Deal name masked` | Same masking as Deals board. 1 empty (line 178). |
| `Customer Name Code` | Uses `WOCOMPANY_XXX` format — **different namespace from Deals' `COMPANY_XXX`**. Not directly joinable. |
| `Serial #` | Format: `SDPLDEAL-XXX`. Unique per work order. |

**Project Classification:**
| Column | Notes |
|--------|-------|
| `Nature of Work` | `One time Project` (125), `Annual Rate Contract` (14), `Proof of Concept` (15), `Monthly Contract` (10). 12 missing (6.8%). |
| `Sector` | 6 values: Mining (100), Renewables (51), Railways (13), Powerline (6), Others (4), Construction (2). Consistent casing. |
| `Type of Work` | Multi-value field (comma-separated). ~28 distinct combinations. Primary types: Topography Survey: RGB, LiDAR Survey, Hydrology, etc. |
| `Is any Skylark software platform...` | `NONE` (127), `SPECTRA` (33), `DMO` (2), `SPECTRA + DMO` (2). 12 missing. |

**Dates:**
| Column | Format | Missing |
|--------|--------|---------|
| `Data Delivery Date` | YYYY-MM-DD | 67.0% |
| `Date of PO/LOI` | YYYY-MM-DD | 0.6% |
| `Probable Start Date` | YYYY-MM-DD | 10.2% |
| `Probable End Date` | YYYY-MM-DD | 10.8% |
| `Last invoice date` | YYYY-MM-DD | 50.6% |

> All dates are consistently YYYY-MM-DD. No format mixing.

**Execution & Status:**
| Column | Values | Missing |
|--------|--------|---------|
| `Execution Status` | Completed (117), Ongoing (25), Not Started (11), Pause/struck (4), Partial Completed (2), Executed until current month (12), Details pending from Client (1) | 2.3% |
| `WO Status (billed)` | Open (24), Closed (78) | 42.0% |
| `Billing Status` | Update Required (12), BIlled (3, note typo), Partially Billed (3), Not Billable (7), Stuck (3) | 84.1% |
| `Invoice Status` | Fully Billed, Partially Billed, Not billed yet, Billed- Visit X, etc. | 36.4% |

**Financial (all in Rupees, masked):**
| Column | Issues |
|--------|--------|
| `Amount in Rupees (Excl of GST) (Masked)` | 1 `#VALUE!` error (row 82, Luffy/SDPLDEAL-085). All others are clean floats. |
| `Amount in Rupees (Incl of GST) (Masked)` | 0 where #VALUE! in excl column |
| `Billed Value...` (Excl & Incl) | 35.8% missing (unbilled WOs) |
| `Collected Amount...` | 55.7% missing |
| `Amount to be billed...` (Excl & Incl) | Computed fields |
| `Amount Receivable` | Computed field |

**Quantities:**
| Column | Notes |
|--------|-------|
| `Quantity by Ops` | 75.6% missing. Mixed units — some numeric, some include units like "HA", "KM", "MW". |
| `Quantities as per PO` | Text field with units embedded: "5360 HA", "350 KM", "40MW", "57.55 HA", "1,310.850". |
| `Quantity billed (till date)` | 86.9% missing |
| `Balance in quantity` | 10.8% missing; some negative values |

### 2.3 Key Data Quality Observations

1. **Row 1 is empty** — the header is actually row 2. Import must skip row 1.
2. **`#VALUE!` error in row 82** (Luffy, SDPLDEAL-085, Thermography) — the Amount (Excl GST) field contains a spreadsheet error string. Must handle gracefully — flag as unparseable, don't drop the row.
3. **Customer Name Codes use a different namespace** (`WOCOMPANY_XXX`) than Deals (`COMPANYXXX`). **Cross-board joins on customer code are NOT directly possible.** The only reliable join key is `Deal name masked` ↔ `Deal Name`.
4. **Sector values are a subset** of Deals sectors — WO has 6 sectors vs Deals' 12. "DSP", "Tender", "Security and Surveillance", "Aviation", "Manufacturing" exist only in Deals.
5. **Quantity fields are messy** — mixed units, text with numbers, commas in numbers (e.g., `"1,310.850"`). These need careful parsing if used.
6. **Billing Status has a typo**: `BIlled` (capital I) vs presumably `Billed`.
7. **Several columns are 100% empty**: `Expected Billing Month`, `Actual Collection Month`, `Collection status`, `Collection Date`.
8. **"Executed until current month"** status for Monthly/Annual contracts — this is an ongoing status, not terminal.
9. **Document Type** is clean: Purchase Order (141), LOA/LOI (10), Email Confirmation (11).
10. **Last executed month** — when present, it's a month name (e.g., "Dec", "June", "May"). Only populated for recurring contracts.

---

## 3. Cross-Board Join Analysis

### 3.1 Join Key
- **`Deal name masked`** (Work Orders) ↔ **`Deal Name`** (Deals)
- Customer codes use **different namespaces** and cannot be directly joined.
- The deal name is a masked identifier (anime character name), not a unique key in the Deals table (some names appear multiple times for different deals).

### 3.2 Sector Alignment
| Sector | In Deals | In WO | Notes |
|--------|----------|-------|-------|
| Mining | ✓ (106) | ✓ (100) | Core sector in both |
| Renewables | ✓ (111) | ✓ (51) | Core sector |
| Railways | ✓ (40) | ✓ (13) | Present in both |
| Powerline | ✓ (26) | ✓ (6) | Present in both |
| Construction | ✓ (9) | ✓ (2) | Present in both |
| Others | ✓ (28) | ✓ (4) | Present in both |
| DSP | ✓ (7) | ✗ | Deals only |
| Tender | ✓ (5) | ✗ | Deals only — likely deal type, not sector |
| Manufacturing | ✓ (2) | ✗ | Deals only |
| Aviation | ✓ (1) | ✗ | Deals only |
| Security & Surveillance | ✓ (1) | ✗ | Deals only |

### 3.3 Cross-Board Query Implications
For questions like "which sectors have deals in progress but no active work orders":
- Join on deal name masked, then compare sector + status across boards
- Sector-level aggregation is possible since the values are consistent where they overlap
- Client-level aggregation requires going through the deal name, not customer codes

---

## 4. Decisions for Phase 2 (monday.com Import)

Based on this audit:

| Column | Recommended monday.com Type | Rationale |
|--------|---------------------------|-----------|
| Deal Status | **Status** (Open, Won, Dead, On Hold) | 4 clean values |
| Deal Stage | **Status** (17 labels with alpha prefix) | Preserves ordering via prefix |
| Closure Probability | **Status** (High, Medium, Low) | 3 values, small fixed set |
| Sector/service / Sector | **Dropdown** | Fixed small set, consistent values |
| Masked Deal value / Amount fields | **Numbers** | Clean floats (except 1 #VALUE!) |
| All date columns | **Date** | All YYYY-MM-DD, monday.com native |
| Nature of Work | **Status** (4 values) | Small fixed set |
| Execution Status | **Status** (7 values) | Small fixed set |
| Product deal | **Dropdown** | Fixed set, multi-value nature |
| Type of Work | **Text** (not dropdown) | Multi-value comma-separated, too many combinations |
| Quantity fields | **Text** | Mixed units make Numbers type unreliable |

### Data Cleaning Required Before Import:
1. **Remove rows 52 and 181** from Deals (embedded headers)
2. **Handle row 82** in Work Orders (#VALUE! → leave empty or flag)
3. **Remove row 1** from Work Orders (empty row)
4. **Trim whitespace** on all text fields
5. **Do NOT zero-fill missing deal values** — leave empty, surface as data quality caveat
