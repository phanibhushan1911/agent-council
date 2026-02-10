"""
Simple in-memory response cache for Agent Council.

Provides caching for identical requests to avoid hitting the API unnecessarily.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from typing import Any, Callable, TypeVar

T = TypeVar("T")


@dataclass
class CacheEntry:
    """A cached response with expiration time."""
    value: Any
    expires_at: float


@dataclass
class ResponseCache:
    """
    Simple in-memory cache with TTL support.
    
    For production use, consider Redis or similar.
    """
    ttl_seconds: int = 3600  # 1 hour default
    _cache: dict[str, CacheEntry] = field(default_factory=dict)
    
    def _generate_key(self, *args: Any) -> str:
        """Generate a cache key from arguments."""
        content = ":".join(str(arg) for arg in args)
        return hashlib.sha256(content.encode()).hexdigest()[:32]
    
    def get(self, key: str) -> Any | None:
        """
        Get a value from cache if it exists and hasn't expired.
        
        Returns None if key doesn't exist or has expired.
        """
        entry = self._cache.get(key)
        if entry is None:
            return None
        
        if time.time() > entry.expires_at:
            # Entry expired, remove it
            del self._cache[key]
            return None
        
        return entry.value
    
    def set(self, key: str, value: Any, ttl: int | None = None) -> None:
        """
        Store a value in the cache.
        
        Args:
            key: Cache key
            value: Value to store
            ttl: Optional TTL override in seconds
        """
        expires_at = time.time() + (ttl or self.ttl_seconds)
        self._cache[key] = CacheEntry(value=value, expires_at=expires_at)
    
    async def get_or_compute(
        self,
        key: str,
        compute_fn: Callable[[], T],
        ttl: int | None = None,
    ) -> T:
        """
        Get from cache or compute and store.
        
        Args:
            key: Cache key
            compute_fn: Async function to compute value if not cached
            ttl: Optional TTL override
            
        Returns:
            Cached or computed value
        """
        cached = self.get(key)
        if cached is not None:
            return cached
        
        # Compute the value
        result = await compute_fn()
        self.set(key, result, ttl)
        return result
    
    def clear(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()
    
    def remove_expired(self) -> int:
        """Remove all expired entries. Returns count of removed entries."""
        now = time.time()
        expired_keys = [k for k, v in self._cache.items() if now > v.expires_at]
        for key in expired_keys:
            del self._cache[key]
        return len(expired_keys)
    
    @property
    def size(self) -> int:
        """Return number of entries in cache."""
        return len(self._cache)


# Global cache instance
_response_cache: ResponseCache | None = None


def get_response_cache() -> ResponseCache:
    """Get or create the global response cache."""
    global _response_cache
    if _response_cache is None:
        _response_cache = ResponseCache()
    return _response_cache
