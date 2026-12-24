import os
import shutil

from prometheus_client import multiprocess


PROMETHEUS_MULTIPROC_DIR = os.environ.setdefault(
    "PROMETHEUS_MULTIPROC_DIR",
    "/tmp/prometheus-multiproc",
)


def on_starting(server):
    if os.path.exists(PROMETHEUS_MULTIPROC_DIR):
        shutil.rmtree(PROMETHEUS_MULTIPROC_DIR)
    os.makedirs(PROMETHEUS_MULTIPROC_DIR)


def worker_exit(server, worker):
    multiprocess.mark_process_dead(worker.pid)
