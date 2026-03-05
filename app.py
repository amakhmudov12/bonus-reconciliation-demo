"""
Bonus Payout Reconciliation Platform
Upload bonus payout PDFs → AI extracts amounts → writes to Google Sheet for reconciliation.

Author: Alen Makhmudov
"""

import os
import json
import base64
import tempfile
from pathlib import Path

import streamlit as st
import pandas as pd
import gspread
from google.oauth2.service_account import Credentials
import anthropic


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

CREDENTIALS_PATH = os.environ.get(
    "GOOGLE_CREDENTIALS_PATH",
    "credentials/service_account.json",
)

# ---------------------------------------------------------------------------
# Google Sheets helpers
# ---------------------------------------------------------------------------

@st.cache_resource
def get_gspread_client():
    """Authenticate and return a gspread client."""
    creds = Credentials.from_service_account_file(CREDENTIALS_PATH, scopes=SCOPES)
    return gspread.authorize(creds)


def load_sheet(spreadsheet_url: str):
    """Open a Google Sheet by URL and return the first worksheet."""
    gc = get_gspread_client()
    sh = gc.open_by_url(spreadsheet_url)
    return sh.sheet1


def read_approved_data(worksheet) -> pd.DataFrame:
    """Read all data from the Google Sheet into a DataFrame."""
    records = worksheet.get_all_records()
    return pd.DataFrame(records)


def find_or_add_column(worksheet, col_name: str) -> int:
    """Find a column by header name, or add it. Returns 1-based column index."""
    headers = worksheet.row_values(1)
    if col_name in headers:
        return headers.index(col_name) + 1
    new_col = len(headers) + 1
    worksheet.update_cell(1, new_col, col_name)
    return new_col


def write_extracted_amount(worksheet, employee_id: str, amount: float, col_index: int):
    """Write an extracted bonus amount to the correct row in the sheet."""
    id_col = worksheet.col_values(1)  # Employee ID column
    for row_idx, cell_val in enumerate(id_col, start=1):
        if str(cell_val).strip() == str(employee_id).strip():
            worksheet.update_cell(row_idx, col_index, amount)
            return True
    return False


def write_status(worksheet, employee_id: str, status: str, col_index: int):
    """Write match/mismatch status to the correct row."""
    id_col = worksheet.col_values(1)
    for row_idx, cell_val in enumerate(id_col, start=1):
        if str(cell_val).strip() == str(employee_id).strip():
            worksheet.update_cell(row_idx, col_index, status)
            return True
    return False


# ---------------------------------------------------------------------------
# Claude PDF extraction
# ---------------------------------------------------------------------------

def extract_bonus_from_pdf(pdf_bytes: bytes, api_key: str) -> dict:
    """Use Claude to extract structured bonus data from PDF bytes."""
    client = anthropic.Anthropic(api_key=api_key)
    pdf_b64 = base64.standard_b64encode(pdf_bytes).decode("utf-8")

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=300,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": pdf_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Extract the following from this bonus payout PDF and return ONLY valid JSON:\n"
                            '{"employee_id": "...", "employee_name": "...", "department": "...", "bonus_amount": 0.00}\n'
                            "Use the numeric gross bonus amount as a float."
                        ),
                    },
                ],
            }
        ],
    )

    text = message.content[0].text
    start = text.find("{")
    end = text.rfind("}") + 1
    return json.loads(text[start:end])


# ---------------------------------------------------------------------------
# Streamlit UI
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(
        page_title="Bonus Reconciliation Tool",
        page_icon="📊",
        layout="wide",
    )

    st.title("Bonus Payout Reconciliation")
    st.markdown("Upload bonus payout PDFs → AI extracts amounts → writes to your Google Sheet")
    st.divider()

    # ---- Sidebar: Configuration ----
    with st.sidebar:
        st.header("Configuration")

        api_key = st.text_input(
            "Anthropic API Key",
            type="password",
            value=os.environ.get("ANTHROPIC_API_KEY", ""),
            help="Your Claude API key for PDF extraction",
        )

        sheet_url = st.text_input(
            "Google Sheet URL",
            placeholder="https://docs.google.com/spreadsheets/d/...",
            help="Paste the full URL of your Google Sheet with approved bonuses",
        )

        creds_file = st.file_uploader(
            "Service Account JSON (optional)",
            type=["json"],
            help="Upload if not already in credentials/ folder",
        )

        if creds_file:
            creds_path = Path("credentials/service_account.json")
            creds_path.write_bytes(creds_file.getvalue())
            st.success("Credentials saved!")

        st.divider()
        st.markdown(
            "**Setup guide:**\n"
            "1. Create a Google Cloud service account\n"
            "2. Enable Google Sheets API\n"
            "3. Download the JSON key file\n"
            "4. Share your Google Sheet with the service account email"
        )

    # ---- Main area ----
    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("1. Upload Bonus Payout PDFs")
        uploaded_files = st.file_uploader(
            "Drop PDF payout forms here",
            type=["pdf"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )

        if uploaded_files:
            st.info(f"{len(uploaded_files)} PDF(s) uploaded")

    with col2:
        st.subheader("2. Google Sheet Preview")
        if sheet_url and Path(CREDENTIALS_PATH).exists():
            try:
                worksheet = load_sheet(sheet_url)
                df_approved = read_approved_data(worksheet)
                st.dataframe(df_approved, use_container_width=True)
            except Exception as e:
                st.error(f"Could not load sheet: {e}")
                df_approved = None
                worksheet = None
        else:
            st.warning("Enter a Google Sheet URL and upload credentials to preview")
            df_approved = None
            worksheet = None

    st.divider()

    # ---- Process button ----
    if st.button(
        "Extract & Reconcile",
        type="primary",
        disabled=not (uploaded_files and api_key and sheet_url and worksheet),
        use_container_width=True,
    ):
        st.subheader("3. Reconciliation Results")

        # Prepare columns in the sheet
        extracted_col = find_or_add_column(worksheet, "PDF Extracted Amount")
        diff_col = find_or_add_column(worksheet, "Difference")
        status_col = find_or_add_column(worksheet, "Status")

        results = []
        progress = st.progress(0, text="Processing PDFs...")

        for i, pdf_file in enumerate(uploaded_files):
            progress.progress(
                (i) / len(uploaded_files),
                text=f"Processing {pdf_file.name}...",
            )

            pdf_bytes = pdf_file.getvalue()
            extracted = extract_bonus_from_pdf(pdf_bytes, api_key)

            emp_id = extracted["employee_id"]
            pdf_amount = extracted["bonus_amount"]

            # Find approved amount from sheet data
            match_row = df_approved[df_approved["Employee ID"] == emp_id]
            if not match_row.empty:
                approved_amt = float(match_row.iloc[0]["Approved Bonus Amount"])
                diff = round(pdf_amount - approved_amt, 2)
                status = "MATCH" if abs(diff) < 0.01 else "MISMATCH"
            else:
                approved_amt = None
                diff = None
                status = "NOT FOUND"

            # Write back to Google Sheet
            write_extracted_amount(worksheet, emp_id, pdf_amount, extracted_col)
            if diff is not None:
                write_status(worksheet, emp_id, str(diff), diff_col)
            write_status(worksheet, emp_id, status, status_col)

            results.append({
                "Employee ID": emp_id,
                "Name": extracted["employee_name"],
                "Department": extracted["department"],
                "PDF Amount": pdf_amount,
                "Approved Amount": approved_amt,
                "Difference": diff,
                "Status": status,
            })

        progress.progress(1.0, text="Done!")

        # Display results
        df_results = pd.DataFrame(results)

        # Summary metrics
        m1, m2, m3 = st.columns(3)
        matches = len(df_results[df_results["Status"] == "MATCH"])
        mismatches = len(df_results[df_results["Status"] == "MISMATCH"])
        m1.metric("Total Processed", len(df_results))
        m2.metric("Verified Matches", matches)
        m3.metric("Mismatches Flagged", mismatches)

        # Color-coded results table
        def highlight_status(row):
            if row["Status"] == "MATCH":
                return ["background-color: #d4edda"] * len(row)
            elif row["Status"] == "MISMATCH":
                return ["background-color: #f8d7da"] * len(row)
            return [""] * len(row)

        st.dataframe(
            df_results.style.apply(highlight_status, axis=1),
            use_container_width=True,
            hide_index=True,
        )

        if mismatches > 0:
            st.warning(f"**{mismatches} mismatch(es) found.** Check your Google Sheet — extracted amounts and status have been written.")
        else:
            st.success("All bonus amounts verified! Google Sheet updated.")

        # Refresh sheet preview
        st.subheader("4. Updated Google Sheet")
        df_updated = read_approved_data(worksheet)
        st.dataframe(df_updated, use_container_width=True)


if __name__ == "__main__":
    main()
