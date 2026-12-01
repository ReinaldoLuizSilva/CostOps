# Azure native FOCUS export: synthetic contract fixture

Shape of one Microsoft Cost Management export of the `FocusCost` dataset (version `1.2-preview`), as observed in the collection spike of Issue #11 ([ADR-0009](../../../../docs/adr/0009-azure-native-focus-exports-for-collection.md), [mapping](../../../../docs/mapping/azure-focus-export.md)).

**Every value in these files is invented.** The files were written from scratch from the Operator's sanitized structural evidence: column names and order, encoding, formats and presence. They are not real responses, anonymized or otherwise, and contain no identifier, name, tag or amount from any real subscription. The Operator reviews them manually before they are merged (SR-08).

## Files

```
costops-fixture/                              root folder
  costops-fixture-focus-onetime/              export name
    20250301-20250331/                        month folder
      00000000-0000-4000-8000-0000000000d1/   run ID
        manifest.json
        part_0_0001.csv
```

The fixture is a **one-time** export (`timeFrame` `Custom`, `executionType` `OnDemand`), the kind the spike produced and the kind a Targeted Re-collection reads. No fixture of a scheduled month-to-date run exists, because none was observed.

## Observed structure reproduced

- **CSV encoding:** UTF-8 with BOM, CRLF line breaks, a final line break. `.gitattributes` marks these CSV files `-text`, so Git never converts their bytes and the manifest's `byteCount` stays equal to the file size.
- **Header:** unquoted; the **105 column names in the order observed**, which differs from Microsoft's documented table (see the mapping's *Observed schema vs documented reference*).
- **Columns populated** where the spike showed them populated: `BilledCost`, `EffectiveCost`, `BillingCurrency`, `BillingAccountId`, `ResourceId`, `ResourceName`, `ResourceType`, `x_ResourceType`, `x_ResourceGroupName`, `ServiceName`, `ServiceCategory`, `ServiceSubcategory`, `ChargeCategory`, `ChargeFrequency`, `ChargePeriodStart`, `ChargePeriodEnd`, `SubAccountId`, `ProviderName`, `RegionId`, `PricingCategory`, `Tags`, `ListCost`, `ContractedCost`, `x_BillingExchangeRate`. `ChargeClass` and `x_AmortizationClass` are empty, as observed.
- **Value formats:**
  - `SubAccountId` is `/subscriptions/{guid}`; `ResourceId` is an ARM id whose subscription GUID equals `SubAccountId`'s; `BillingAccountId` is a path with six segments starting with `providers`.
  - Charge periods are one UTC day starting at 00:00:00, written `yyyy-MM-ddTHH:mm:ssZ`.
  - `Tags` is a JSON object with four string properties.
  - Decimals use up to 11 fractional digits for `BilledCost` and `EffectiveCost`, 25 for `ListCost` and `ContractedCost`, and 18 for `x_BillingExchangeRate`.
- **Manifest:** these fields, all observed by the Operator's structural check (three other observed fields are omitted; see *Simplifications*):
  - top level: `manifestVersion`, `byteCount`, `blobCount`, `dataRowCount`;
  - `exportConfig`: `exportName`, `dataVersion`, `apiVersion`, `type`, `timeFrame`, `granularity`;
  - `deliveryConfig`: `partitionData`, `dataOverwriteBehavior`, `fileFormat`, `compressionMode`;
  - `runInfo`: `executionType`, `submittedTime`, `runId`, `startDate`, `endDate`;
  - `blobs[]`: `blobName`, `byteCount`, `dataRowCount`.
- **Manifest formats:** `submittedTime` `dddd-dd-ddTdd:dd:dd.dddddddZ`; `startDate`/`endDate` `dddd-dd-ddTdd:dd:ddZ`; `runId` a GUID; `blobName` five segments ending in `part_d_dddd.csv`.

## Simplifications (not observations)

- **Empty columns:** columns outside the list above are empty. Their real population was not captured, and none is used by the Cost Record.
- **Quoting:** standard CSV rules, with quotes only where needed (here, `Tags`) and empty fields written as nothing. The real file quotes at least some data fields; whether it quotes all of them, and how it writes empty fields, was not established. Parsers must use a CSV library, never their own splitting.
- **Manifest field set:** three fields the Operator's structural check observed are **intentionally omitted**, because the reading contract does not use them and they carry identifiers:
  - `exportConfig.resourceId`: a path starting with `subscriptions`, six segments;
  - `deliveryConfig.containerUri`: a path starting with `subscriptions`, eight segments;
  - `deliveryConfig.rootFolderPath`: a string.

  The manifest is not claimed to equal the real one or Microsoft's documented example in full. Key order and JSON formatting are not significant.
- **Coverage:** `startDate` and `endDate` are the first and last days of March 2025 at 00:00:00Z. That follows the inclusive convention observed for one-time exports (mapping, *Declared coverage*), so the declared coverage normalizes to `[2025-03-01T00:00:00Z, 2025-04-01T00:00:00Z)`. A whole-month one-time export was not itself observed; the spike's covered three days.
- **Multiple parts:** a single data part, as observed. Multi-part variants are built inside the tests that need them, naming their assumptions (Issue #14), and are not committed here.
- **Values:** six rows over three days of March 2025 for two storage accounts. The period, row count and amounts are deliberately unrelated to the spike's real data.

## Fictitious values

| Value | Used as |
|---|---|
| `00000000-0000-4000-8000-0000000000c1` | Subscription GUID (`SubAccountId`, `ResourceId`) |
| `00000000-0000-4000-8000-0000000000d1` | Export run ID (`runInfo.runId`, folder name) |
| `/providers/Microsoft.Billing/billingAccounts/costops-fixture-ba/billingProfiles/COSTOPS-FIXTURE-BP` | `BillingAccountId` |
| `rg-costops-fixture` | Resource group |
| `stcostopsfixture01`, `stcostopsfixture02` | Storage account names |
| `costops-fixture`, `costops-fixture-focus-onetime` | Root folder, export name |
| `costops-canary` | Tag value; a canary for log-leak tests (TR-05) |

These GUIDs belong to the fictitious set that the fixture guard (TR-06, Issue #19) must allow. Vocabulary values that identify nothing are kept as observed: `BRL`, `eastus`, `Microsoft`, `Storage Accounts`, `Storage`, `Storage Platforms`, `Storage account`, `Usage`, `Usage-Based`, `Standard`.
