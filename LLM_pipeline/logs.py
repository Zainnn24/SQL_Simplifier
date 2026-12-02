import json
from typing import TextIO

from .journal import RunJournal

def write_record(log: TextIO | RunJournal, identity: dict, record_type: str, **fields) -> dict:
    record = {"record_type": record_type, **identity, **fields}
    if isinstance(log, RunJournal):
        log.append(record)
    else:
        log.write(json.dumps(record, allow_nan=False) + "\n")
        log.flush()
    return record
