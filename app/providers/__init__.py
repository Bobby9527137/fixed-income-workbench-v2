"""Data-provider abstraction, capability registry and read-only adapters."""

from .adapters import ProviderError, create_adapter, query_provider
from .registry import list_providers, provider_summary

__all__ = ["list_providers", "provider_summary", "query_provider", "create_adapter", "ProviderError"]
