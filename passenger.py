"""
Passenger WSGI entry point for cPanel (Setup Python App).

    Application root         : the folder holding this file and manage.py (e.g. zyenos.com)
    Application startup file : passenger_wsgi.py
    Application entry point  : application

The virtual environment needs requirements.txt plus a MySQL driver (mysqlclient, or PyMySQL).
Settings come from .env in this folder.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.prod')

# numpy/pandas (loaded by the forecast pages) start one math thread per CPU core in every process,
# and LightGBM does the same while a forecast runs. Shared hosting counts threads as processes,
# so keep them to one. Must be set before numpy is imported.
for _var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ.setdefault(_var, '1')

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
