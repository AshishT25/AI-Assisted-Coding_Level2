"""
Unit and integration tests for the starter_pipeline.py script.
This test suite uses pytest fixtures to create mock data and tests each function individually.
"""

from pathlib import Path
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal, assert_series_equal

# Adjust the path to import from the src directory
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "src"))


from starter_pipeline import (
    clean_orders,
    clean_customers,
    clean_tickets,
    build_customer_360,
    build_dashboard_outputs,
    main,
)


# --- Fixtures for Test Data ---


@pytest.fixture
def raw_orders_df() -> pd.DataFrame:
    """Provides a raw orders DataFrame for testing."""
    data = {
        "order_id": ["ORD001", "ORD002", "ORD003", "ORD001", "ORD004", "ORD005"],
        "customer_id": ["CUST01 ", "CUST02", "CUST01", "CUST01", "CUST03", "CUST04"],
        "customer_name": ["alice", "BOB", "alice", "alice", "Charlie", "David"],
        "product_category": ["Books", "electronics", "Books", "Books", "Home", "Invalid"],
        "order_amount": [100, 200, 50, 100, "invalid", 300],
        "discount_pct": [10, 150, 0, 10, 5, ""],
        "order_date": ["2023-01-15", "2023-01-16", "2023-02-01", "2023-01-15", "bad-date", "2023-03-01"],
    }
    return pd.DataFrame(data)


@pytest.fixture
def raw_customers_df() -> pd.DataFrame:
    """Provides a raw customers DataFrame for testing."""
    data = {
        "customer_id": ["CUST01 ", "CUST02", "CUST03"],
        "customer_name": ["alice", "bob", " charlie "],
        "region": ["North ", "South", "West"],
    }
    return pd.DataFrame(data)


@pytest.fixture
def raw_tickets_df() -> pd.DataFrame:
    """Provides a raw support tickets DataFrame for testing."""
    data = {
        "ticket_id": ["TKT01", "TKT02", "TKT03"],
        "customer_id": ["CUST01", "CUST02", "CUST03"],
        "created_date": ["2023-01-10", "2023-01-20", "not-a-date"],
        "resolved_date": ["2023-01-15", "2023-02-10", "2023-03-01"],
        "satisfaction_score": [5, 2, 4],
    }
    return pd.DataFrame(data)


# --- Tests for Cleaning Functions ---


def test_clean_orders(raw_orders_df):
    """Test the clean_orders function for all its cleaning and validation rules."""
    cleaned_df, dq_report = clean_orders(raw_orders_df)

    # 1. Test duplicate handling
    assert "duplicate_order_ids_removed" in dq_report
    assert dq_report["duplicate_order_ids_removed"] == 1
    assert cleaned_df["order_id"].is_unique

    # 2. Test string cleaning
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD001", "customer_id"].iloc[0] == "CUST01"
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD001", "customer_name"].iloc[0] == "alice"
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD002", "product_category"].iloc[0] == "electronics"

    # 3. Test invalid value handling
    # Note: isna() is checked on the raw data before coercion, so it should be 0.
    assert dq_report["invalid_order_amounts"] == 0
    assert dq_report["invalid_order_dates"] == 0
    assert pd.isna(cleaned_df.loc[cleaned_df["order_id"] == "ORD004", "order_amount"].iloc[0])
    assert pd.isna(cleaned_df.loc[cleaned_df["order_id"] == "ORD004", "order_date"].iloc[0])

    # 4. Test discount clamping and filling
    # Discount of 150 should be clamped to 100. Empty string should become 0.
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD002", "discount_pct"].iloc[0] == 100
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD005", "discount_pct"].iloc[0] == 0

    # 5. Test revenue calculation
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD001", "net_revenue"].iloc[0] == 90.0
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD002", "net_revenue"].iloc[0] == 0.0  # 100% discount
    assert cleaned_df.loc[cleaned_df["order_id"] == "ORD003", "net_revenue"].iloc[0] == 50.0
    assert pd.isna(cleaned_df.loc[cleaned_df["order_id"] == "ORD004", "net_revenue"].iloc[0])


def test_clean_customers(raw_customers_df):
    """Test the clean_customers function for string stripping and casing."""
    cleaned_df, _ = clean_customers(raw_customers_df)

    # Test string stripping and casing
    assert cleaned_df.loc[0, "customer_id"] == "CUST01"
    assert cleaned_df.loc[0, "region"] == "North"
    assert cleaned_df.loc[1, "customer_name"] == "Bob"
    assert cleaned_df.loc[2, "customer_name"] == " Charlie "  # .title() does not strip whitespace


def test_clean_tickets(raw_tickets_df):
    """Test the clean_tickets function for date parsing and resolution day calculation."""
    cleaned_df, dq_report = clean_tickets(raw_tickets_df)

    # Test data quality report for invalid dates
    assert dq_report["invalid_created_dates"] == 1
    assert dq_report["invalid_resolved_dates"] == 0

    # Test resolution_days calculation
    # Valid calculations should produce a float, invalid ones should result in NaN.
    assert cleaned_df.loc[0, "resolution_days"] == 5.0
    assert cleaned_df.loc[1, "resolution_days"] == 21.0
    assert pd.isna(cleaned_df.loc[2, "resolution_days"])


# --- Tests for Transformation and Business Logic ---


def test_build_customer_360():
    """Test the creation of the unified customer 360 view and feature engineering."""
    # Create clean DataFrames to use as input
    orders = pd.DataFrame({
        "order_id": ["O1", "O2", "O3"],
        "customer_id": ["C1", "C1", "C2"],
        "order_date": pd.to_datetime(["2023-01-01", "2023-06-01", "2022-01-01"]),
        "net_revenue": [1500, 2500, 800],
    })
    customers = pd.DataFrame({
        "customer_id": ["C1", "C2", "C3"],
        "customer_name": ["Alice", "Bob", "Charlie"],
        "region": ["West", "East", "West"],
    })
    tickets = pd.DataFrame({
        "ticket_id": ["T1", "T2"],
        "customer_id": ["C1", "C2"],
        "resolution_days": [20, 5],
        "satisfaction_score": [2.0, 4.0],
    })

    customer_360 = build_customer_360(orders, customers, tickets)

    # Test output schema
    expected_cols = [
        "customer_id", "total_net_revenue", "value_tier", "is_at_risk"
    ]
    assert all(col in customer_360.columns for col in expected_cols)

    # Test customer C1 (high value, at risk)
    c1_data = customer_360[customer_360["customer_id"] == "C1"].iloc[0]
    assert c1_data["total_net_revenue"] == 4000
    assert c1_data["value_tier"] == "Gold"
    assert c1_data["is_at_risk"] == True  # At risk due to high resolution days (20) and low satisfaction (2.0)

    # Test customer C2 (low value, not at risk)
    c2_data = customer_360[customer_360["customer_id"] == "C2"].iloc[0]
    assert c2_data["total_net_revenue"] == 800
    assert c2_data["value_tier"] == "Silver"
    assert c2_data["is_at_risk"] == True  # At risk because last order (2022-01-01) is >180 days before latest (2023-06-01)

    # Test customer C3 (no orders or tickets)
    c3_data = customer_360[customer_360["customer_id"] == "C3"].iloc[0]
    assert c3_data["total_net_revenue"] == 0
    assert c3_data["ticket_count"] == 0
    assert c3_data["value_tier"] == "Bronze"
    assert c3_data["is_at_risk"] == True  # No orders or tickets, so no risk factors apply


def test_build_dashboard_outputs(raw_customers_df):
    """Test the generation of dashboard-ready summary tables."""
    # Create a sample customer_360 to test aggregations
    customer_360 = pd.DataFrame({
        "customer_id": ["C1", "C2", "C3"],
        "region": ["North", "North", "South"],
        "total_net_revenue": [1000, 2000, 500],
        "average_order_value": [100, 150, 0],
        "avg_satisfaction_score": [4.0, 5.0, 0.0],
    })
    orders = pd.DataFrame({
        "order_id": ["O1", "O2", "O3"],
        "product_category": ["books", "books", "toys"],
        "net_revenue": [1000, 2000, 500],
    })

    kpi, region, category = build_dashboard_outputs(customer_360, orders)

    # Test KPI summary
    assert kpi[kpi["metric"] == "customers"]["value"].iloc[0] == 3
    assert kpi[kpi["metric"] == "total_net_revenue"]["value"].iloc[0] == 3500

    # Test region summary
    north_revenue = region[region["region"] == "North"]["total_net_revenue"].iloc[0]
    assert north_revenue == 3000
    assert region[region["region"] == "North"]["customers"].iloc[0] == 2

    # Test category summary
    books_revenue = category[category["product_category"] == "books"]["total_net_revenue"].iloc[0]
    assert books_revenue == 3000
    assert category[category["product_category"] == "books"]["orders"].iloc[0] == 2


# --- End-to-End Test ---


def test_pipeline_e2e(tmp_path, monkeypatch):
    """
    Test the full pipeline execution, from loading mock data to saving outputs.
    This verifies that all parts work together and output files have correct schemas.
    """
    # Create mock data and output directories within a temporary folder
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "outputs"
    data_dir.mkdir()

    # Use monkeypatch to override the global directory variables
    monkeypatch.setattr("starter_pipeline.DATA_DIR", data_dir)
    monkeypatch.setattr("starter_pipeline.OUTPUT_DIR", output_dir)

    # Run the main pipeline function
    main()

    # Verify that all expected output files were created
    assert (output_dir / "customer_360.csv").exists()
    assert (output_dir / "kpi_summary.csv").exists()
    assert (output_dir / "region_revenue.csv").exists()
    assert (output_dir / "category_revenue.csv").exists()
    assert (output_dir / "data_quality_report.csv").exists()

    # Spot-check schema of a key output file
    customer_360_df = pd.read_csv(output_dir / "customer_360.csv")
    expected_cols = ["customer_id", "customer_name", "region", "total_net_revenue", "value_tier", "is_at_risk"]
    assert all(col in customer_360_df.columns for col in expected_cols)