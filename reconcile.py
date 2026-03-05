"""
Bonus Payout Reconciliation Tool
Uses Claude AI to extract bonus amounts from PDF payout forms
and reconcile them against the approved amounts in the Google Sheet.

Author: Alen Makhmudov
"""

import os
import base64
import csv
import json
from pathlib import Path
from datetime import datetime

import anthropic
import pandas as pd


def load_approved_bonuses(csv_path: str) -> dict:
    """Load the Google Sheets export (source of truth)."""
    df = pd.read_csv(csv_path)
    return {
        row["Employee ID"]: {
            "name": row["Employee Name"],
            "department": row["Department"],
            "approved_amount": float(row["Approved Bonus Amount"]),
        }
        for _, row in df.iterrows()
    }


def extract_bonus_from_pdf(client: anthropic.Anthropic, pdf_path: str) -> dict:
    """Use Claude to extract structured bonus data from a PDF payout form."""
    with open(pdf_path, "rb") as f:
        pdf_data = base64.standard_b64encode(f.read()).decode("utf-8")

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
                            "data": pdf_data,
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

    response_text = message.content[0].text
    # Parse JSON from response
    start = response_text.find("{")
    end = response_text.rfind("}") + 1
    return json.loads(response_text[start:end])


def reconcile(approved: dict, extracted: dict) -> dict:
    """Compare extracted PDF data against approved amounts."""
    emp_id = extracted["employee_id"]
    if emp_id not in approved:
        return {
            **extracted,
            "status": "ERROR",
            "detail": "Employee ID not found in approved list",
        }

    approved_amt = approved[emp_id]["approved_amount"]
    extracted_amt = extracted["bonus_amount"]
    match = abs(approved_amt - extracted_amt) < 0.01

    return {
        "employee_id": emp_id,
        "employee_name": extracted["employee_name"],
        "department": extracted["department"],
        "pdf_amount": extracted_amt,
        "approved_amount": approved_amt,
        "difference": round(extracted_amt - approved_amt, 2),
        "status": "MATCH" if match else "MISMATCH",
    }


def main():
    print("=" * 60)
    print("  BONUS PAYOUT RECONCILIATION TOOL")
    print("  Powered by Claude AI")
    print("=" * 60)
    print()

    client = anthropic.Anthropic()
    approved = load_approved_bonuses("approved_bonuses.csv")
    pdf_dir = Path("pdfs")
    pdf_files = sorted(pdf_dir.glob("*.pdf"))

    print(f"Found {len(pdf_files)} payout PDFs to process")
    print(f"Loaded {len(approved)} approved records from Google Sheets")
    print("-" * 60)

    results = []

    for pdf_path in pdf_files:
        print(f"\nProcessing: {pdf_path.name}...")
        extracted = extract_bonus_from_pdf(client, str(pdf_path))
        result = reconcile(approved, extracted)
        results.append(result)

        status_icon = "OK" if result["status"] == "MATCH" else "XX"
        print(f"  [{status_icon}] {result['employee_name']}: ", end="")
        if result["status"] == "MATCH":
            print(f"${result['approved_amount']:,.2f} — verified")
        else:
            print(f"PDF=${result['pdf_amount']:,.2f} vs Approved=${result['approved_amount']:,.2f} "
                  f"(diff: ${result['difference']:+,.2f}) — NEEDS REVIEW")

    # Summary
    matches = sum(1 for r in results if r["status"] == "MATCH")
    mismatches = [r for r in results if r["status"] != "MATCH"]

    print("\n" + "=" * 60)
    print("  RECONCILIATION SUMMARY")
    print("=" * 60)
    print(f"  Total forms processed:  {len(results)}")
    print(f"  Verified matches:       {matches}")
    print(f"  Mismatches flagged:     {len(mismatches)}")

    if mismatches:
        print("\n  ITEMS REQUIRING REVIEW:")
        for m in mismatches:
            print(f"    - {m['employee_id']} ({m['employee_name']}): "
                  f"PDF has ${m['pdf_amount']:,.2f}, approved is ${m['approved_amount']:,.2f}")

    # Save results
    output_path = f"output/reconciliation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df = pd.DataFrame(results)
    df.to_csv(output_path, index=False)
    print(f"\n  Full results saved to: {output_path}")


if __name__ == "__main__":
    main()
