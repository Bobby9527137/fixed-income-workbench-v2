"""Data-provider abstraction and capability registry.

Nothing here performs network calls at import time. The registry reports what
is available locally, what needs credentials and what is planned; concrete
adapters can be added later behind the protocols in ``protocols.py`` without
touching the UI or scenario packs.
"""

from .registry import list_providers, provider_summary

__all__ = ["list_providers", "provider_summary"]
