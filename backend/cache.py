# backend/cache.py
import json
import time

from flask import request
from flask_caching import Cache

cache = Cache()


def init_cache(app):
    cache.init_app(app)


def catalog_key(*_args, **_kwargs):
    """Key for catalogue pages: full URL plus a version that admin changes bump."""
    return f"catalog:{cache_get('catalog:version', 0)}:{request.full_path}"


def bump_catalog():
    """Makes every cached catalogue page unreachable at once; they expire by TTL."""
    cache_set("catalog:version", time.time_ns(), timeout=0)  # safe if Redis is down


def cache_get(key, default=None):
    try:
        val = cache.get(key)
        if val is None:
            return default
        if isinstance(val, (dict, list)):
            return val
        return json.loads(val)
    except Exception:
        return default


def cache_set(key, value, timeout=60):
    try:
        if isinstance(value, (dict, list)):
            cache.set(key, value, timeout=timeout)
        else:
            cache.set(key, json.dumps(value), timeout=timeout)
    except Exception:
        pass


def invalidate_key(key):
    try:
        cache.delete(key)
    except Exception:
        pass


def invalidate_pattern(pattern):
    """Delete all keys matching a pattern (requires Redis backend)."""
    try:
        redis_client = cache.cache._write_client
        keys = redis_client.keys(pattern)
        if keys:
            redis_client.delete(*keys)
    except Exception:
        pass
