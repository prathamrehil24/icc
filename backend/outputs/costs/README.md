# AI Token Usage & Cost Tracking

This directory contains cost tracking reports for ICC XML conversions.

## Files Generated

### Per-Conversion Reports
Each conversion generates a JSON report: `{job_id}_cost_report.json`

Example structure:
```json
{
  "job_id": "abc-123",
  "timestamp": "2026-05-14T12:00:00",
  "input_file": "sample.xml",
  "model": "Claude Sonnet 4",
  "tokens": {
    "total": 15000,
    "api_calls": 3,
    "avg_tokens_per_call": 5000
  },
  "costs": {
    "total_usd": 0.035,
    "cost_per_api_call": 0.0117,
    "pricing": {
      "input_per_1m": 3.0,
      "output_per_1m": 15.0
    }
  },
  "pipeline": {
    "classifier": {
      "elements_classified": 150,
      "batches_processed": 3
    }
  }
}
```

### Cumulative Log
`conversion_costs.csv` - Running log of all conversions with:
- Timestamp
- Job ID
- Input filename
- Model used
- Total tokens
- API calls
- Total cost (USD)
- Processing time

## Cost Breakdown

### Current Pricing (May 2026)
- **Claude Sonnet 4**: $3/1M input tokens, $15/1M output tokens
- **GPT-4**: $10/1M input tokens, $30/1M output tokens

### Typical Conversion Costs
- Small document (< 50 KB): $0.01 - $0.05
- Medium document (50-200 KB): $0.05 - $0.20
- Large document (> 200 KB): $0.20 - $1.00

## Accessing Cost Data

### Via API
Cost data is included in job statistics:
```bash
curl http://localhost:8000/api/jobs/{job_id}
```

Response includes:
```json
{
  "statistics": {
    "cost_report": { ... },
    "tokens_used": 15000,
    "total_cost_usd": 0.035
  }
}
```

### Via Python
```python
from app.utils.cost_tracker import cost_tracker

# Get total costs across all conversions
totals = cost_tracker.get_total_costs()
print(f"Total spent: ${totals['total_cost_usd']:.2f}")

# Generate summary report
print(cost_tracker.generate_summary_report())
```

## Monitoring Budget

To track your AI API spending:

1. Check cumulative costs:
   ```bash
   tail -n 20 backend/outputs/costs/conversion_costs.csv
   ```

2. Calculate monthly costs:
   ```python
   import pandas as pd
   df = pd.read_csv('backend/outputs/costs/conversion_costs.csv')
   monthly_cost = df['Total Cost (USD)'].sum()
   print(f"Monthly total: ${monthly_cost:.2f}")
   ```

3. Set up budget alerts (recommended):
   - Monitor `conversion_costs.csv` daily
   - Alert if daily spend exceeds threshold
   - Track cost per conversion trends

## Cost Optimization Tips

1. **Batch Similar Documents**: Process similar files together
2. **Optimize Batch Size**: Adjust `classification_batch_size` in settings
3. **Monitor Token Usage**: Review high-cost conversions
4. **Cache Results**: Reuse classifications when possible
5. **Choose Right Model**: Use cheaper models for simple documents

## Files
- `*.json` - Individual conversion cost reports
- `conversion_costs.csv` - Cumulative log
- `README.md` - This file
