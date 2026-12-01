# Cost Records follow a subset of FinOps FOCUS, without full conformance

The normalized Cost Record uses the column names and semantics of the FinOps Open Cost and Usage Specification (FOCUS), restricted to the columns the MVP needs: `BillingAccountId`, `SubAccountId`, `ResourceId`, `ServiceName`, `ServiceCategory`, `ChargeCategory`, `BilledCost`, `EffectiveCost`, `BillingCurrency`, `ChargePeriodStart`, `ChargePeriodEnd` (exclusive) and tags, plus CostOps-specific columns (`ClientId`, `Provider`, a collection identifier). FOCUS already encodes hard-won distinctions (billed vs amortized cost, charge categories, charge vs billing period, currency), GCP and OCI export it natively, and its vocabulary is recognized by FinOps practitioners; inventing our own model would rediscover those problems and make every new provider a bespoke mapping.

## Considered Options

- **Own model** (README draft: provider, account, service, resource, tags, cost, period): rejected, see above.
- **Full FOCUS conformance**: rejected; dozens of columns and validation rules are disproportionate for a ~40 h MVP.

## Consequences

- Azure's native FOCUS export is unavailable for MOSP (pay-as-you-go) billing accounts, so the Azure collector maps Cost Management API output to FOCUS itself. That mapping is documented per provider.
- `BilledCost` and `EffectiveCost` are both stored even when equal (no reservations/savings plans in the study subscription).
- History is persisted in this shape, so changing the model later means migrating stored data.

## Amendments (2026-11-27, specification phase)

- **Reference version: FOCUS 1.2.** It is the version Microsoft's FOCUS dataset and GCP's FOCUS export document against; every column in the subset exists since FOCUS 1.0, so later versions remain reachable.
- **No fabricated values.** Each column is classified as Required, Optional, Declared (supplied by the Operator in the Client Registry), Derived (only by a rule documented by the provider or by this specification) or Unavailable (stored as null). A value the provider does not supply is never invented.
- **Internal schema version.** Every partition records the CostOps Cost Record schema version and the FOCUS reference version. A breaking schema change bumps the version and is migrated by re-normalizing from Raw Extracts (within retention) or by an explicit transformation.

## Amendments (2026-12-01, M1, Issue #11)

- **Azure MCA uses Microsoft's own FOCUS mapping.** The first consequence above assumed a MOSP-billed study subscription. It is billed through an MCA billing account, and the collection spike confirmed that the native FOCUS export (`FocusCost`, dataset version `1.2-preview`) is available at its subscription scope. The Azure collector therefore reads the FOCUS columns Microsoft produces instead of mapping legacy Cost Management columns itself ([ADR-0009](0009-azure-native-focus-exports-for-collection.md)). The MOSP statement still holds for any future MOSP-billed Client, which would need its own mapping.
- **Per-column Azure classes.** The Azure source and class of every Cost Record column, including the changes from the provisional contract (`ChargeCategory` and `ServiceCategory` now supplied by the provider, `ChargePeriodEnd` supplied and validated instead of derived), are in [`docs/mapping/azure-focus-export.md`](../mapping/azure-focus-export.md). `BilledCost` and `EffectiveCost` were both populated on every observed row; both are still stored, and the Cost Basis rule (one basis per Client per Report) is unchanged.
- **Provider dataset version is part of the schema.** Microsoft's `1.2-preview` dataset already differs from its own documented column list (four names and three pairs in a different order; none used by the Cost Record). Partitions record the provider dataset type and version, and a different version is refused until the mapping and the Cost Record schema version are updated together.
