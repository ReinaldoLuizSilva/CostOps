# Azure cost data is collected from the native FOCUS export, read-only, with the dataset version pinned to 1.2-preview

CostOps collects Azure cost data by reading the files of a native Cost Management export of the `FocusCost` dataset, version `1.2-preview`, delivered to the `exports` container of the CostOps storage account. The Operator creates the export (by hand in the lab, through Terraform in M4). The CostOps CI identity only reads its files and never creates, changes or runs exports. The Cost Details API is the documented alternative; the Query API is kept for diagnosis and reconciliation only. No alternative collector is built in v0.1.0. The column mapping, the collection rules and everything this decision leaves unverified are in [`docs/mapping/azure-focus-export.md`](../mapping/azure-focus-export.md).

## Evidence (collection spike, Issue #11, 2026-12-01)

The Operator performed every Azure operation by hand on the study subscription: Free Trial billed through an MCA billing account (B-01), subscription scope, test period 2026-11-28 to 2026-11-30, billing currency BRL. No identifier or amount is recorded here.

**Query API** (`2025-03-01`)

- ActualCost and AmortizedCost returned data, at Daily granularity grouped by `ResourceId`: one record with four columns (`PreTaxCost`, `UsageDate` as `yyyyMMdd`, `ResourceId`, `Currency`).
- Actual and amortized totals were equal. The Dimensions API returned 24 dimensions.
- Three HTTP 429 responses occurred. Grouping by `ResourceId` + `ServiceName` was inconclusive because of throttling; `ResourceId` + `ChargeType` and multi-page responses were not tested.

**Cost Details API** (`2025-03-01`)

- ActualCost and AmortizedCost reports were generated (HTTP 202, `Location`, `Retry-After` 20 s, then the completed report).
- Each dataset had 8 records, 67 columns and 9,032 bytes; the schemas matched. Each total equalled the corresponding Query API total exactly.
- The two files had different SHA-256 hashes despite equal totals, so no row-level correspondence between actual and amortized data is assumed.
- The Windows `az.cmd` wrapper mishandled `&` in operation URLs; direct authenticated HTTP requests from PowerShell worked. This was local tooling, not a confirmed API failure.

**Native FOCUS export**

- One-time export of dataset `FocusCost` version `1.2-preview`, CSV without compression, partitioning and overwrite on, schedule inactive.
- Manifest version `2024-04-01`, one data part. The CSV had 8 records, 105 columns and 14,014 bytes; the manifest's byte and row counts matched the file.
- `BilledCost` totals equalled ActualCost exactly and `EffectiveCost` totals equalled AmortizedCost exactly; the currency matched across all datasets.
- Populated in every record: `BilledCost`, `EffectiveCost`, `BillingCurrency`, `ResourceId`, `ResourceName`, `ResourceType`, `ServiceName`, `ServiceCategory`, `ChargeCategory`, `ChargePeriodStart`, `ChargePeriodEnd`, `SubAccountId`, `ProviderName`, `RegionId`, `Tags`, and also `BillingAccountId` and `x_ResourceGroupName`. `x_ResourceType` was populated.
- Observed values of non-identifying columns: `ChargeCategory` `Usage`; `ChargeClass` empty; `ChargeFrequency` `Usage-Based`; `ServiceName` `Storage Accounts`; `ServiceCategory` `Storage`; `ServiceSubcategory` `Storage Platforms`; `ResourceType` `Storage account`; `ProviderName` `Microsoft`; `RegionId` `eastus`; `PricingCategory` `Standard`.
- Structural details (encoding, header, formats, schema divergence from Microsoft's documentation) are in the mapping document.

**Security of the lab destination**

- Shared Key access disabled, anonymous blob access disabled, TLS 1.2 minimum, public network access enabled (ADR-0008).
- The export writes with its system-assigned managed identity, which holds Storage Blob Data Contributor on the `exports` container.
- The CostOps user-assigned identity holds Storage Blob Data Reader on that container and keeps Reader on the subscription.
- An actual read through the CostOps OIDC identity was not tested.

**Cost Analysis.** For the same subscription and dates, the portal showed an Actual Cost greater than zero and below BRL 0.01. The APIs' total falls inside that interval. This is a comparison within the portal's displayed precision, not an exact reconciliation. The reconciliation between the APIs was exact.

**Latency.** Costs dated 2026-11-30 were visible on 2026-12-01. No records were returned for 2026-11-28 or 2026-11-29; that does not prove zero cost or complete ingestion.

## Considered Options

- **Native FOCUS export (chosen).** It delivers the FOCUS columns CostOps already uses (ADR-0002) with Microsoft's own mapping: billed and amortized cost in one file, charge category, service category, and resource group. It is file-based and documented with a manifest that allows integrity checks. Each run covers a bounded period, declared in its manifest and at most one calendar month, not necessarily a whole month. CostOps therefore knows exactly which days of a partition a run covers, which whole-partition replacement needs (ADR-0003). It is supported for MCA at subscription scope, and the CI identity only needs read access to one container.
- **Cost Details API.** It worked, but the collector would have to request and poll a report for every month in the window, and own the mapping from 67 legacy columns to FOCUS. The roles it needs at the scope and identity CostOps would use were not tested; the spike called it as the Operator. It stays the documented alternative if exports become unusable.
- **Query API.** Aggregated rows with at most two grouping dimensions and a tight quota (three 429s in a small spike). It cannot carry the full Cost Record (charge category, region, tags, resource group together) without many grouped calls. It stays for diagnosis and exact reconciliation.
- **Letting the CI identity run exports on demand** (a one-time export per month in the window, every run). It would refresh the whole window automatically, but it needs permissions to change Cost Management exports and to have the export's identity granted roles, which contradicts the least-privilege identity of ADR-0006. Rejected.

## Consequences

- **Re-collection is partly Reprocessing.** The Re-collection Window stays at 45 days, but the daily month-to-date export plus Microsoft's documented refresh of the previous month on days 1–5 does not guarantee that every day of the window is refreshed from the source. This is accepted for v0.1.0 through an explicit errata to BR-05. Newer data for older months comes only from a Source Refresh started by the Operator: a one-time export plus a Targeted Re-collection, which remain the way to correct Final partitions.
- **Day status follows the source, not the run.** Day statuses are computed from the export run's `submittedTime`, never from the Collection Run date (errata to BR-14 and BR-10). A Final partition can therefore keep Incomplete days.
- **Safer replacement.** An export that is older than, or covers less than, the published partition never replaces it. Content and metadata unchanged since the last publication are not rewritten.
- **Source health is monitored.** A scheduled export older than 48 h (configurable) ends the run as a partial failure (new FS-22). A fresh source still does not mean financially complete data.
- **Preview lifecycle risk.** `1.2-preview` is the only FOCUS version Microsoft's schema index lists as current (read 2026-12-01). The observed header already differs from Microsoft's documented 1.2-preview table: two columns missing, two present that the page lists only for FOCUS 1.0, and three pairs in a different order. Validation is therefore strict on dataset type, version and the columns the contract uses, and tolerant of order and of columns the contract does not use (FS-05 policy). A change of dataset version is a schema change: it is refused until the mapping, this ADR and the Cost Record schema version are updated together (ADR-0002). The manifest version (`2024-04-01`) is validated separately, as a parser concern, and an unknown one is refused too.
- **Safe source selection.** A source is identified by its full context (directory, export name, month folder and run ID), not by run ID alone. An invalid manifest, a tie between equally recent sources, or a source that changes while it is read fails the partition explicitly. There is never a silent fallback to another source.
- **Terraform.** ADR-0007 keeps the export in Terraform, but the `azurerm_subscription_cost_management_export` documentation lists only `ActualCost`, `AmortizedCost` and `Usage`, CSV only, with no partitioning or identity settings. #21 must verify this and will likely need `azapi_resource` for `Microsoft.CostManagement/exports`.
- **Storage cost.** Daily overwrites in `exports` create previous blob versions (ADR-0008). They must be covered by the lifecycle policy within the existing budget; exports are free but their storage, operations and versions are not.
- **Fixtures are synthetic.** The contract fixtures reproduce the observed structure with invented values, not anonymized real responses.
- **Other Clients.** A MOSP-billed Client has no FOCUS export and would need the documented alternative and its own mapping.

## Limitations (not verified)

| Item | Status |
|---|---|
| Previous-month refresh on days 1–5 | Documented by Microsoft, not observed; observation planned for 1–5 January 2027 (protocol in the mapping document), result tracked in Issue #24 |
| Metadata of scheduled month-to-date runs (`timeFrame`, `executionType`, coverage) | Not observed; the spike export was one-time |
| `endDate` inclusive or exclusive | Inclusive, observed for one one-time export (`Custom`, `OnDemand`); the API reference does not state it unambiguously. Scheduled runs confirmed in #22 |
| Several data parts per export | Not observed; four behaviours unverified |
| Read of `exports` through the CostOps OIDC identity | Not tested |
| Query API pagination and page size | Not tested; not needed by this mechanism |
| Meaningful tags | Not established |
| Microsoft's support lifecycle for `1.2-preview` | No date found |
