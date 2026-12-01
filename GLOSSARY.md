# CostOps

CostOps builds a consolidated, historical view of cloud resources and their costs across providers, so that whoever administers those environments can see what exists, what it costs, and what changed.

## Language

### People and organizations

**Operator**:
The person who runs a CostOps installation and reads its output. In the MVP there is exactly one Operator.
_Avoid_: User, admin

**Client**:
An organization whose cloud environments are analyzed by CostOps; every collected fact belongs to exactly one Client. The MVP has a single Client, but the concept exists from the start.
_Avoid_: Customer, tenant, organization

**Client Registry**:
The explicit declaration of the Clients and the Sub Accounts that belong to each. Only declared Sub Accounts are collected; Sub Accounts are never auto-discovered.
_Avoid_: Config, account list, discovery

### Provider accounts

**Billing Account**:
The provider-side entity that receives the invoice (an Azure billing account, a GCP billing account, an OCI tenancy). One Billing Account may pay for Sub Accounts of several Clients.
_Avoid_: Payer, invoice account

**Sub Account**:
The provider-side container that holds Resources and is the unit of collection: an Azure subscription, a GCP project, an OCI tenancy. Each Sub Account belongs to exactly one Client.
_Avoid_: Subscription, project, account (when speaking generically)

### Inventory and cost

**Resource**:
A provisioned object in a cloud provider, identified by the provider's own resource identifier, normalized by that provider's comparison rule (for Azure, case-insensitive). The original form is kept for display.
_Avoid_: Asset, item, service instance

**Inventory Snapshot**:
The set of Resources that existed in one Sub Account at one point in time, with their descriptive attributes (name, type, region, grouping, tags). One is taken per Collection Run and kept as history.
_Avoid_: Inventory list, asset list

**Cost Record**:
A monetary charge for a period, attributed to a provider service and, when the provider allows it, to a Resource. Cost Records and Inventory Snapshots are independent: a charge may have no Resource, a Resource may have no charge, and a charge may refer to a Resource that no longer exists.
_Avoid_: Bill line, invoice item, usage record

**Billing Currency**:
The currency in which the provider invoiced a Cost Record. Amounts are always kept in their Billing Currency and never converted when stored.
_Avoid_: Currency (unqualified), local currency

### Time and data finality

**Charge Period**:
The span of time a Cost Record covers. In CostOps it is always one calendar day in UTC.
_Avoid_: Usage date, billing date

**Comparison Period**:
The unit used to compare cost over time: a calendar month in UTC.
_Avoid_: Billing period (that is the provider's invoice cycle, which may not align with calendar months)

**Provisional**:
The state of a Cost Record whose Charge Period is still inside the Re-collection Window, so the provider may still restate it. Provisional Cost Records are replaced on re-collection.
_Avoid_: Estimated, draft

**Final**:
The state of a Cost Record whose whole charge month lies outside the Re-collection Window; it is no longer re-collected except by a Targeted Re-collection. Finality concerns re-collection only: it does not change any day's status, so a Final partition can still contain Incomplete Days.
_Avoid_: Closed, settled

**Re-collection Window**:
The trailing number of days (45 by default) that every scheduled Collection Run collects again, long enough to cover any provider's billing cycle and adjustment period. Collecting a month again reads the newest provider data available for it; for a provider export that may be only Reprocessing, so the window does not by itself guarantee a Source Refresh of every day in it.
_Avoid_: Cutoff, lookback

**Incomplete Day**:
A Charge Period that was among the most recent days (3 by default) when the provider produced the source of its published data, so its cost may still be only partially reported. It is measured from the source's own timestamp, never from when CostOps read it. Incomplete Days are shown as such and excluded from comparisons and anomaly detection.
_Avoid_: Partial day, pending day

**Collection Gap**:
A Charge Period not covered by any successfully published collection, or lying outside or after what that collection's source covers. A Collection Gap is missing data, never zero cost.
_Avoid_: Missing day, zero day

### Collection

**Collection Run**:
One execution of CostOps that fetches provider data for a set of Sub Accounts and Charge Periods and turns it into Cost Records and Inventory Snapshots.
_Avoid_: Job, sync, import

**Targeted Re-collection**:
A Collection Run requested explicitly by the Operator for named charge months, used for initial backfill and for correcting Final data. It is the only way a Final partition is rewritten. When newer provider data is needed, the Operator first triggers a Source Refresh (for Azure, a one-time export); CostOps never triggers one itself.
_Avoid_: Backfill job, manual fix, force refresh

**Source Refresh**:
A new production of cost data by the provider, such as a new export run, scheduled or requested by the Operator. Only a Source Refresh brings newer provider data or can turn an Incomplete Day into a complete one.
_Avoid_: Refresh (unqualified), re-export

**Reprocessing**:
Reading provider data that already existed, such as an earlier export run, and turning it into Cost Records again. It never brings newer data, never changes a day's status, and leaves an equivalent published partition unchanged.
_Avoid_: Re-collection (when no Source Refresh happened), reload

**Raw Extract**:
The provider data behind a published partition, kept exactly as received, before any normalization. For a provider export it is one export run's files, archived once per source run and reused when that source is reprocessed.
_Avoid_: Dump, landing data, raw file

**Synthetic Dataset**:
Generated, deterministic Raw Extracts shaped exactly like a provider's real data, describing a fictitious Client and its scenarios (baseline, injected spike, new service, deleted Resource, restatement, Incomplete Days, second currency). It never contains real data.
_Avoid_: Mock data, fake data, sample data

### Analysis

**Baseline**:
The expected daily cost of one (Sub Account, service, Billing Currency) series, derived from its recent complete history.
_Avoid_: Average, normal cost, forecast

**Cost Basis**:
The single cost measure (EffectiveCost or BilledCost) used for every figure and verdict in one Client's Report. Cost Bases are never mixed within a Report.
_Avoid_: Cost type, cost metric

**Cost Anomaly**:
A complete day on which a series' cost rises above its Baseline beyond both a statistical threshold and a minimum absolute amount, or on which a service shows cost for the first time in a Sub Account above that minimum. A Cost Anomaly only informs; it never triggers actions on Resources.
_Avoid_: Spike, alert, outlier

**Report**:
The periodic summary of one Client's cost: data freshness, month-to-date versus the same span of the previous month, top services and largest changes, Cost Anomalies, and Inventory Mismatches.
_Avoid_: Dashboard, statement, invoice

**Inventory Mismatch**:
A disagreement between Inventory Snapshot and Cost Records: a Resource with no cost, or cost attributed to a Resource absent from the latest Inventory Snapshot.
_Avoid_: Orphan, drift
