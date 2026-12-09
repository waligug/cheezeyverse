from .base import Store, TABLES
from .json_store import JsonStore
from .gateway import MemoryGateway, RestGateway
from .rest import HttpRest
from .supabase_store import SupabaseStore

__all__ = ["Store", "TABLES", "JsonStore", "SupabaseStore", "MemoryGateway", "RestGateway", "HttpRest", "open_store"]


def open_store(kind=None, **kwargs):
    import os
    kind = kind or ("supabase" if os.environ.get("CV_SUPABASE_URL") else "json")
    if kind == "supabase":
        return SupabaseStore(**kwargs)
    return JsonStore(kwargs.get("root", "data/store"))
