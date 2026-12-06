"""Starter help content, added once by migration 0002 (existing slugs are left alone, so edits in the portal
are kept). Video tutorials are not seeded: the site owner adds them with real YouTube links."""

CATEGORIES = [
    # slug, name, description, icon, colour, order
    ('getting-started', 'Getting started', 'Signing in, finding your way and choosing what you work on.', 'fa-rocket', 'teal', 1),
    ('dashboard-reports', 'Dashboard & reports', 'Reading the Dashboard and opening Power BI reports.', 'fa-chart-line', 'sky', 2),
    ('budget-forecast', 'Budget & forecast', 'Planning figures: versions, templates and the system forecast.', 'fa-wallet', 'amber', 3),
    ('mappings-settings', 'Mappings & settings', 'Grouping PMS codes, exchange rates and property settings.', 'fa-sitemap', 'violet', 4),
    ('data-management', 'Data management', 'Daily files, missing days and reload requests.', 'fa-database', 'cyan', 5),
    ('account-access', 'Account & access', 'Passwords, roles and what you can see.', 'fa-user-shield', 'emerald', 6),
]

ARTICLES = [
    # slug, category, kind, title, summary, featured, order, tags, body
    ('getting-started', 'getting-started', 'guide', 'Getting started with the portal',
     'Sign in, find your way around and set the portal up the way you like it.', True, 1, 'start,first steps,navigation,sidebar',
     """
# Signing in
Use the e-mail address or username and the password you chose from your welcome e-mail. Forgot it? Use **Forgot password** on the sign-in page: the link in the e-mail works once.

# Finding your way
* The **sidebar** on the left holds the main pages: Dashboard, Report groups, Budget & Forecast and Data management. Collapse it with the arrow next to the logo; hover an icon to see its name.
* The **top bar** shows the page title, the **working scope** switcher (which properties you are looking at), **Reports**, the data menu, announcements, the bell and your account menu.
* The **Help center** (the question-mark icon) has guides, videos, material and your support tickets.

# Make it yours
* Switch between light and dark mode with the sun / moon icon.
* Open **My Profile** in the account menu to set your display name, photo and preferences.

> Tip: everything you see follows your working scope. If a figure looks wrong, check the scope first.
"""),
    ('working-scope', 'getting-started', 'guide', 'Choosing your working scope',
     'One property, a cluster, a portfolio or all your properties: pick what every page shows.', False, 2, 'scope,property,portfolio,cluster,switch',
     """
The **working scope** is the set of properties the portal shows. Choose it from the switcher in the top bar.

# Options
1. **One property**: the figures of that hotel.
2. **A cluster**: properties grouped by your organization.
3. **A portfolio**: your own selection of properties. Create portfolios from the account menu, **Portfolios**; share one to make it visible to your organization.
4. **All properties**: everything you have access to.

A scope never gives access by itself: you only ever see the properties you were given.

# Where it matters
The Dashboard, the report list, mappings, budget, forecast and exchange rates all follow the scope. Exchange rate tables, for example, belong to a portfolio.
"""),
    ('reading-the-dashboard', 'dashboard-reports', 'guide', 'Reading the Dashboard',
     'Revenue, volume and rate boxes with budget, forecast and last-year comparisons.', True, 1, 'dashboard,kpi,revenue,revpar,occupancy,adr',
     """
# Periods
Choose **MTD**, **TM** (this month), **LM**, **YTD**, **YTG**, **FY**, **LY** or **12M**, or set your own dates and press **Apply**.

# The boxes
Each box has tabs, for example **Revenue / RevPAR** or **Occupancy / Nights**. The big number is the actual for the period. Below it:
* **Budget** and **Forecast**: the approved figures for the same dates.
* **Same time LY**: last year on the same dates, as known at the same point last year.
* **Actual LY**: last year's final figures.

The arrow shows the difference in percent; the bar shows how far the actual is against each comparison.

> A comparison marked * is only for the properties that have it (for example, a budget loaded for some properties only).
"""),
    ('opening-reports', 'dashboard-reports', 'guide', 'Opening Power BI reports',
     'Where the reports are and why you see the ones you see.', False, 2, 'power bi,reports,report groups',
     """
Open **Reports** in the top bar, point at a group and choose a report; or open **Report groups** in the sidebar.

# Why do I see these reports?
Reports belong to **properties**: a property subscribes to report groups, and you see the groups of the properties in your working scope. Some reports are limited to certain roles.

Inside a report you only see your own properties' data.

# A report does not open?
Reload the page once (a report token lasts about an hour). Still failing? Open a support ticket from the report page with **Help → New ticket**: the page address is added for you.
"""),
    ('mapping-codes', 'mappings-settings', 'guide', 'Mapping PMS codes',
     'Group room types, rate codes, segments and more into the categories used by reports.', False, 1, 'mapping,codes,segments,room types,hierarchy,excel',
     """
Open **Settings** (the gear icon) to see every mapping domain with how much is mapped.

# Map codes
1. Open a domain and choose **Map codes**.
2. Filter to **unmapped** codes, select them and use **Map selected to…**.
3. Use **Hierarchy** to see the groups and categories as a tree.

# Excel
Export a domain to Excel, change it there and import it back. Owners and Admins can change mappings; other roles can look.

# New codes
New codes arrive from the PMS every day. The sync button on a domain card fetches them at once.
"""),
    ('exchange-rates', 'mappings-settings', 'guide', 'Exchange rates and currency conversion',
     'Monthly or constant conversion tables per portfolio, with Excel import and export.', True, 2, 'currency,exchange,fx,usd,eur,constant',
     """
Open **Data management → Exchange rates** (or the card on the Settings page).

# Tables
A table converts every property's own currency into one **target** currency (USD, EUR, …) and belongs to a portfolio or to your organization. Each value is how many units of the target one unit of the row's currency is worth.

* **Monthly rates**: one rate per currency per month.
* **Constant rates**: one rate for every period, for example "Constant USD" at last December's rates, so comparisons show no currency effect.

All countries that use the same currency share one row: every euro hotel converts with the EUR row.

# Entering rates
Pick a year, type the rates and **Save**. Or use **Import/Export**: download the template, fill it in and import it. Nothing is saved if a row has a problem.

# New versions
**New version / constant** copies a table with a new *as of* date, or builds a constant table from one month.
"""),
    ('budget-and-forecast', 'budget-forecast', 'guide', 'Budget and forecast basics',
     'Versions, Excel templates and how the figures reach the Dashboard.', False, 1, 'budget,forecast,template,version,phasing',
     """
# Budget
Budgets are kept in **versions**. Download the template for your properties (by month or by day), fill it in and upload it, or edit in the page. A version is locked once approved.

# Forecast
The **system forecast** is calculated from bookings on the books and history. You can review it by month and adjust it.

# On the Dashboard
The approved budget and the latest forecast appear as comparisons in every Dashboard box, in the property's own currency.
"""),
    ('data-overview', 'data-management', 'guide', 'Data overview and reload requests',
     'Check that every daily file arrived and ask for a day to be loaded again.', False, 1, 'data,files,missing,reload,load',
     """
**Data management → Data overview** shows, per property and day, whether the daily PMS file arrived and loaded.

* **Loaded**: the day's figures are in.
* **Missing**: no file arrived for that day.
* **Warnings / failed**: the file arrived but something was wrong.

Open a day for the details. If a day needs loading again, an Owner or Admin can send a **reload request**; the site team handles it and you see the outcome under **Reload requests**.
"""),
    ('getting-help', 'getting-started', 'guide', 'Getting help: support tickets',
     'Open a ticket, follow the conversation and know what each status means.', True, 3, 'support,ticket,help,contact',
     """
# Open a ticket
Go to **Help center → New ticket** (or use the help icon on any page). Give a short subject, choose the type and priority, and describe what you tried, what you expected and what happened. Add a screenshot if it helps.

# Follow it
You get a notice in the bell when support replies. Reply in the ticket; attach files when needed.

# Statuses
* **Open**: waiting for the support team.
* **In progress**: someone is working on it.
* **Waiting for you**: support needs an answer from you.
* **Resolved**: support thinks it is done. Reply to reopen it.
* **Closed**: finished. Open a new ticket for anything else.

Owners and Admins also see the tickets of their organization.
"""),
    ('faq-missing-property', 'account-access', 'faq', 'Why can\'t I see a property?',
     'Access comes from your organization, cluster or property grants.', False, 1, 'access,property,missing,permissions',
     """
You see the properties you were given: a whole organization, a cluster, or single properties. Ask an Owner or Admin of your organization to add the property to your account (**User Management**).

Also check your **working scope**: a portfolio or a single property hides the others.
"""),
    ('faq-reset-password', 'account-access', 'faq', 'How do I change or reset my password?',
     'Use Forgot password on the sign-in page.', False, 2, 'password,reset,login',
     """
On the sign-in page choose **Forgot password**, enter your e-mail address and follow the link in the e-mail. The link works once and expires after a few days. The portal never e-mails your password.
"""),
    ('faq-yesterday-missing', 'data-management', 'faq', 'Why are yesterday\'s figures missing?',
     'The daily file may not have arrived or loaded yet.', False, 3, 'missing data,yesterday,late',
     """
Figures appear after the property's daily file has been loaded. Check **Data management → Data overview** for that day. If the day shows *missing* or *failed*, an Owner or Admin can send a reload request, or open a support ticket with the property and date.
"""),
    ('release-2026-12', None, 'release', 'What\'s new: December 2026',
     'A new look, exchange rates and this help center.', True, 1, 'release,new,changes',
     """
# New look
A glass-style navbar and sidebar, one card style everywhere, nicer menus for every list and a theme in the navbar's teal colours, in light and dark mode.

# Exchange rates
Monthly and constant conversion tables per portfolio, with Excel import and export.

# Help center
Guides, video tutorials, material, presentations, FAQs and support tickets in one place. Live chat with support is coming soon.
"""),
]
