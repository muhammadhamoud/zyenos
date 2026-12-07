"""
The colours of every Excel file the portal writes (mappings export, property setup and import, budget and forecast
templates, exchange rates), taken from the site theme in static/css/theme.css so the files look like the site.
Change the theme there, then the values here (Excel needs plain hex, without '#').

Amber (required and conditional columns) and gray (keys and locked cells) are kept as signals: they mean the same in
every file, whatever the theme.
"""

# Theme (static/css/theme.css)
PRIMARY = '01579B'        # --theme-primary: column headers, sheet titles
PRIMARY_DARK = '013F72'   # --navbar-from: the big title of a guide sheet
PRIMARY_LIGHT = '0277BD'  # --theme-primary-light: links, attribute columns (a second header colour)
WHITE = 'FFFFFF'          # text on a header

# Signals, the same in every file
AMBER_DARK = 'B45309'     # header of a required column
AMBER = 'D97706'          # header of a conditional column (required in some cases)
AMBER_TINT = 'FEF3C7'     # cells of a required column
AMBER_LIGHT = 'FFFBEB'    # cells of a conditional column
GRAY = '475569'           # header of a key column (identifies the row)
GRAY_TINT = 'E2E8F0'      # locked cells (filled in by the portal)

# Header and cell colours by column kind (setup and import workbooks)
HEAD = {'req': AMBER_DARK, 'cond': AMBER, 'opt': PRIMARY, 'key': GRAY}
FILL = {'req': AMBER_TINT, 'cond': AMBER_LIGHT, 'opt': WHITE, 'locked': GRAY_TINT}
