# Ingestion examples

Post the sample CSV with the fictional demo device key (Windows PowerShell or Command Prompt):

```
curl -X POST http://127.0.0.1:8765/api/ingest/readings -H "X-Device-Key: demo-esp32-lab-a-key-2026" -H "Content-Type: text/csv" --data-binary @examples/readings_sample.csv
```

The response counts accepted, duplicate and quarantined rows. Send it twice to see idempotency.
Open Dashboard → Data quality to see the report. `esp32_meter_client.ino` shows the device side.
Device keys are registered in `config/devices.json` as SHA-256 hashes. The demo key is fictional; issue new keys before any real deployment.
Ingested measurements are validated and stored separately from the simulation. The forecasting and planner demo still run on the simulated meters.
