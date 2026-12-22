from nautobot.core.celery import register_jobs

from .cables import MarkDecommissioningCables

name = "System Jobs"

jobs = [
    MarkDecommissioningCables,
]
register_jobs(*jobs)
