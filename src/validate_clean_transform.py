
#########################################################################
#
# Script name: validate_clean_transform.py
#
# Objective:
# To validate incoming pharmacy order CSV files, clean and transform
# valid records, quarantine records failing business rules, load clean
# records into PostgreSQL, and archive processed files.
#
# Created By: Shoumya Bharti
#
# Created Date: 22/12/2026
#
# Modified Date:
#
# Comment:
# Reads pharmacy order CSV files, performs file-level and row-level
# validation, standardizes data, calculates commercial amounts,
# loads valid records into PostgreSQL, and routes processed files
# to archive or rejected directories.
#
#########################################################################


#########################################################################
#
# PSEUDOCODE:
#
# Step 1: Import libraries and load configuration settings.
# Step 2: Create required directories and configure logging.
# Step 3: Connect to PostgreSQL and initialize the staging table.
# Step 4: Scan incoming CSV files and validate file size and headers.
# Step 5: Read valid files and normalize text and rebate values.
# Step 6: Parse dates, convert data types, and remove duplicates.
# Step 7: Quarantine records with invalid quantities or rebates.
# Step 8: Filter cancelled records and calculate commercial amounts.
# Step 9: Load clean records into PostgreSQL and export quarantine data.
# Step 10: Archive processed files and log reconciliation results.
#
#########################################################################


#<< CODE IMPLEMENTATION >>


# Step 1: Import libraries and load configuration settings.

import sys
import shutil
import logging
import configparser

from pathlib import Path

import pandas as pd

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


# Define project directory.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load configuration file.
config = configparser.ConfigParser()

CONFIG_FILE = BASE_DIR / "config" / "settings.ini"

config.read(CONFIG_FILE)


# Read database configuration.
DB_HOST = config.get("database", "host")
DB_PORT = config.getint("database", "port")
DB_NAME = config.get("database", "dbname")
DB_USER = config.get("database", "user")
DB_PASSWORD = config.get("database", "password")


# Read directory paths.
INCOMING_DIR = BASE_DIR / config.get("paths", "incoming_dir")
ARCHIVE_DIR = BASE_DIR / config.get("paths", "archive_dir")
REJECTED_DIR = BASE_DIR / config.get("paths", "rejected_dir")

QUARANTINE_CSV = BASE_DIR / config.get(
    "paths", "quarantine_csv"
)

SQL_FILE = BASE_DIR / config.get("paths", "sql_init_file")

LOG_FILE = BASE_DIR / config.get("paths", "log_file")


# Read validation parameters.
MIN_FILE_SIZE = config.getint(
    "validation", "min_file_size_bytes"
)

REQUIRED_COLUMNS = [
    column.strip()
    for column in config.get(
        "validation", "required_columns"
    ).split(",")
]

MAX_REBATE = config.getfloat(
    "validation", "max_rebate_pct"
)


# Step 2: Create required directories and configure logging.

ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
REJECTED_DIR.mkdir(parents=True, exist_ok=True)
QUARANTINE_CSV.parent.mkdir(parents=True, exist_ok=True)
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)


# Configure logging to terminal and log file.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_FILE, encoding="utf-8")
    ],
    force=True
)

logger = logging.getLogger(__name__)

logger.info("STEP 1 COMPLETED: Configuration settings loaded.")
logger.info("STEP 2 COMPLETED: Directories created and logging configured.")


# Step 3: Connect to PostgreSQL and initialize the staging table.

database_url = URL.create(
    drivername="postgresql+psycopg2",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=DB_PORT,
    database=DB_NAME
)

engine = create_engine(database_url)


# Read and execute table creation SQL.
with open(SQL_FILE, "r", encoding="utf-8") as sql_file:
    sql_script = sql_file.read()

with engine.begin() as conn:
    conn.exec_driver_sql(sql_script)

logger.info("STEP 3 COMPLETED: PostgreSQL staging table initialized.")


# Step 4: Scan incoming CSV files and validate file size and headers.

valid_files = []
dataframes = []

source_rows = 0

for file_path in INCOMING_DIR.glob("*.csv"):

    file_size = file_path.stat().st_size

    # File size validation.
    if file_size < MIN_FILE_SIZE:

        logger.warning(
            "File rejected: %s | Size: %s bytes | Minimum required: %s bytes",
            file_path.name,
            file_size,
            MIN_FILE_SIZE
        )

        shutil.move(
            str(file_path),
            str(REJECTED_DIR / file_path.name)
        )

        continue

    # Header-only validation.
    file_columns = pd.read_csv(
        file_path,
        nrows=0
    ).columns.tolist()

    missing_columns = [
        column
        for column in REQUIRED_COLUMNS
        if column not in file_columns
    ]

    if missing_columns:

        logger.warning(
            "File rejected: %s | Missing columns: %s",
            file_path.name,
            missing_columns
        )

        shutil.move(
            str(file_path),
            str(REJECTED_DIR / file_path.name)
        )

        continue

    # Read files that passed both validation gates.
    df = pd.read_csv(file_path)

    source_rows += len(df)

    dataframes.append(df)
    valid_files.append(file_path)

    logger.info("File validation passed: %s", file_path.name)


logger.info("STEP 4 COMPLETED: Incoming file validation finished.")


# Step 5: Read valid files and normalize text and rebate values.

df = pd.concat(dataframes, ignore_index=True)

text_columns = [
    "order_id",
    "drug_code",
    "hcp_name",
    "territory",
    "order_status"
]

for column in text_columns:

    df[column] = (
        df[column]
        .astype("string")
        .str.strip()
        .str.upper()
    )


# Replace missing and empty rebate values with zero.
df["rebate_pct"] = (
    df["rebate_pct"]
    .replace(r"^\s*$", pd.NA, regex=True)
    .fillna(0.00)
)

logger.info("STEP 5 COMPLETED: Text normalization and rebate handling finished.")


# Step 6: Parse dates, convert data types, and remove duplicates.

df["order_date"] = pd.to_datetime(
    df["order_date"],
    dayfirst=True,
    format="mixed"
).dt.date

df["vials_qty"] = df["vials_qty"].astype("int64")

df["unit_price_usd"] = df["unit_price_usd"].astype("float64")

df["rebate_pct"] = df["rebate_pct"].astype("float64")


# Remove duplicate order IDs and retain the latest record.
duplicate_rows = df.duplicated(
    subset=["order_id"],
    keep="last"
).sum()

df = df.drop_duplicates(
    subset=["order_id"],
    keep="last"
)

logger.info(
    "Duplicate records dropped: %s",
    duplicate_rows
)

logger.info("STEP 6 COMPLETED: Date parsing, type casting and deduplication finished.")


# Step 7: Quarantine records with invalid quantities or rebates.

mask_qty = df["vials_qty"] <= 0

mask_reb = (
    (df["rebate_pct"] < 0) |
    (df["rebate_pct"] > MAX_REBATE)
)

invalid_mask = mask_qty | mask_reb

quarantine_df = df.loc[invalid_mask].copy()

# Assign rejection reasons.
quarantine_df["rejection_reason"] = ""

quarantine_df.loc[
    mask_qty & ~mask_reb,
    "rejection_reason"
] = "INVALID_QTY"

quarantine_df.loc[
    ~mask_qty & mask_reb,
    "rejection_reason"
] = "REBATE_OUT_OF_RANGE"

quarantine_df.loc[
    mask_qty & mask_reb,
    "rejection_reason"
] = "INVALID_QTY, REBATE_OUT_OF_RANGE"


# Keep records that passed business rules.
clean_df = df.loc[~invalid_mask].copy()

quarantined_rows = len(quarantine_df)

logger.info(
    "Quarantined records: %s",
    quarantined_rows
)

logger.info("STEP 7 COMPLETED: Row-level quarantine finished.")


# Step 8: Filter cancelled records and calculate commercial amounts.

cancelled_mask = clean_df["order_status"] == "CANCELLED"

cancelled_rows = cancelled_mask.sum()

clean_df = clean_df.loc[~cancelled_mask].copy()


# Calculate gross and net amounts.
clean_df["gross_amount_usd"] = (
    clean_df["vials_qty"] * clean_df["unit_price_usd"]
).round(2)

clean_df["net_amount_usd"] = (
    clean_df["gross_amount_usd"] *
    (1 - clean_df["rebate_pct"] / 100)
).round(2)

logger.info(
    "Cancelled records filtered: %s",
    cancelled_rows
)

logger.info("STEP 8 COMPLETED: Cancelled records filtered and amounts calculated.")


# Step 9: Load clean records into PostgreSQL and export quarantine data.

# Export quarantined records.
quarantine_df.to_csv(
    QUARANTINE_CSV,
    index=False
)


# Clear previous records and insert clean records.
with engine.begin() as conn:

    conn.execute(
        text("TRUNCATE TABLE stg_clean_pharmacy_orders")
    )

    clean_df.to_sql(
        name="stg_clean_pharmacy_orders",
        con=conn,
        if_exists="append",
        index=False
    )


loaded_rows = len(clean_df)

logger.info(
    "PostgreSQL records inserted: %s",
    loaded_rows
)

logger.info(
    "Quarantine CSV exported: %s",
    QUARANTINE_CSV
)

logger.info("STEP 9 COMPLETED: Database loading and quarantine export finished.")


# Step 10: Archive processed files and log reconciliation results.

for file_path in valid_files:

    shutil.move(
        str(file_path),
        str(ARCHIVE_DIR / file_path.name)
    )

    logger.info(
        "File archived successfully: %s",
        file_path.name
    )


# Verify batch reconciliation.
reconciled_rows = (
    loaded_rows +
    quarantined_rows +
    duplicate_rows +
    cancelled_rows
)

logger.info("==================================================")
logger.info("BATCH EXECUTION SUMMARY")
logger.info("==================================================")

logger.info("Source rows: %s", source_rows)
logger.info("Loaded rows: %s", loaded_rows)
logger.info("Quarantined rows: %s", quarantined_rows)
logger.info("Duplicate rows: %s", duplicate_rows)
logger.info("Cancelled rows: %s", cancelled_rows)

logger.info(
    "RECONCILIATION: %s = %s + %s + %s + %s",
    source_rows,
    loaded_rows,
    quarantined_rows,
    duplicate_rows,
    cancelled_rows
)

logger.info(
    "Reconciliation status: %s",
    "BALANCED" if source_rows == reconciled_rows else "NOT BALANCED"
)

logger.info("STEP 10 COMPLETED: Archiving and reconciliation finished.")

engine.dispose()

logger.info("validate_clean_transform.py execution completed.")
