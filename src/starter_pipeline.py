"""
Customer 360 Analytics Pipeline
===============================

This script performs an ETL (Extract, Transform, Load) process to build a
unified "Customer 360" view from multiple data sources. It cleans the data,
engineers new features, and generates several summary CSV files for analytics
and dashboarding.

Input sources:
    data/orders_source.csv
    data/customers_source.csv
    data/support_tickets_source.csv

Expected outputs:
    outputs/customer_360.csv
    outputs/kpi_summary.csv
    outputs/region_revenue.csv
    outputs/category_revenue.csv
    outputs/data_quality_report.csv
"""

from pathlib import Path

import pandas as pd


# Define project root and key directories
ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
OUTPUT_DIR = ROOT / "output"
SOURCE_FILES = {
    # A dictionary mapping a friendly name to a source file
    "orders": "orders_source.csv",
    "customers": "customers_source.csv",
    "tickets": "support_tickets_source.csv",
}


def load_sources(data_dir=DATA_DIR):
    """Load all source CSVs from the data directory into pandas DataFrames.

    Args:
        data_dir (Path, optional): The directory containing source files.
                                   Defaults to DATA_DIR.

    Raises:
        FileNotFoundError: If a source file defined in SOURCE_FILES is not found.

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]: A tuple containing the
        orders, customers, and tickets DataFrames.
    """
    dataframes = {}
    # Loop through source files and read them into a dictionary of DataFrames
    for key, filename in SOURCE_FILES.items():
        file_path = data_dir / filename
        if not file_path.is_file():
            raise FileNotFoundError(
                f"Source file not found: {filename}. Expected at: {file_path}"
            )
        dataframes[key] = pd.read_csv(file_path)
    return dataframes["orders"], dataframes["customers"], dataframes["tickets"]


def clean_orders(orders):
    """Clean and preprocess the orders DataFrame.

    This function performs several cleaning steps:
    - Removes duplicate order IDs.
    - Cleans and standardizes string fields.
    - Converts amount and discount fields to numeric types, handling errors.
    - Validates discount percentages to be within a 0-100 range.
    - Parses order dates, handling invalid formats.
    - Calculates the net revenue for each order.
    """
    # --- Data Quality Report Setup ---
    initial_count = len(orders)
    quality_report = {}

    # Remove duplicate order IDs, keeping the first instance
    orders_deduped = orders.drop_duplicates(subset=["order_id"], keep="first")
    quality_report["duplicate_order_ids_removed"] = initial_count - len(orders_deduped)
    orders = orders_deduped

    # Clean string fields
    orders["customer_id"] = orders["customer_id"].str.strip()
    # orders["customer_name"] = orders["customer_name"].str.title()
    orders["product_category"] = orders["product_category"].str.lower()

    # Convert numeric fields, coercing errors to NaN (Not a Number)
    quality_report["invalid_order_amounts"] = orders["order_amount"].isna().sum()
    orders["order_amount"] = pd.to_numeric(orders["order_amount"], errors="coerce")
    orders["discount_pct"] = pd.to_numeric(orders["discount_pct"], errors="coerce")

    # Validate and clean numeric values
    orders["discount_pct"] = orders["discount_pct"].clip(0, 100)
    orders["discount_pct"] = orders["discount_pct"].fillna(0)

    # Parse date field, coercing errors
    quality_report["invalid_order_dates"] = orders["order_date"].isna().sum()
    orders["order_date"] = pd.to_datetime(orders["order_date"], errors="coerce")

    # Apply business logic for revenue calculation
    orders["net_revenue"] = orders["order_amount"] - (
        orders["order_amount"] * orders["discount_pct"] / 100
    )
    return orders, quality_report


def clean_customers(customers):
    """Clean and preprocess the customers DataFrame.

    This function standardizes customer data by:
    - Trimming leading/trailing whitespace from string columns.
    - Applying title case to customer names for consistency.
    """
    # Clean string fields
    customers["customer_id"] = customers["customer_id"].str.strip()
    customers["customer_name"] = customers["customer_name"].str.title()
    customers["region"] = customers["region"].str.strip()
    return customers, {}  # No quality metrics for customers currently


def clean_tickets(tickets):
    """Clean and preprocess the support tickets DataFrame.

    This function focuses on date handling:
    - Converts created and resolved date strings to datetime objects,
      coercing any parsing errors into NaT (Not a Time).
    - Calculates the number of days taken to resolve a ticket.
    """
    # --- Data Quality Report Setup ---
    quality_report = {}

    # Convert date columns to datetime, coercing errors to NaT (Not a Time)
    resolved_dates = pd.to_datetime(tickets["resolved_date"], errors="coerce")
    created_dates = pd.to_datetime(tickets["created_date"], errors="coerce")

    quality_report["invalid_created_dates"] = created_dates.isna().sum()
    quality_report["invalid_resolved_dates"] = resolved_dates.isna().sum()

    # Calculate resolution days; invalid date calcs will result in NaN
    tickets["resolution_days"] = (
        resolved_dates - created_dates
    ).dt.days
    return tickets, quality_report


def build_customer_360(orders, customers, tickets):
    """Build a unified Customer 360 view.

    This function aggregates data from orders and tickets to the customer level,
    then merges it with the core customer data. It also engineers new features
    to help segment and identify customers.

    Engineered Features:
    - value_tier: Segments customers (Bronze, Silver, Gold, Platinum) based on
      their total net revenue.
    - is_at_risk: A boolean flag to identify customers who may be likely to
      churn based on low satisfaction, long inactivity, or poor support
      experience.
    """
    # Aggregate order data to get per-customer summaries
    order_summary = (
        orders.groupby("customer_id")
        .agg(
            order_count=("order_id", "count"),
            total_net_revenue=("net_revenue", "sum"),
            average_order_value=("net_revenue", "mean"),
            last_order_date=("order_date", "max"),
        )
        .reset_index()
    )

    # Aggregate ticket data to get per-customer summaries
    ticket_summary = (
        tickets.groupby("customer_id")
        .agg(
            ticket_count=("ticket_id", "count"),
            avg_resolution_days=("resolution_days", "mean"),
            avg_satisfaction_score=("satisfaction_score", "mean"),
        )
        .reset_index()
    )

    # Join all data sources together, starting with the customers table
    customer_360 = customers.merge(order_summary, on="customer_id", how="left")
    customer_360 = customer_360.merge(ticket_summary, on="customer_id", how="left")

    # Fill NaN values resulting from left joins for customers with no orders/tickets
    numeric_cols = [
        "order_count",
        "total_net_revenue",
        "average_order_value",
        "ticket_count",
        "avg_resolution_days",
        "avg_satisfaction_score",
    ]
    customer_360[numeric_cols] = customer_360[numeric_cols].fillna(0)

    # --- Feature Engineering ---

    # 1. Value Tier
    # Segment customers into value tiers based on total revenue
    revenue_tiers = [0, 1000, 5000, 15000]
    tier_labels = ["Bronze", "Silver", "Gold", "Diamond", "Platinum"]
    customer_360["value_tier"] = pd.cut(
        customer_360["total_net_revenue"],
        bins=[-float("inf")] + revenue_tiers + [float("inf")],
        labels=tier_labels,
    )

    # 2. Risk Flag
    # Identify at-risk customers based on satisfaction, inactivity, or support experience
    latest_order_date = customer_360["last_order_date"].max()
    customer_360["is_at_risk"] = (
        (customer_360["avg_satisfaction_score"] < 2.5)
        | (customer_360["last_order_date"] < latest_order_date - pd.Timedelta(days=180))
        | (customer_360["avg_resolution_days"] > 14)
    )

    return customer_360


def build_dashboard_outputs(customer_360, orders):
    """Generate several summary DataFrames for dashboarding.

    Args:
        customer_360 (pd.DataFrame): The main customer 360 view.
        orders (pd.DataFrame): The cleaned orders data.

    Returns:
        tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]: A tuple containing
        the kpi_summary, region_revenue, and category_revenue DataFrames.
    """
    # Create a summary of high-level Key Performance Indicators (KPIs)
    kpi_summary = pd.DataFrame(
        [
            {
                # Note: Using nunique() for an accurate distinct count
                "metric": "customers",
                "value": customer_360["customer_id"].nunique(),
            },
            {
                "metric": "total_net_revenue",
                "value": customer_360["total_net_revenue"].sum(),
            },
            {
                "metric": "average_order_value",
                "value": customer_360["average_order_value"].mean(),
            },
            {
                "metric": "average_satisfaction_score",
                "value": customer_360["avg_satisfaction_score"].mean(),
            },
        ]
    )

    # Summarize revenue and customer counts by region
    region_revenue = (
        customer_360.groupby("region")
        .agg(total_net_revenue=("total_net_revenue", "sum"), customers=("customer_id", "count"))
        .reset_index()
    )

    # Summarize revenue and order counts by product category
    category_revenue = (
        orders.groupby("product_category")
        .agg(total_net_revenue=("net_revenue", "sum"), orders=("order_id", "count"))
        .reset_index()
    )

    return kpi_summary, region_revenue, category_revenue


def build_data_quality_report(quality_reports):
    """Build a DataFrame summarizing data quality checks.

    Args:
        quality_reports (dict): A dictionary containing reports from cleaning functions.

    Returns:
        pd.DataFrame: A DataFrame summarizing the data quality checks.
    """
    all_metrics = {}
    for source, report in quality_reports.items():
        for metric, value in report.items():
            all_metrics[f"{source}_{metric}"] = value

    return pd.DataFrame(all_metrics.items(), columns=["metric", "value"])


def save_outputs(outputs):
    """Write all generated DataFrames to CSV files in the output directory.

    Args:
        outputs (dict[str, pd.DataFrame]): A dictionary where keys are the
            output names and values are the DataFrames to save.
    """
    OUTPUT_DIR.mkdir(exist_ok=True)
    for name, df in outputs.items():
        df.to_csv(OUTPUT_DIR / f"{name}.csv", index=False)


def main():
    """The main entry point of the pipeline."""
    # 1. Load source data
    orders, customers, tickets = load_sources()

    # 2. Clean each dataset and collect data quality metrics
    orders, orders_dq = clean_orders(orders)
    customers, customers_dq = clean_customers(customers)
    tickets, tickets_dq = clean_tickets(tickets)
    # 3. Build the main Customer 360 view and dashboard summaries
    customer_360 = build_customer_360(orders, customers, tickets)
    kpi_summary, region_revenue, category_revenue = build_dashboard_outputs(customer_360, orders)

    # 4. Compile and save the data quality report
    data_quality_report = build_data_quality_report({
        "orders": orders_dq,
        "customers": customers_dq,
        "tickets": tickets_dq,
    })

    # 5. Collect all outputs and save them to files
    outputs_to_save = {
        "customer_360": customer_360,
        "kpi_summary": kpi_summary,
        "region_revenue": region_revenue,
        "category_revenue": category_revenue,
        "data_quality_report": data_quality_report,
    }
    save_outputs(outputs_to_save)
    print("Pipeline complete. Outputs written to the outputs folder.")


if __name__ == "__main__":
    # This block allows the script to be run from the command line
    main()
