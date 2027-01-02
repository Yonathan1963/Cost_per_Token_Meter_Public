# User Guide

[Deutsch](../de/user-guide.md) · [README](../../README.md)

This guide walks through the web UI and the most common tasks: from the first look at the
demo rack to your own meters, tools, prices and invoices. The terms follow the article
*"What Does a Token Really Cost?"*: **EOT** = output-equivalent tokens, **useful EOT** = EOT
of successful requests, **J per useful EOT** = energy per useful token.

## 1. Sign in

Open the web UI (local: <http://localhost:8080>) and enter an access token. The language
switch EN/DE is at the top right. The menu shows only the pages your role may use.

| Role | Pages |
|---|---|
| operator, finance, auditor | all pages |
| tenant_admin, tenant_viewer | Usage, Invoices, Catalog, Router, Tenants & access (own tenant only) |

New accounts are created by an operator on the page *Tenants & access* or with
`ctm create-principal <name> <role> [--tenant <tenant>]`. The token is shown once; only its
SHA-256 hash is stored.

## 2. Dashboard

![Dashboard](../images/en-dashboard.png)

Choose the period (last 24 hours, 7 days, 30 days, or custom) at the top. The tiles show the
five KPIs of the 90-day pilot in the article plus PUE and adapter health:

| Tile | Meaning | Good sign |
|---|---|---|
| Full cost per 1M useful EOT | all cost of the period divided by useful EOT | stable or falling |
| Energy share of full cost | electricity and demand charge in the full cost | about 6 % in the sample rack |
| Waste ratio | EOT of failed requests over all EOT | low single digit percent |
| Facility energy | IT energy × PUE | |
| Meter gap | rack meter minus the sum of the node meters | stable; a jump means a meter problem |
| PUE (measured) | M1 facility meter over the sum of rack meters | plausible for your site |
| Adapters healthy | adapters read successfully in the last minutes | all |

Below: facility energy per hour and deployment, the cost stack, a table per deployment
(J per useful EOT, cost per 1M useful EOT), a table per tool, and the open alerts.
An operator or finance acknowledges an alert through the API (`POST /api/v1/alerts/{id}/ack`). The version of the
application is at the bottom of every page.

## 3. Meters & adapters

![Meters](../images/en-meters.png)

- **Adapter instances**: one row per device group and protocol, with status, last read,
  last error and the replica (*owner*) that holds its lease.
- **Meters**: every meter with meter point (M1, M2a, M2, M3, M4, M6), parent, adapter,
  last power and last reading. Click a meter to see its hourly energy. The API (`/api/v1/meters/{id}/readings`) also returns the number of intervals per
  hour and how many of them are flagged (estimated or gap-filled).
- **Available adapter types**: the installed adapters with their configuration keys.

How to add your own meters: [adapters.md](adapters.md).

## 4. Allocation

Shows for each hour and deployment: GPU kWh (M4), node overhead (M3 − M4), share of the rack
pool, IT kWh, PUE, facility kWh, useful EOT and J per useful EOT. The sum of IT kWh per hour
equals the measured rack energy.

*Recompute allocation* (operator) recalculates the selected period with the parameters valid
at that time. Use it after you corrected a parameter, a GPU assignment or late meter data.
The worker does this automatically for the last 3 hours.

## 5. Costs & prices

![Costs](../images/en-costs.png)

- **Cost stack per rack**: depreciation, facility, operations, electricity, demand charge,
  and their share.
- **Per deployment**: energy cost, fixed cost, full cost, full cost per 1M useful EOT,
  energy-only cost per 1M useful EOT.
- **Price list per 1M tokens**: price per token class (input, cache write, cache read,
  output, reasoning) = full cost per EOT × weight × (1 + margin).
- *Publish as rate card* (finance): stores the price list with a *valid from* date. Invoices
  use the rate card valid at the time of use. If usage, energy or cost of its period changes
  later and a price would differ by more than 1 percent, the dashboard shows the alert
  `stale_rate_card`. The published prices stay, and you decide whether to publish again.

## 6. Usage

![Usage](../images/en-usage.png)

Tokens per class, requests, failed requests, EOT and useful EOT, grouped by tool, tenant,
deployment, hour or day. A tenant sees only its own tools. Use it for showback: the
first stage of the article's introduction path (showback, shadow bill, chargeback,
external billing).

## 7. Invoices

![Invoices](../images/en-invoices.png)

1. Choose tenant and period (end exclusive, for example 2026-12-01 to 2027-01-01) and click
   *Generate draft invoice* (finance). The contract of the tenant decides the type:
   - **token**: usage per deployment and token class at the rate card prices;
   - **three_part**: capacity fee for reserved GPUs, usage fee, energy adjustment
     (facility kWh × (current delivered price − base price of the contract)).
2. Check the lines. *Trace* shows for each line the hours, deployments, usage records and
   meter readings behind it, with their quality flags. A draft shows live data. A final invoice
   shows the evidence that was frozen with it, and *Show live data* switches to the data of
   today. Invoices that became final before this feature have no evidence, and the page says so.
3. *Finalize* makes the invoice immutable. *Create correction* on a final invoice drafts a new
   one that credits the old lines and charges the period again, so its total is the difference.
   Other invoices of the tenant cannot overlap the period of a final one.
   If usage, prices, energy or the contract changed since the draft, create the draft again
   first. Finalize only after the period has ended.
   Usage that is not decided yet stops both steps; the message names the reason (section 14).
   A draft without lines cannot be finalized.
4. *CSV for ERP* downloads the lines with kWh and CO2e info columns.

## 8. Catalog: models and non-AI tools

![Catalog](../images/en-catalog.png)

A **deployment** is everything that answers requests: a large language model, a small
model, a gradient-boosted tree model, a rules engine, a semantic cache or an external API.
Each has a *tier* (T0 no model, T1 classical ML, T2 small language model, T3 large language
model, T4 reasoning and tools), a *kind* and free **attributes**.

**Characteristics (extensible)** define which attributes exist: key, label in English and
German, data type (number, integer, text, boolean, enum), unit, which kinds they apply to,
and whether they are required. Example: add `quantization` (enum: fp16, fp8, int4) for kind
`llm`, or `trees` (integer) for kind `ml`. After saving, the field appears in the form of
every matching deployment, and the API validates it. No code change is needed.

*Add deployment or tool* creates a new entry. Deployments that run on GPUs get their energy
through GPU assignments (DCGM labels or the registry API). Tools without their own GPUs (T0,
T1 on CPU) get the energy of the nodes they run on, or only a share of fixed cost.

## 9. Router

![Router](../images/en-router.png)

- **What the router reads (last 24 h)**: per deployment and hour: J per useful EOT, cost per
  1M useful EOT, waste, load. This is the input of a cost-aware router (article: *A Router
  That Knows What a Token Costs*).
- **Route policies**: per app and task type (tabular decision, classify, extract, answer,
  generate, agent): allowed tiers, quality metric and target, whether the answer must be
  deterministic, maximum latency, and whether the work may be deferred to hours with cheaper
  or greener power. Tenant admins maintain the policies of their own apps.
- **Route mix**: share of requests and EOT per tier per day. Watching the mix move from T4
  to T0–T2 is the point of the router.

The application measures and prices; it does not route requests itself. Your gateway or
router reads these numbers from the API (`GET /api/v1/router/input`).

## 10. Tenants & access

Tenants, their tools (apps), API keys, contracts and accounts. An API key belongs to one
app, an app to one tenant: this is how the gateway's usage records find their tenant.
Contracts are versioned by *valid from*.

## 11. Parameters

All parameters of the workbook (cells B6 to B39) and the data quality thresholds, each with
current value and history. *Add a new version* never overwrites: you add a value with a
*valid from* date and a scope (global, site or rack; the most specific wins). Examples:
token weights, delivered electricity price, PUE (if not measured), depreciation, margin,
emission factor.

## 12. Excel workbook

- **Import a companion workbook (sample day)**: upload the workbook v1.5 (or your copy with
  your numbers). The day's meter readings and token usage are imported into site `WORKBOOK`,
  rack `WORKBOOK-R1`, and allocated. The dashboard then shows the workbook's results: 530.8
  kWh per day, $0.70 per 1M useful EOT, 2.04 J (A) and 0.38 J (B).
- **Export one rack and day into the workbook layout**: fills the input cells of the
  workbook template with measured data. Excel recalculates the formulas on opening, so you
  can compare the application with your own spreadsheet.
- **Flat export of any period (values only)**: one sheet per result, for your own analysis.

## 13. Audit & jobs

- **Audit log**: every change of registry, parameters, contracts, invoices and accounts,
  with who, when, old and new value. *Verify hash chain* recomputes the chain and reports the
  first broken entry if anybody changed the database directly. It also checks the frozen
  evidence of all final invoices.
- **Usage sources**: which feeds count for which tenant, and which accounts may send for them
  (section 14).
- **Job runs**: every run of the worker (rollup, allocation, quality) with duration and
  result. **Data quality**: meter gap, coverage (share of measured intervals) and PUE per day.

## 14. Sending token usage from your gateway (M5)

Create an account with role `ingest`, then send aggregated records, for example per minute:

```bash
curl -X POST http://localhost:8080/api/v1/ingest/usage \
  -H "Authorization: Bearer $INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"records":[{"ts_start":"2026-12-15T10:00:00Z","ts_end":"2026-12-15T10:01:00Z",
       "api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8",
       "input":21000,"cache_write":14000,"cache_read":300000,"output":11000,
       "reasoning":7000,"requests":9,"failed":0}]}'
```

Sending the same record again replaces it (idempotent). Up to 50,000 records per call. With
OpenTelemetry, send spans' `gen_ai.usage.*` attributes to `/api/v1/ingest/requests`. Never
send prompts or responses: the application does not need them and does not store them.

### Confirm a new source

The first time an account sends usage of a tenant under a new source name (`source`, default
`gateway`, or `request_rollup` for single requests), the application stores the usage but does
not bill it. The dashboard shows the alert `usage_hold` with `UNCONFIRMED_SOURCE`. An operator
opens **Audit & jobs**, checks tenant, source and account in *Usage sources*, chooses *Confirm
source* and enters a reason. The usage that is already stored then counts too.

The account that sent first owns the name. Any other account gets status 403 until an operator
allows it there. You can also confirm a source before its first delivery with
`POST /api/v1/usage/sources`; then allow its account as well:

```bash
curl -X POST http://localhost:8080/api/v1/usage/sources \
  -H "Authorization: Bearer $OPERATOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"tenant_id":"engineering","source":"gateway","action":"confirm","reason":"new gateway, checked"}'
# "action":"allow" and "revoke" also need "account":"<principal id>"
```

Sources that existed before the upgrade are already confirmed.

### More than one feed for the same work

If only one feed reports the usage of an API key, its confirmation is enough. If two feeds
overlap, for example the gateway aggregates and `/api/v1/ingest/requests`, the application
cannot see from totals whether they describe the same work. It holds these hours and does
not bill them until an operator decides:

- **single_source**: one feed (`primary`) counts, the others (`feeds`) are kept as evidence.
- **event_identity**: all feeds send event IDs, and every ID counts once. Add `record_id`,
  `event_namespace` and `events` (`event_id`, `ts`, `status`, tokens) to the usage records.
  The per-request feed uses its `request_id`.

With a policy, every feed that counts must also confirm each full hour with its totals, even
an hour without usage. The per-request feed is called `request_rollup`.

```bash
# the decision
curl -X POST http://localhost:8080/api/v1/usage/policies \
  -H "Authorization: Bearer $OPERATOR_TOKEN" -H "Content-Type: application/json" \
  -d '{"api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8","mode":"single_source",
       "primary":"gateway","feeds":["request_rollup"],
       "valid_from":"2027-01-01T00:00:00Z","reason":"gateway export is contractual"}'

# the confirmation of one hour
curl -X POST http://localhost:8080/api/v1/ingest/coverage \
  -H "Authorization: Bearer $INGEST_TOKEN" -H "Content-Type: application/json" \
  -d '{"windows":[{"ts_start":"2027-01-01T10:00:00Z","ts_end":"2027-01-01T11:00:00Z",
       "api_key_id":"key-eng-coding","deployment_id":"llm70b-fp8","source":"gateway",
       "evidence_ref":"gw-export-4711","requests":540,"failed":0,"input":1260000,
       "cache_write":840000,"cache_read":18000000,"output":660000,"reasoning":420000}]}'
```

`GET /api/v1/usage/holds` lists open hours with the reason. A policy applies from
`valid_from`, which must be a full hour if you confirm full hours. It can start in the past
to resolve hours that are held. Final invoices never change. If usage of a final invoice
changes later, the dashboard shows the alert `late_usage`, and you decide about a correction.

A `request_id` must be unique across all tenants. If a request arrives again with other
content, its hour is held. `GET /api/v1/usage/conflicts` lists these requests, and an operator
decides with `POST /api/v1/usage/conflicts/{id}` and `{"decision":"keep","reason":"..."}`
(the first version counts) or `"replace"` (the later one counts).

If the API answers with status 503, nothing was saved. Send the same call again after the
seconds in `Retry-After`. Status 422 means that the data itself is wrong.

## 15. Using the API

Everything in the UI is available through the REST API; the interactive documentation is at
`/docs`. Examples:

```bash
H="Authorization: Bearer demo-finance-token"
curl -s -H "$H" "http://localhost:8080/api/v1/dashboard?start=2026-12-14T00:00:00Z&end=2026-12-15T00:00:00Z"
curl -s -H "$H" "http://localhost:8080/api/v1/usage?group_by=app"
curl -s -H "$H" "http://localhost:8080/api/v1/costs"
```

## 16. Frequently asked questions

**The meter gap is 6 percent. Is that an error?** No. The rack meter also sees switches,
PDU losses and fans that no node meter sees. The gap is shared over the deployments as the
rack pool. Watch for changes, not for zero.

**Why does J per useful EOT rise when requests fail?** Failed requests used energy but
produced nothing useful. That is the waste ratio.

**Can I use the numbers for invoices?** Only after you checked meters, parameters and the
legal requirements yourself. See [DISCLAIMER.md](../../DISCLAIMER.md).
