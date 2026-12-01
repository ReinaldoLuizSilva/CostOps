# Azure → Cost Record mapping: native FOCUS export

How the Azure collector turns Microsoft Cost Management's native FOCUS export into Cost Records (ADR-0002) and how it uses that export to honour the Re-collection Window, day statuses and safe publication. The mechanism itself is decided in [ADR-0009](../adr/0009-azure-native-focus-exports-for-collection.md).

- **Applies to:** Azure Sub Accounts billed through a Microsoft Customer Agreement (MCA), such as the study subscription. MOSP (pay-as-you-go) billing has no FOCUS export; a MOSP Client would need its own mapping (`docs/discovery/research-cost-apis.md`).
- **FOCUS reference version:** 1.2 (ADR-0002). **Provider dataset:** `FocusCost`, dataset version `1.2-preview`.
- **Evidence:** the collection spike of Issue #11 (Operator, 2026-12-01): one one-time export of a three-day range at subscription scope, eight data rows. Only structural evidence (column names, formats, presence, counts) is recorded here; no identifier, name, tag or amount from the real data.
- **Words used here:** *observed* means seen in the spike; *documented* means stated by Microsoft and not observed; *unverified* means neither.

## Source dataset (pinned)

| Setting | Value | Evidence |
|---|---|---|
| Dataset type | `FocusCost` | Observed |
| Dataset version | `1.2-preview` | Observed |
| Manifest version | `2024-04-01` | Observed |
| Export API version | `2025-03-01` | Observed |
| Granularity | `Daily` | Observed |
| File format / compression | `Csv` / `None` | Observed |
| Partitioning | `partitionData: true` | Observed (one data part) |
| Overwrite | `OverwritePreviousReport` | Observed |
| Scope | Subscription | Observed |
| Identity | Export's system-assigned managed identity | Observed |

Two versions are validated, for different reasons, and neither is ever accepted silently:

- **Dataset type and version** must be supported by this mapping. A different one is a schema change: it is refused (FS-05 policy below) until this document, ADR-0009 and the Cost Record schema version are updated together.
- **Manifest version** must be supported by the parser (today `2024-04-01`). An unknown manifest version is refused the same way, until the parser and this document support it.

## Cost Record columns

Classes as in the specification's Data Contract: **Required** (never null), **Optional** (null when the provider has no value for that row), **Declared** (Client Registry), **Derived** (by the stated rule), **Unavailable** (always null). A value is never copied from another column unless the rule below says so.

| Cost Record column | Class | Azure source / rule | Validation | Spike evidence |
|---|---|---|---|---|
| `ClientId` | Required | Client Registry | Registry rules (BR-24) | n/a |
| `Provider` | Required | Constant `Azure`. The FOCUS column `ProviderName` (`Microsoft`) is not part of the subset | — | n/a |
| `CollectionRunId` | Required | The Collection Run that **published** the partition's content (see *Publishing run vs reprocessing run*) | — | n/a |
| `BillingAccountId` | Declared | Client Registry; null if not declared. The FOCUS `BillingAccountId` column is not used | — | Provider column populated 8/8, path form (first segment `providers`, six segments, mixed case) |
| `SubAccountId` | Required | FOCUS `SubAccountId`, original form `/subscriptions/{guid}` | Must equal `/subscriptions/` + the Sub Account GUID declared in the Client Registry, compared case-insensitively; any other form is a schema error | 8/8, `/subscriptions/{guid}` |
| `ResourceId` | Optional | FOCUS `ResourceId`, original form | When present, an Azure Resource Manager id; null when empty (charge without a Resource, kept) | 8/8, ARM form; its subscription GUID equals `SubAccountId`'s in 8/8 |
| `x_ResourceIdNormalized` | Derived | `ResourceId` in lowercase (BR-13); null when `ResourceId` is null | — | n/a |
| `ResourceType` | Optional | FOCUS `ResourceType`: the FOCUS friendly name (e.g. `Storage account`), not the ARM type, which is in `x_ResourceType` and not in the subset. The Inventory Snapshot keeps the ARM type; cost and inventory are matched only by normalized `ResourceId` | — | 8/8 |
| `x_ResourceGroup` | Optional | FOCUS `x_ResourceGroupName` (the Cost Record keeps its own column name) | — | 8/8 |
| `RegionId` | Optional | FOCUS `RegionId` | — | 8/8 |
| `ServiceName` | Required | FOCUS `ServiceName` | Non-empty | 8/8 |
| `ServiceCategory` | Optional | FOCUS `ServiceCategory` | — | 8/8 |
| `ChargeCategory` | Required | FOCUS `ChargeCategory` | One of the FOCUS 1.2 values (`Usage`, `Purchase`, `Tax`, `Credit`, `Adjustment`); anything else is a schema error | 8/8, observed value `Usage` only |
| `ChargePeriodStart` | Required | FOCUS `ChargePeriodStart` | UTC, 00:00:00; inside the partition's charge month (FS-06) and inside the source's declared coverage | 8/8 at 00:00 UTC |
| `ChargePeriodEnd` | Required | FOCUS `ChargePeriodEnd` | Must equal `ChargePeriodStart` + 1 day (BR-03); otherwise a schema error. It is no longer derived, because the provider supplies it | 8/8 exactly one day |
| `BilledCost` | Required | FOCUS `BilledCost` | Exact decimal (BR-11); never parsed through binary floating point | 8/8; up to 11 fractional digits |
| `EffectiveCost` | Optional | FOCUS `EffectiveCost`; never copied from `BilledCost` | Exact decimal (BR-11) | 8/8; up to 11 fractional digits |
| `BillingCurrency` | Required | FOCUS `BillingCurrency` | ISO 4217 code | 8/8, `BRL` |
| `Tags` | Optional | FOCUS `Tags`, a JSON object | Empty field → null; `{}` → empty map; a value that is not a JSON object of string keys to string values is a schema error | Valid JSON object with four string properties in the sample; whether the tags are meaningful is not established |

Notes:

- **ChargeCategory, documented vs observed.** Microsoft documents that legacy charge types map to `Usage`, `Purchase`, `Tax` and `Adjustment`, and that refunds appear as `ChargeClass` `Correction` (https://learn.microsoft.com/en-us/cloud-computing/finops/focus/mapping). The spike observed only `Usage`, with `ChargeClass` empty. `ChargeClass` is not in the subset; correction rows are kept as ordinary Cost Records with their (possibly negative) amounts (BR-19).
- **FOCUS 1.2 requirements.** The specification makes both `ChargeCategory` (allowed values `Usage`, `Purchase`, `Tax`, `Credit`, `Adjustment`) and `ServiceCategory` (a fixed list of 19 values) mandatory and non-null (https://focus.finops.org/docs/specification/v1-2/columns/cost-and-usage/charge-category/, https://focus.finops.org/docs/specification/v1-2/columns/cost-and-usage/service-category/; read 2026-12-01). CostOps makes `ChargeCategory` Required and validates its value. `ServiceCategory` stays Optional: CostOps does not use it for any verdict, so a missing value does not justify rejecting a partition, and full FOCUS conformance is out of scope (ADR-0002).
- **Cost Basis.** BR-15 is unchanged: EffectiveCost is the Cost Basis only when populated on every Cost Record in the Report's scope. EffectiveCost was populated on every observed row, and the spike's actual and amortized totals were equal; equality per row is not assumed.
- **Decimal precision.** Largest fractional precision observed: `BilledCost` and `EffectiveCost` 11 digits; `ListCost` and `ContractedCost` (not in the subset) 25 digits; `x_BillingExchangeRate` 18 digits. These are observations, not provider limits. Whether exponent notation can occur was not established; the parser must parse exact decimals and reject, never approximate, a value it cannot represent. The precision and scale of the Parquet/DuckDB decimal type must be validated in the implementation issues (#12), and a value that does not fit fails the partition rather than being rounded.

## Partition metadata (Azure FOCUS source)

In addition to the specification's partition metadata:

| Field | Meaning |
|---|---|
| `SourceRunId` | `runInfo.runId` of the source export run whose files produced the partition |
| `SourceKind` | `scheduled` (the daily export's directory) or `targeted` (an Operator one-time export directory) |
| `SourceDirectory`, `SourceExportName`, `SourceMonthFolder` | Where the manifest was discovered: configured directory, export-name folder, month folder |
| `SourceAsOf` | `runInfo.submittedTime` of that run, UTC |
| `SourceCoverageStartInclusive`, `SourceCoverageEndExclusive` | The period the manifest declares, normalized to a half-open interval and intersected with the charge month (see *Declared coverage*) |
| `SourceDatasetType`, `SourceDatasetVersion`, `SourceManifestVersion` | From the manifest |
| `SourceBlobDigests` | A content digest of every data blob, taken from the consistent read that produced the partition (see *Consistency during retrieval*) |
| `DaysWithRecords` | The Charge Periods on which the source had at least one row for this Sub Account. It is Sub Account level, not per series |
| `CollectionRunId` | The publishing run (see below) |

**Source identity.** A source is identified by (Client, Sub Account, `SourceKind`, `SourceDirectory`, `SourceExportName`, `SourceMonthFolder`, `SourceRunId`), never by `SourceRunId` alone. The same `SourceRunId` found in two different directories, export names or month folders denotes two different sources. The export-name folder must equal the manifest's `exportConfig.exportName`; a mismatch makes the manifest invalid.

`SourceAsOf` is the time the export run was **submitted**, as the manifest records it. It is the conservative reference for when the source was produced; it is not a guarantee that the provider had finished updating its financial data at that time.

Observed formats: `runId` a GUID; `submittedTime` `dddd-dd-ddTdd:dd:dd.dddddddZ` (seven fractional digits); `startDate` and `endDate` `dddd-dd-ddTdd:dd:ddZ`.

### Declared coverage

The manifest's `startDate` and `endDate` name the **first and last covered days, both inclusive**. Evidence from the spike's one-time export (`Custom`, `OnDemand`):

- The range requested in the portal was 2026-11-28 to 2026-11-30.
- The manifest recorded `startDate` `2026-11-28T00:00:00Z` and `endDate` `2026-11-30T00:00:00Z`.
- Every row had `ChargePeriodStart` `2026-11-30T00:00:00Z` and `ChargePeriodEnd` `2026-12-01T00:00:00Z`.

So `endDate` named a day the export covered. This was observed once, for that export type; the Exports API reference does not state it unambiguously. Whether scheduled month-to-date runs follow it is confirmed in #22.

CostOps normalizes the declared coverage to a half-open interval:

- `CoverageStartInclusive` = 00:00 UTC of `startDate`'s day.
- `CoverageEndExclusive` = 00:00 UTC of the day **after** `endDate`'s day.
- A Charge Period is covered when `CoverageStartInclusive ≤ ChargePeriodStart < CoverageEndExclusive`.

A manifest whose `startDate` or `endDate` is not at 00:00:00Z, or whose `endDate` precedes its `startDate`, is invalid until its meaning is confirmed: publication is rejected and the previous partition stays.

## Collection strategy

### Reprocessing and Source Refresh

- **Source Refresh:** the provider produces a new export run (scheduled or one-time). Only a Source Refresh can bring newer provider data.
- **Reprocessing:** a Collection Run reads an export run that already existed and turns it into Cost Records again. It never brings newer data.

With the native export, a scheduled Collection Run that "re-collects" a month may be only Reprocessing: Azure decides when that month's export runs, and CostOps reads what it finds.

### Export layout

Two kinds of directory under the `exports` container, both named in the run configuration:

- **Scheduled source:** one directory, the daily month-to-date `FocusCost` export created by the Operator (Terraform in M4). Only this directory feeds the source-health indicator.
- **Targeted sources:** one or more directories for one-time exports the Operator creates for a Targeted Re-collection (initial backfill, corrections, plan B). They never update the source-health indicator.

Inside each directory Microsoft documents the layout `ExportName/[YYYYMMDD-YYYYMMDD]/[RunID]/` (https://learn.microsoft.com/en-us/azure/cost-management-billing/costs/tutorial-improved-exports). The spike observed blob names of five segments ending in `part_d_dddd.csv`; the meaning of each segment follows the documented layout and was not checked separately.

### Choosing the source of a partition

For each (Sub Account, charge month), a Collection Run goes through five stages in order. Every failure is recorded in the run result with its category; a failure never appears as a successful collection, and the partition's published content stays (BR-08). Other partitions proceed (FS-09).

1. **Discovery.** List the month folders that overlap the charge month, in the scheduled directory and in every configured targeted directory, and the manifests in them. If the listing cannot be completed, for example because throttling persists after bounded retries, the partition fails (`discovery-failed`).
2. **Minimal validation, for selection.** Each discovered manifest is checked for what selection needs, without reading data blobs:
   - The JSON parses.
   - The manifest version, dataset type and dataset version are supported.
   - `runId`, `submittedTime`, `startDate` and `endDate` are present and well-formed: the dates at 00:00:00Z, `endDate` not before `startDate`.
   - `submittedTime` is not later than the Collection Run start.
   - The declared coverage overlaps the charge month.
   - `exportConfig.exportName` equals its export-name folder.

   **If any discovered manifest fails, the partition fails (`invalid-manifest`).** The collector does not skip it to use another candidate, because the invalid manifest might belong to the newest source. Removing or repairing it is an Operator action. The collector never substitutes the blob's modification time, the download time or the Collection Run date for a missing field.
3. **Selection.** The candidate with the latest `SourceAsOf` is selected. If two or more candidates with different source identities share that latest `SourceAsOf`, the partition fails (`ambiguous-source`). Listing order is never used to break a tie.
4. **Full validation of the selected source only:**
   - every blob, read consistently (*Consistency during retrieval*);
   - every row and column (*Validation*).

   A failure fails the partition with its category. There is no fallback to the next candidate.
5. **Comparison with the published partition:**

   | Situation | Outcome |
   |---|---|
   | No published partition (first publication) | Published after full validation |
   | Same source identity; equivalent content (digests or archived Raw Extract) and equivalent metadata | **unchanged**, reason `same-source`: idempotent Reprocessing, nothing is written |
   | Same source identity; different content | **Integrity failure** (`source-content-conflict`); neither the partition nor the archived Raw Extract is overwritten |
   | Same source identity; equivalent content but conflicting metadata (for example a different `SourceAsOf`, coverage or dataset version recorded for the same run) | **Integrity failure** (`source-metadata-conflict`) |
   | Different source identity with the same `SourceAsOf` as the published source | **`ambiguous-source` failure** |
   | Different source identity; valid but older `SourceAsOf` | **unchanged**, reason `older-source`, distinct from `same-source`; it never replaces the partition |
   | Different source identity; newer `SourceAsOf`; declared coverage does not contain the published declared coverage | **Coverage-regression failure (FS-23)**; a partial export never replaces a fuller one |
   | Different source identity; newer `SourceAsOf`; declared coverage contains the published coverage | Published, replacing the partition atomically (ADR-0003) |

No outcome of this procedure, `unchanged` included, alters the separate source-health evaluation (`stale-source`).

### Consistency during retrieval

An export run can be rewritten while CostOps reads it; with overwrite on, a new run replaces the run folder. The selected source is therefore read as one consistent snapshot:

- The manifest and every blob are read pinned to the version seen when reading started: an ETag with conditional reads, a blob version ID, or an equivalent mechanism chosen in #14.
- After the last blob, the manifest is checked again and must be the same version.
- If the manifest or any blob changed, disappeared or appeared during the read, the partition fails (`source-changed`). Nothing mixed or partial is published, no Raw Extract is archived from that read, and the published partition stays. The next run tries again.
- `SourceBlobDigests` and the archived Raw Extract always come from a consistent read.

Declared coverage and records are different things. Declared coverage is the period the manifest says the export covers. A day inside it with no rows has **no records**, which is not proof of zero cost; `DaysWithRecords` keeps that distinction (see *Days without records*).

### Publishing run vs reprocessing run

`CollectionRunId` on Cost Records and in partition metadata names the run that **published** that content. A later run that only reprocesses the same source does not rewrite the partition and does not change `CollectionRunId`. Its own result records the partition as `unchanged`, together with the `SourceRunId` it verified. The run result, not the financial records, is where reprocessing is traced.

### Raw Extracts

A Raw Extract is identified by the source identity (Client, Sub Account, source kind, directory, export name, month folder, `SourceRunId`) and archived once per source run, unchanged, from a consistent read. Reprocessing reuses the archived copy. It is also the only copy of a source run that the export's overwrite later deletes from `exports`. Retention stays as decided (order of 90 days, ADR-0003). A run that would need a Raw Extract that has expired must read the source again, or fail, rather than refer to data that no longer exists.

### Re-collection Window with exports (accepted limitation)

The logical Re-collection Window stays 45 days: every scheduled run collects every charge month that overlaps it, months leave it to become Final, Collection Gaps are reported, and Targeted Re-collection remains available (BR-05, BR-06).

With exports, collecting a month means reading its newest valid export run. That is not an automatic refresh of the last 45 days:

- **Current month:** refreshed by the daily month-to-date export.
- **Previous month:** Microsoft documents that during days 1 to 5 of a month a second daily run refreshes the previous month, and that this run does not appear in the run history. This is **documented but not yet observed** in the CostOps environment. After day 5, no automatic run touches the previous month.
- **Older months still in the window** (a run before day 15 reaches two months back): their newest export run is whatever ran last; reading them again is Reprocessing.

So the daily export plus the documented day 1–5 refresh does **not** guarantee that every day of the window is refreshed from the source. This is an accepted limitation of v0.1.0. Newer data for those months requires a Source Refresh started by the Operator: a one-time export and a Targeted Re-collection.

### Day status (revised BR-14)

Partition status (Provisional / Final) and day status (Complete / Incomplete / Collection Gap) are independent. A day's status is computed from the source of the published partition that covers it, never from the date of the Collection Run that read it. With N = 3 (default) and dates in UTC:

| Condition for a Charge Period `d` | Day status |
|---|---|
| No published partition, or `d` outside the source's declared coverage, or `d` after `SourceAsOf`'s date | Collection Gap |
| `d` covered and `date(SourceAsOf) − d` between 0 and 3 days | Incomplete |
| `d` covered and `date(SourceAsOf) − d` greater than 3 days | Complete |

- Reprocessing never changes `SourceAsOf`, so it never changes a day status. Only a valid, newer Source Refresh with adequate coverage can promote Incomplete days to Complete, and even then completeness is inferred from documented latency, not guaranteed.
- A Final partition can contain Incomplete days, typically the last days of a month whose export never ran more than three days after the month ended. Finality does not promote them. The Report shows them, and a Targeted Re-collection can correct them.
- Incomplete days and Collection Gaps stay out of comparisons and Baselines (BR-17, BR-22).

### Days without records (qualified BR-17)

BR-17 is kept, with its meaning stated explicitly. For a Charge Period in an analysed series, either (Sub Account, service, Billing Currency) or the Sub Account total:

| Day | Value used in comparisons and Baselines |
|---|---|
| No valid coverage (Collection Gap) | None. Never zero; excluded |
| Incomplete | None; excluded |
| Complete, with records in that series | The observed cost |
| Complete, without records in that series | **Zero, by analytical convention**, only when the day lies inside valid declared coverage and every completeness rule holds |

That zero is a convention of the analysis, **not a confirmation from the provider that there were no charges**.

Two levels must not be confused:

- **Series level.** Whether a series has records on a day is read from that series' own Cost Records.
- **Sub Account level.** `DaysWithRecords` is partition metadata: the days on which the source had at least one row for the Sub Account at all. It lets a Report state that a whole Sub Account had no records on a Complete day; it does not decide presence for a series.

No column is added to the Cost Record and no day status is added.

### Source health (`stale-source`)

Measured separately from partition validity and publication, per Sub Account:

1. Consider only export runs of the **scheduled** source directory, across all months, so the month boundary does not raise false alarms.
2. Count a run only if it passes full validation in this Collection Run: manifest, every blob and consistency (*Validation*, *Consistency during retrieval*).
   - A recent manifest whose blobs are missing or invalid does not count, so it cannot make the source healthy.
   - A manifest whose `submittedTime` is missing, invalid or later than the Collection Run start is not a measurement candidate.
   - Targeted one-time exports never count.
3. Age = Collection Run start (fixed once, UTC; FS-18) − the `SourceAsOf` of the newest scheduled run that counts.
4. Age ≤ T (default 48 h, configurable) → healthy. Age > T, or no scheduled run that counts → **`stale-source`**.

`stale-source` ends the run as a partial failure with a non-zero exit code; valid partitions are still published (FS-09).

The Report shows two different timestamps per Sub Account, and must not merge them:

- **Scheduled source as-of:** the `SourceAsOf` of the newest valid scheduled export run, with its freshness. This is what source health is judged on.
- **Partition source as-of:** for each published partition, the `SourceAsOf` of the source that produced its content, whether scheduled or targeted.

A Targeted Re-collection can change a partition's source as-of. It never changes the scheduled source as-of or source health. GitHub's failure e-mail depends on the Operator's notification settings and is not guaranteed; v0.1.0 adds no other notification. A fresh source does not mean financially complete data.

### Validation (BR-08 and FS-05)

The manifest is the authority on which parts exist. File-name sequences are never relied on.

**Manifest and parts.** The minimal validation of the selection stage, plus:

- `blobCount` equals the number of listed blobs, and no blob is listed twice.
- Every listed blob exists and is retrieved completely, inside one consistent read.
- Each blob's size and row count equal its manifest `byteCount` and `dataRowCount`, and the totals equal the manifest's totals.

Supported versions: manifest version `2024-04-01` (parser); dataset `FocusCost` `1.2-preview` (this mapping). Any failure fails the partition, and no partial content is ever published.

**Schema (FS-05):**

- Strict: dataset type and version; presence of every column the Cost Record contract needs (the *Azure source* column above); their types, formats and values.
- Duplicate or ambiguous header names are rejected.
- Optional columns follow their class.
- Column order is not, by itself, a reason to reject.
- Extra columns, or missing columns the contract does not use, are not, by themselves, reasons to reject.

**Rows:** every row belongs to the partition's month and Sub Account (FS-06) and lies inside the declared coverage (half-open interval, *Declared coverage*).

**Parsing:** a real CSV library with UTF-8 BOM handling and standard quoting rules. Hand-splitting lines is not acceptable: a manual header extraction during the spike failed on the real file for a reason that was not determined, while a CSV library read it correctly.

### Targeted Re-collection (Operator procedure)

1. The Operator creates a one-time `FocusCost` export (dataset version `1.2-preview`, CSV, same settings) for each needed month, into a targeted directory. Microsoft allows at most one calendar month per run, up to 13 months back in the portal or 7 years through the REST API.
2. The Operator dispatches the workflow naming those months (W5).
3. The run selects sources by the rules above, so a valid one-time export newer than the published source replaces it, and an older one does not. A one-time export whose manifest is invalid blocks that month (`invalid-manifest`) until the Operator removes or repairs it.

The CI identity never creates, changes or runs exports.

### Permissions

| Principal | Role | Scope | Why |
|---|---|---|---|
| CostOps CI identity | Storage Blob Data Reader | `exports` container | Read export files. Configured in the lab; **an actual read through the CostOps OIDC identity is untested** |
| CostOps CI identity | Reader | Subscription | Inventory and listing visible Sub Accounts (unchanged) |
| Export (system-assigned managed identity) | Storage Blob Data Contributor | `exports` container | Write export files; assigned by Cost Management when the export is created |
| Operator, to create or change the export | Cost Management Contributor (or Contributor) on the subscription, plus `roleAssignments/write` on the storage account | Subscription; storage account | Only when creating or changing the export, not at run time |

## Observed schema vs documented reference

The observed CSV header has 105 columns, the same count as Microsoft's documented FOCUS 1.2-preview table (https://learn.microsoft.com/en-us/azure/cost-management-billing/dataset-schema/cost-usage-details-focus, read 2026-12-01), but not the same names or order:

| | Columns |
|---|---|
| Documented, not observed | `x_PricingCurrency`, `x_SkuMeterName` |
| Observed, not documented for 1.2-preview | `x_InvoiceIssuerId` (position 73), `x_SkuTerm` (position 104) |
| Order differs (documented → observed) | `SkuId, SkuMeter` → `SkuMeter, SkuId`; `SkuPriceDetails, SkuPriceId` → `SkuPriceId, SkuPriceDetails`; `x_SkuPlanName, x_SkuPartNumber` → `x_SkuPartNumber, x_SkuPlanName` |

On the same Microsoft page, `x_InvoiceIssuerId` and `x_SkuTerm` appear in the FOCUS 1.0 table, not in the 1.2-preview one. This is recorded as a fact, not as an explanation. None of the four differing columns is used by the Cost Record. The contract fixtures follow the observed header (`tests/fixtures/azure/focus-export/`).

## Unverified behaviour

- **Previous-month refresh on days 1–5:** documented, not observed. See *Observation protocol*.
- **Scheduled-run metadata:** the spike produced a one-time export (`timeFrame` `Custom`, `executionType` `OnDemand`). The values a scheduled daily month-to-date run writes in `timeFrame`, `executionType`, `startDate` and `endDate` were not observed. Identifying the scheduled source therefore rests on its configured directory first.
- **`endDate` semantics for scheduled runs:** inclusive dates were observed for one one-time export (`Custom`, `OnDemand`; *Declared coverage*). Whether scheduled month-to-date runs use the same convention is confirmed in #22. A manifest date not at 00:00:00Z is rejected until then.
- **Multiple data parts:** not observed (the spike had one). Unverified: whether every part repeats the header, whether every part starts with a BOM, the part-name sequence, and whether every part ends with a line break. #14 must still support several parts, using synthetic variants that name these assumptions. Multi-part support is not experimentally validated.
- **Quoting:** the header is unquoted and some data fields are quoted. Whether every data field is quoted, and how empty fields are written, was not established. The fixtures use standard CSV quoting (quotes only where needed), which is a simplification.
- **Data-plane read through the CostOps OIDC identity:** not tested.
- **Tags:** serialization observed; meaningful tag content not established.
- **Manifest field set:** the Operator's structural check also observed `exportConfig.resourceId` (a path starting with `subscriptions`, six segments), `deliveryConfig.containerUri` (a path starting with `subscriptions`, eight segments) and `deliveryConfig.rootFolderPath` (a string). The reading contract does not use them, and they carry identifiers, so the fixture manifest omits them on purpose. The fixture is not claimed to equal the real manifest or Microsoft's documented example in full.

## Observation protocol: previous-month refresh (January 2027)

Microsoft documents that a daily export created on days 1 to 5 does not produce the previous month, so the first possible observation window is **1–5 January 2027**, and only if a daily scheduled export exists before 31 December 2026.

- **Preconditions:** the subscription is available during the window (the Free Trial's credits expire on 2026-12-29; the Operator reviews the subscription on 2026-12-22 and no automatic upgrade to pay-as-you-go is made), and the Operator explicitly authorizes creating the export. It uses the dedicated scheduled directory.
- **Procedure (Operator, locally):**
  1. Before 31 December, record the December folder's `SourceRunId` and `SourceAsOf`.
  2. After 5 January, record them again.
  3. Also check the December manifest's declared coverage, and manifest and blob integrity.
  4. Share only sanitized results.
- **Reading the result:** a new `runId` alone does not prove a valid refresh. The new run must also be valid and cover December.
- **Outcome:** one of **Observed**, **Not observed** or **Inconclusive**, recorded in `docs/discovery/open-questions.md` and Issue #24. Inconclusive does not by itself block M4.
- **Plan B:** a manual Targeted Re-collection of the previous month, from day 6, when needed and authorized by the Operator. It follows every coverage, integrity and publication rule above. A valid Source Refresh can then promote day statuses under revised BR-14; it is not an absolute guarantee of financial completeness.
- The runbook (#33) documents both, and the experimental export is retired in #35.

## Cost

Exports themselves are free, but the destination is not:

- Blob storage.
- Write and read operations.
- Previous blob versions: daily overwrites create versions under blob versioning (ADR-0008).

The lab already expires previous versions after 14 days; the definitive environment (#21) must ensure its lifecycle policy covers `exports` equivalently, without a redundant rule. All of this stays inside the existing subscription budget (ADR-0007).
