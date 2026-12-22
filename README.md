# Pharmacy Order Validation, Cleansing & Transformation

## Project Overview
This project implements a configuration-driven Python pipeline to validate, clean, and transform pharmaceutical order data received through CSV files from regional pharmacy distributors.

It performs file-level and record-level validation, handles missing and duplicate values, identifies invalid orders, calculates financial amounts, and loads clean records into a PostgreSQL staging table.

## Key Features
- **File Validation:** Checks minimum file size and required columns before processing incoming CSV files.
- **Data Cleaning:** Standardizes text fields, handles missing rebate percentages, and converts dates and numeric values.
- **Duplicate Handling:** Identifies duplicate order IDs and retains the latest occurrence.
- **Row Validation:** Checks vial quantities and rebate percentages against configured business rules.
- **Quarantine:** Separates invalid records and records their rejection reasons.
- **Financial Calculations:** Calculates gross and net order amounts based on quantity, unit price, and rebate.
- **Database Loading:** Stores validated records in PostgreSQL.
- **File Management:** Archives successfully processed files and moves structurally invalid files to the rejected folder.
- **Logging & Reconciliation:** Maintains execution logs and verifies that all source records are accounted for.

## Technologies Used
- Python
- Pandas
- SQLAlchemy
- PostgreSQL
- Psycopg2
- ConfigParser
- Logging

## Project Structure

```text
batch16-validation-transform/
│
├── config/
│   ├── settings.ini
│   └── settings.example.ini
├── data/
│   ├── incoming/
│   ├── archive/
│   └── rejected/
├── logs/
├── output/
├── sql/
│   └── create_clean_orders_table.sql
├── src/
│   └── validate_clean_transform.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Configuration
Database connection details, directory paths, minimum file size, required columns, and rebate limits are managed through `config/settings.ini`.

The `settings.example.ini` file provides a configuration template. Actual database credentials are excluded from version control.

## Database
**Database:** PostgreSQL

**Table:** `stg_clean_pharmacy_orders`

The staging table stores cleaned order details, including order ID, drug code, HCP name, territory, vial quantity, unit price, rebate, gross amount, net amount, order date, and order status.

## Installation & Execution

Install the required dependencies:

```bash
pip install -r requirements.txt
```

Configure the database settings in `config/settings.ini`, then execute the pipeline from the project root:

```bash
python src/validate_clean_transform.py
```

## Output
- Cleaned records are loaded into the PostgreSQL staging table.
- Invalid records are exported to `output/quarantined_orders.csv` with rejection reasons.
- Structurally invalid files are moved to `data/rejected/`.
- Successfully processed files are moved to `data/archive/`.
- Execution details and reconciliation summaries are recorded in `logs/`.

## Reconciliation
The pipeline verifies the processing results using the following reconciliation:

**Source Rows = Loaded Rows + Quarantined Rows + Duplicate Rows + Cancelled Rows**

This ensures that every source record is accounted for during batch processing.

## Author
**Shoumya Bharti**
