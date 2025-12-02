
from typing import Protocol, Dict, Any
import pandas as pd
class ProviderProtocol(Protocol):
    def fetch(self, core_cfg: Dict[str, Any], plugin_cfg: Dict[str, Any]) -> pd.DataFrame: ...
# Manifest dict: name, version, description, entry, config_schema (includes 'enabled': bool)
