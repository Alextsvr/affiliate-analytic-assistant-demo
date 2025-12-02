import pandas as pd

# Backwards-compatible API that now uses the robust AdaptiveDataLoader.
from .adaptive_ingest import AdaptiveDataLoader

def read_table_any(path_or_file) -> pd.DataFrame:
    """Read CSV/Excel with robust encoding, delimiter, header detection + normalization."""
    loader = AdaptiveDataLoader()
    df, meta = loader.ingest(path_or_file)
    return df

def read_table_any_with_meta(path_or_file):
    """Same as read_table_any, but also returns metadata dict (encoding, delimiter, notes, errors)."""
    loader = AdaptiveDataLoader()
    return loader.ingest(path_or_file)

# Optionally keep old helpers as no-ops to avoid import errors if referenced elsewhere:
def coerce_dates(df: pd.DataFrame) -> pd.DataFrame:
    # Deprecated: date coercion is handled by AdaptiveDataLoader
    return df
