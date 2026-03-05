"""
Generate mock bonus payout PDFs and a Google Sheets CSV (source of truth)
for the reconciliation demo.
"""

import csv
import random
from fpdf import FPDF

employees = [
    {"id": "EMP001", "name": "Sarah Chen", "department": "Engineering", "bonus": 12500.00},
    {"id": "EMP002", "name": "Marcus Johnson", "department": "Sales", "bonus": 9800.00},
    {"id": "EMP003", "name": "Priya Patel", "department": "Product", "bonus": 11200.00},
    {"id": "EMP004", "name": "James O'Brien", "department": "Marketing", "bonus": 8500.00},
    {"id": "EMP005", "name": "Ana Rodriguez", "department": "Engineering", "bonus": 14000.00},
    {"id": "EMP006", "name": "David Kim", "department": "Finance", "bonus": 10300.00},
    {"id": "EMP007", "name": "Rachel Thompson", "department": "Sales", "bonus": 7600.00},
    {"id": "EMP008", "name": "Omar Hassan", "department": "Engineering", "bonus": 13100.00},
]

# Intentionally introduce mismatches in some PDFs to simulate real-world errors
pdf_overrides = {
    "EMP003": 11020.00,   # transposed digits
    "EMP006": 10800.00,   # wrong amount
    "EMP008": 13100.00,   # correct
}


def create_bonus_pdf(emp, bonus_amount, output_dir):
    pdf = FPDF()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 15, "Bonus Payout Confirmation", ln=True, align="C")
    pdf.ln(5)

    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 8, f"Date: March 1, 2025", ln=True)
    pdf.cell(0, 8, f"Pay Period: Q4 2024 Performance Bonus", ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 10, "Employee Details", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"Employee ID: {emp['id']}", ln=True)
    pdf.cell(0, 8, f"Name: {emp['name']}", ln=True)
    pdf.cell(0, 8, f"Department: {emp['department']}", ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 10, "Payout Details", ln=True)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 8, f"Bonus Type: Quarterly Performance Bonus", ln=True)
    pdf.cell(0, 8, f"Gross Bonus Amount: ${bonus_amount:,.2f}", ln=True)
    pdf.cell(0, 8, f"Currency: USD", ln=True)
    pdf.ln(5)

    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 8, "This document confirms the bonus payout as processed by Payroll.", ln=True)
    pdf.cell(0, 8, "For discrepancies, contact compensation@company.com", ln=True)

    filepath = f"{output_dir}/{emp['id']}_{emp['name'].replace(' ', '_')}_bonus.pdf"
    pdf.output(filepath)
    return filepath


def create_google_sheets_csv(employees, output_path):
    with open(output_path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Employee ID", "Employee Name", "Department", "Approved Bonus Amount", "Currency", "Status"])
        for emp in employees:
            writer.writerow([emp["id"], emp["name"], emp["department"], f"{emp['bonus']:.2f}", "USD", "Approved"])


if __name__ == "__main__":
    pdf_dir = "pdfs"

    for emp in employees:
        amount = pdf_overrides.get(emp["id"], emp["bonus"])
        path = create_bonus_pdf(emp, amount, pdf_dir)
        marker = " ** MISMATCH SEEDED **" if emp["id"] in pdf_overrides and pdf_overrides[emp["id"]] != emp["bonus"] else ""
        print(f"Created: {path}{marker}")

    create_google_sheets_csv(employees, "approved_bonuses.csv")
    print("\nCreated: approved_bonuses.csv (source of truth)")
    print(f"\nGenerated {len(employees)} PDFs with {sum(1 for eid, amt in pdf_overrides.items() if amt != next(e['bonus'] for e in employees if e['id'] == eid))} intentional mismatches")
