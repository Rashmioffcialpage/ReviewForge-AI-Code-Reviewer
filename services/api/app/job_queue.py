import os

from redis import Redis
from rq import Queue
from rq.serializers import JSONSerializer


def connection():
    return Redis.from_url(
        os.getenv("REDIS_URL", "redis://127.0.0.1:6380/0"),
        socket_connect_timeout=3,
        socket_timeout=3,
    )


def review_queue():
    return Queue(
        "reviews",
        connection=connection(),
        serializer=JSONSerializer,
    )
