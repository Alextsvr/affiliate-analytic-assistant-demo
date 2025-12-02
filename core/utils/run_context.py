# -*- coding: utf-8 -*-
import os, uuid
ENV_VAR = "AAA_RUN_ID"
def ensure_run_id() -> str:
    rid = os.environ.get(ENV_VAR)
    if not rid:
        rid = str(uuid.uuid4())
        os.environ[ENV_VAR] = rid
    return rid
def get_run_id() -> str:
    return os.environ.get(ENV_VAR, "unknown")
