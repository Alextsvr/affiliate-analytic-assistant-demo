
import pandas as pd
from core.utils.validator import validate_df, load_schema
def normalize(df: pd.DataFrame, schema_path: str):
    schema = load_schema(schema_path)
    return validate_df(df, schema)
