"""Write contracts/job.schema.json from the pydantic models."""

import json
from pathlib import Path

from witness_core.job import JobContract

out = Path(__file__).resolve().parents[4] / "contracts" / "job.schema.json"
out.write_text(json.dumps(JobContract.model_json_schema(), indent=2) + "\n")
print(out)
