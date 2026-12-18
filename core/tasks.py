from .celery import app
from .partitions import rotate


@app.task
def maintain():
    rotate()
