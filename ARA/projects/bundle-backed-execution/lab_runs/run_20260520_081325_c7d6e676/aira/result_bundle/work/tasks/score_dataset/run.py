import csv
import json
import os
from pathlib import Path

dep_dirs = json.loads(os.environ['AIRA_DEP_DIRS'])
dataset_path = Path(dep_dirs['prepare_dataset']) / 'dataset.csv'
rows = list(csv.DictReader(dataset_path.open(encoding='utf-8')))
correct = 0
predictions = []
for row in rows:
    prediction = 'fail' if any(term in row['text'] for term in ['blocked', 'failed']) else 'pass'
    correct += int(prediction == row['label'])
    predictions.append({**row, 'prediction': prediction})
accuracy = correct / len(rows)
Path('metrics.json').write_text(json.dumps({'success': True, 'accuracy': accuracy, 'row_count': len(rows)}, sort_keys=True) + '\n', encoding='utf-8')
with Path('predictions.csv').open('w', newline='', encoding='utf-8') as handle:
    writer = csv.DictWriter(handle, fieldnames=['example_id', 'text', 'label', 'prediction'])
    writer.writeheader()
    writer.writerows(predictions)
print(json.dumps({'accuracy': accuracy, 'row_count': len(rows)}, sort_keys=True))
