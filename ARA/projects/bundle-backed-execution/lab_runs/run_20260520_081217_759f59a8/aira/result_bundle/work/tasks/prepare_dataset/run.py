import csv
from pathlib import Path

rows = [
    {'example_id': 'prod-001', 'text': 'policy checks passed', 'label': 'pass'},
    {'example_id': 'prod-002', 'text': 'runner blocked unsafe package', 'label': 'fail'},
    {'example_id': 'prod-003', 'text': 'artifacts materialized locally', 'label': 'pass'},
    {'example_id': 'prod-004', 'text': 'dependency failed before output', 'label': 'fail'},
]
with Path('dataset.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.DictWriter(handle, fieldnames=['example_id', 'text', 'label'])
    writer.writeheader()
    writer.writerows(rows)
Path('results.json').write_text('{"success": true, "row_count": 4}\n', encoding='utf-8')
print('prepared 4 rows')
