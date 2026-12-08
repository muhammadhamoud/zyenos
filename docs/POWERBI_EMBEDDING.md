# Embedding Power BI reports in the portal, with row-level security

This guide covers everything from the Microsoft side (app registration, tenant settings, workspace,
capacity, gateway, RLS role) to the portal side (settings, report catalog, testing). Steps 1 to 6 are
done once; steps 7 and 8 are repeated for every new report.

The portal code already does the embedding (`apps/powerbi/embedded/`). Nothing needs to be programmed:
you set up Power BI, put four values in the production `.env` and register each report.

---

## How it works

```
 Browser                      Portal (Django)                          Microsoft
 ───────                      ───────────────                          ─────────
 1. Signs in  ───────────────►  login required on every report page
 2. Opens a report ──────────►  3. Is the report in a group that one
                                   of the user's properties subscribes
                                   to, and is the user's role allowed?
                                   No → 404.
                                4. Gets an app token with the client   ─► Entra ID
                                   secret (cached ~1 h)               ◄─
                                5. Asks for an embed token for THIS    ─► Power BI REST API
                                   report only, view only, with the       GenerateToken
                                   user's property codes as RLS data  ◄─
 6. Receives the embed token ◄─  (secret never leaves the server)
 7. powerbi.js shows the report ───────────────────────────────────────► Power BI applies the
                                                                          RLS role: only the
                                                                          user's properties
```

* **Users sign in to the portal only.** They don't need a Power BI account or licence ("embed for
  your customers", also called *app owns data*).
* **The client secret stays on the server.** The browser only gets an embed token. That token opens one
  report, read-only, expires after about an hour and carries the user's property list.
* **Two locks.** The portal decides *which reports* a user may open (property subscriptions + roles,
  see README *Report access*). Power BI's RLS role decides *which rows* they see inside the report
  (only their properties' `resort_code`). Each one works even if the other is misconfigured.
* Every view is logged (`ReportViewAuditLog`, Django admin), and failures are written to the security log.

What the portal sends for RLS (`apps/powerbi/embedded/services.py`, `effective_identity`):

```json
{ "username": "user@company.com",
  "roles": ["PropertyAccess"],                 // POWERBI_RLS_ROLE
  "datasets": ["<semantic model id>"],         // the report's dataset_id
  "customData": "DXBJK,DXBJV,DXBMA" }          // resort codes the user can access
```

---

## What you need before starting

| Item | Why | Who |
|---|---|---|
| Microsoft Entra ID (Azure AD) rights to register an app, or an admin who does it | The portal signs in to Power BI as an app (service principal) | Entra admin |
| **Power BI / Fabric administrator** rights, or the admin | Turns on two tenant settings | Power BI admin |
| A **Power BI Pro** (or PPU) licence for you | To publish the model and report | You |
| A **capacity** for the workspace: Fabric **F** SKU, Power BI Embedded **A** SKU (Azure), or Premium **P** | Without capacity, embed tokens are only meant for development and testing, with a limited number of tokens. Production needs capacity. The smallest (F2 or A1) is enough to start; an A SKU can be paused when not needed | Azure subscription owner |
| A Windows machine that can reach the PostgreSQL `opera` database and is always on | Runs the **on-premises data gateway**, so Power BI can refresh from the local database | You / IT |
| Power BI Desktop (latest) | Add the RLS role and publish | You |

---

## Step 1. Register the app in Microsoft Entra ID (the service principal)

1. Go to <https://entra.microsoft.com> → **Identity → Applications → App registrations → New registration**.
2. Name: `Zyenth Power BI Embed`. Supported account types: **Accounts in this organizational directory only**.
   Redirect URI: leave empty. **Register**.
3. On the app's **Overview** page, copy:
   * **Directory (tenant) ID** → this becomes `POWERBI_TENANT_ID`
   * **Application (client) ID** → this becomes `POWERBI_CLIENT_ID`
4. **Certificates & secrets → Client secrets → New client secret**. Description `portal`, expiry
   **12 or 24 months**. Copy the **Value** immediately (it's shown once) → this becomes `POWERBI_CLIENT_SECRET`.
   Put a reminder in your calendar two weeks before it expires (see *Rotating the secret*).
5. **API permissions:** add nothing. With a service principal, Power BI access comes from the workspace
   membership in step 4, not from API permissions. (If *User.Read* is listed by default, it can stay.)

## Step 2. Put the app in a security group

1. Entra → **Groups → New group**. Type **Security**, name `Power BI Embed Apps`.
2. **Members → Add members** → search for `Zyenth Power BI Embed` (the app) → add.

The tenant settings in step 3 are limited to this group, so no other app gets API access by accident.

## Step 3. Power BI tenant settings (Power BI / Fabric admin)

<https://app.powerbi.com> → gear icon → **Admin portal → Tenant settings**:

1. **Developer settings → Service principals can use Fabric APIs** (older name: *Allow service principals
   to use Power BI APIs*): **Enabled**, **Specific security groups** → `Power BI Embed Apps` → **Apply**.
2. **Developer settings → Embed content in apps**: **Enabled** (the whole organization, or a group that includes you).
3. Check that **Publish to web** is *not* used for these reports. It makes a report public to anyone with the link, which bypasses all of this.

Changes can take up to 15 minutes to apply.

## Step 4. Create the workspace and give the app access

1. Power BI → **Workspaces → New workspace**, name `Zyenth Reports`.
2. **Workspace settings → License info → Edit → License mode:** choose the capacity (Fabric capacity or
   Embedded) and select it → **Apply**. A diamond icon appears next to the workspace name.
3. **Manage access → Add people or groups** → search `Zyenth Power BI Embed` (the app itself, not the
   security group) → role **Member** → **Add**. *Viewer* is not enough to generate embed tokens.

Workspace Admins, Members and Contributors who open the report directly in Power BI **see all data**:
RLS only applies to viewers and to embed tokens. Give business users access through the portal, not
through the workspace.

## Step 5. Data: gateway, read-only database user, scheduled refresh

The model (`powerbi/Zyenos.pbip`) reads `PostgreSQL.Database("localhost", "opera")`. The Power BI cloud
can't reach `localhost`, so it refreshes through a gateway installed next to the database.

1. **Read-only database user** (in psql or pgAdmin, as the owner). Use your own strong password:

   ```sql
   CREATE ROLE powerbi_reader LOGIN PASSWORD '<strong password>';
   GRANT CONNECT ON DATABASE opera TO powerbi_reader;
   -- for every schema the model reads (reservation, config, allotment, ooo_rooms, pace, packages, exchange_rates, etl, rooms, ...):
   GRANT USAGE ON SCHEMA reservation TO powerbi_reader;
   GRANT SELECT ON ALL TABLES IN SCHEMA reservation TO powerbi_reader;
   ALTER DEFAULT PRIVILEGES IN SCHEMA reservation GRANT SELECT ON TABLES TO powerbi_reader;
   ```

   Repeat the three `GRANT`/`ALTER` lines for each schema. The loader may add tables later, and
   `ALTER DEFAULT PRIVILEGES` covers those.

2. **Install the gateway:** download *On-premises data gateway (standard mode)* from Microsoft on the
   always-on machine. Sign in with your work account, **Register a new gateway**, name it `opera-gateway`,
   and keep the recovery key somewhere safe.
3. Power BI → gear → **Manage connections and gateways → New → On-premises**: gateway `opera-gateway`,
   type **PostgreSQL**, server `localhost` (as seen *from the gateway machine*), database `opera`,
   authentication **Basic**, user `powerbi_reader`. **Create**.
   **The model has two kinds of source.** Most tables come from the local PostgreSQL, but
   `'rooms properties'` comes from an **Azure SQL** database (cloud). Either add that Azure SQL source as a
   second connection on the same gateway, or, on the semantic model's settings, allow
   **"Allow user's cloud data sources to refresh through this gateway cluster"** (gateway settings) and
   give the Azure SQL source its credentials under *Data source credentials*. Without this, the refresh
   fails with a "data source not configured" or privacy-level error.
4. After you publish in step 6: workspace → semantic model `Zyenos` → **Settings → Gateway and cloud
   connections** → map the source to the new connection → **Apply**.
5. **Refresh:** same settings page → **Refresh → Scheduled refresh: On**, daily, at a time **after the
   daily ROI load** finishes (e.g. 07:00 if the load runs at 06:00). Add an e-mail for failure notices.
   Run **Refresh now** once and check that it succeeds.

## Step 6. Add the row-level security role in Power BI Desktop, then publish

The property dimension in the model is `'rooms properties'`, keyed by `resort_code`, and the fact tables
(`reservation_daily`, `allotment_daily`, `out_of_order_rooms`, `reservation_pace`, …) relate to it.
A filter on that one table therefore filters everything related to it.

1. Open `powerbi/Zyenos.pbip` in Power BI Desktop.
2. **Modeling → Manage roles → New**. Name it exactly **`PropertyAccess`**. This name goes into
   `POWERBI_RLS_ROLE` in step 7.
3. Select the table **`rooms properties`** → **Switch to DAX editor** → enter:

   ```dax
   PATHCONTAINS ( SUBSTITUTE ( CUSTOMDATA (), ",", "|" ), 'rooms properties'[resort_code] )
   ```

   `CUSTOMDATA()` is the comma-separated list the portal sends (e.g. `DXBJK,DXBJV`). `SUBSTITUTE`
   turns it into a path, and `PATHCONTAINS` keeps a row only when its code is in that list. A user with
   no properties gets an empty list and sees nothing.
4. **Tables that are not filtered through `'rooms properties'`.** Every table keyed by `resort` that has no
   relationship path from `'rooms properties'` (config tables such as `config room_category`,
   `config rate_header`, `config market_codes`, `config property_def`, the `etl` tables, …) would still
   list other properties' codes and names in slicers. Give each of those tables the same rule on its
   own column:

   ```dax
   PATHCONTAINS ( SUBSTITUTE ( CUSTOMDATA (), ",", "|" ), 'config room_category'[resort] )
   ```

   To find them, open **Model view**, select `'rooms properties'` and see which tables light up. Each
   table with a `resort` column that isn't reached needs the rule. If a table isn't used on any report
   page, you can hide it instead.
5. **Save**, then **Home → Publish → `Zyenth Reports`**. Then do step 5.4 and 5.5 (gateway mapping and refresh).
6. Leave the semantic model's **Security** page in the service alone. Embedded users are not added
   there: the portal passes the role in the token.

Desktop's **View as** can't supply `CUSTOMDATA()`, so test the role through the portal in step 9.
For a quick check in Desktop only, you can temporarily replace `CUSTOMDATA()` with a literal such as
`"DXBJV"`, use **View as → PropertyAccess**, then change it back before publishing.

## Step 7. Configure the portal (production server)

Add to the production `.env` on the server (`~/zyenos.com/zyenos/.env`, or the environment variables of
cPanel **Setup Python App**). These are secrets: never commit them, never paste them in chat or e-mail.

```ini
POWERBI_TENANT_ID=<Directory (tenant) ID from step 1>
POWERBI_CLIENT_ID=<Application (client) ID from step 1>
POWERBI_CLIENT_SECRET=<secret Value from step 1>
POWERBI_RLS_ROLE=PropertyAccess
# defaults, leave as they are:
# POWERBI_SCOPE=https://analysis.windows.net/powerbi/api/.default
# POWERBI_API_BASE_URL=https://api.powerbi.com/v1.0/myorg
# POWERBI_AUTHORITY_URL=https://login.microsoftonline.com
```

Restart the app (`touch ~/zyenos.com/tmp/restart.txt`). Until all three IDs are set, report pages show
"Power BI environment variables are not configured yet" instead of a report.

## Step 8. Register each report in the portal

Collect three IDs from the Power BI service:

| ID | Where |
|---|---|
| **Workspace ID** | Open the workspace; the URL is `app.powerbi.com/groups/<workspace id>/...` |
| **Report ID** | Open the report; the URL is `.../groups/<workspace id>/reports/<report id>/...` |
| **Semantic model (dataset) ID** | Workspace → semantic model → **Settings**; the URL ends in `/datasets/<dataset id>` |

**The dataset ID is required for RLS.** Without it the portal sends no RLS identity, and Power BI then
refuses the token for a model that has roles.

**Many reports at once: the Excel sheet.** The catalog (`seed_report_catalog`) already holds every group and
report, without ids. On *Reports & groups* > **Power BI ids from Excel** (site owner), download the sheet (one row
per report, keyed by its slug), paste each report's report, workspace and dataset ids, then *Check* and *Import*.
Empty cells keep what is stored, ids already stored are kept unless *Replace ids already stored* is ticked, the
embed URL is built from the two ids, and any error means nothing is saved. Same from the command line:

```bash
python manage.py report_ids --export ids.xlsx
python manage.py report_ids --import ids.xlsx              # dry run
python manage.py report_ids --import ids.xlsx --commit     # add --overwrite to replace ids already stored
```

One report at a time, on the server (venv active):

```bash
python manage.py add_report --list        # existing groups and reports

python manage.py add_report --group topline-financials \
    --name "Executive Revenue Summary" \
    --report-id <report id> --workspace-id <workspace id> --dataset-id <dataset id> \
    --description "Revenue, ADR and occupancy against budget" \
    --subscribe DXBJV --subscribe DXBMA --subscribe DXBJK \
    --commit
```

* Without `--commit` it's a dry run that shows what it would do.
* A new group needs `--group-name "..."` (plus optional `--group-icon fa-...` and `--group-color emerald`).
* `--roles "Admin,Owner"` limits the report to those portal roles. Leave it empty for everyone who sees the group.
* `--subscribe-all` subscribes every active property. Subscriptions can also be managed later on each
  property's page (Reports card) or in Django admin → *Property report group subscriptions*.
* The same command run again with the same name updates the report.

Reports can also be added in **Django admin → Power BI reports**. The embed URL is
`https://app.powerbi.com/reportEmbed?reportId=<report id>&groupId=<workspace id>`.

## Step 9. Test before telling users

| Test | Expected |
|---|---|
| Open `/reports/reports/<slug>/` while signed out | Redirect to the sign-in page |
| Sign in as a user with access to **one** property (e.g. DXBJV), open the report | The report loads. Every visual, slicer and table shows only DXBJV |
| A user with two properties | Both, nothing else |
| A user whose properties don't subscribe to the report's group | The report is not in the menu, and its URL gives 404 |
| A user with no properties | The report is not listed. If they reach it anyway, it's empty |
| The site team on *All properties* | Every property (their list contains every code) |
| Django admin → *Report view audit logs* | One row per view, `success` ticked |

Create one test user per case (*User Management → Create user*, with only the properties the case needs) and sign in as each in a private window. Don't change real users' access for testing; deactivate the test users afterwards.

## Troubleshooting

When a token fails, the page says *"Could not generate the report token. The error was logged."* The
details are in Django admin → *Security events* (category `powerbi`, `embed_token_generation_failed`)
and in the audit log's `detail`.

| Error in the log | Cause | Fix |
|---|---|---|
| `401` from `login.microsoftonline.com` | Wrong tenant ID, client ID or secret, or the secret expired | Check the three values. Create a new secret (step 1.4) |
| `401`/`403` from `api.powerbi.com` | Tenant setting not on for the group, or the app is not a workspace **Member** | Steps 3 and 4.3. Wait 15 minutes after changing tenant settings |
| `400` … *requires effective identity* | The model has a role but the report has no `dataset_id`, or `POWERBI_RLS_ROLE` is empty | Fill in `--dataset-id`. Set `POWERBI_RLS_ROLE` |
| `400` … *shouldn't have effective identity* | `POWERBI_RLS_ROLE` is set but the published model has no role | Publish the model with the role (step 6) |
| `400` … role not found | The role name differs from `POWERBI_RLS_ROLE` (exact spelling) | Make them the same |
| Report loads but is empty | The codes don't match `resort_code` (the portal sends upper-case resort codes), or the user has no properties | Compare the user's properties with the model's `resort_code` values |
| Report loads with yesterday's data | Scheduled refresh failed or ran before the load | Semantic model → **Refresh history**. Check the gateway is online |
| *This content isn't available* / capacity message | Workspace not on a capacity, or the capacity is paused | Step 4.2. Resume the A/F capacity in Azure |

## Rotating the secret

Before the secret expires: create a second secret in Entra (step 1.4), put it in the server `.env`,
restart, check that a report opens, then delete the old secret in Entra. Users notice nothing.

## Security checklist

- [ ] The client secret is only in the server `.env` (git-ignored), with an expiry reminder.
- [ ] The app is in the `Power BI Embed Apps` group, and the tenant setting is limited to that group.
- [ ] The app is a workspace **Member**. Business users are **not** workspace members (they would see all data).
- [ ] The model has the `PropertyAccess` role, covering `'rooms properties'` and every unreached table with `resort`.
- [ ] Every report has its `dataset_id` filled in.
- [ ] The gateway uses the read-only `powerbi_reader` database user.
- [ ] No report in the workspace uses **Publish to web**.
- [ ] Optional: in each report, **File → Options → Report settings → Export data**, set to *summarized
      data only* or *no export*, if users must not download underlying rows.
- [ ] The site runs on HTTPS (it does on the live host).

## Known limits and possible improvements

* **Token lifetime:** the embed token lasts about an hour. A report left open longer stops refreshing
  visuals until the page is reloaded. The portal could renew the token in the background (a small JSON
  endpoint plus `report.setAccessToken`) if users keep reports open all day.
* **Very many properties:** the site team on *All properties* sends every resort code in `customData`. At
  thousands of properties, a separate unfiltered role (e.g. `AllProperties`) used for the site team keeps
  the token small. That needs a small change in `services.effective_identity`.
* **powerbi-client** is loaded from the jsDelivr CDN (latest version). For a fixed, audited version it
  can be pinned or served from `static/`.
