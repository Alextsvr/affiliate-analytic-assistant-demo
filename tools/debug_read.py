
import sys
from core.utils.csv_any import read_table_any
from pprint import pprint
if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv)>1 else None
    if not path:
        print("Usage: python tools/debug_read.py <file>")
        sys.exit(1)
    df = read_table_any(path)
    print(f"Read shape: {df.shape}")
    print("Columns:", list(df.columns))
    print(df.head(5).to_string())
