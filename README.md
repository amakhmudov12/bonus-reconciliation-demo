# Bonus Payout Reconciliation Tool

AI-powered tool that extracts bonus amounts from PDF payout forms and reconciles them against approved amounts in Google Sheets.

## How It Works

1. **Upload** bonus payout PDFs to the Streamlit web app
2. **Claude AI** reads each PDF and extracts employee ID, name, and bonus amount
3. **Reconciles** extracted amounts against approved values in your Google Sheet
4. **Flags mismatches** and writes results back to the sheet

## Tech Stack

- **Python** — core logic
- **Anthropic Claude API** — PDF document parsing
- **Streamlit** — web interface
- **gspread** — Google Sheets integration
- **pandas** — data handling

## Setup

```bash
pip install streamlit anthropic gspread google-auth fpdf pandas
```

### Google Cloud Credentials
1. Create a GCP service account with Google Sheets API enabled
2. Download the JSON key to `credentials/service_account.json`
3. Share your Google Sheet with the service account email (Editor)

### Run

```bash
export ANTHROPIC_API_KEY='your-key'
streamlit run app.py
```

## Files

| File | Purpose |
|---|---|
| `app.py` | Streamlit web app |
| `reconcile.py` | CLI reconciliation tool |
| `generate_mock_data.py` | Generates mock PDFs and CSV for testing |
