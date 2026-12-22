"""Small shared wrappers for Redis Streams consumer-group operations."""

from __future__ import annotations

import redis


def ensure_consumer_group(client, stream_name: str, group_name: str):
    """Create a stream consumer group if it does not already exist."""
    try:
        client.xgroup_create(stream_name, group_name, id="0", mkstream=True)
    except redis.ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise
    return client


def add_stream_message(client, stream_name: str, fields: dict, *, maxlen: int):
    return client.xadd(stream_name, fields, maxlen=maxlen, approximate=True)


def read_new_messages(client, stream_name: str, group_name: str, consumer_name: str, *, count: int, block_ms: int):
    return client.xreadgroup(group_name, consumer_name, {stream_name: ">"}, count=count, block=block_ms)


def claim_idle_messages(client, stream_name: str, group_name: str, consumer_name: str, *, min_idle_ms: int, count: int):
    _next_id, entries, _deleted = client.xautoclaim(stream_name, group_name, consumer_name, min_idle_ms, start_id="0-0", count=count)
    return entries


def acknowledge_message(client, stream_name: str, group_name: str, stream_id: str):
    return client.xack(stream_name, group_name, stream_id)


def delete_stream_message(client, stream_name: str, stream_id: str):
    return client.xdel(stream_name, stream_id)
