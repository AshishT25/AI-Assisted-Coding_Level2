# Project AI Native: Customer 360 Analytics Pipeline

This project contains a Python-based ETL pipeline for a Customer 360 analytics use case. The pipeline extracts data from CSV files, cleans and transforms it using the pandas library, and loads the output into a set of new CSV files ready for analysis.

This project was completed with the assistance of an AI coding assistant to demonstrate modern AI-native development workflows.

## Features

- **Data Ingestion**: Loads customer, order, and support ticket data from source CSVs.
- **Data Cleaning**: Handles duplicates, standardizes text fields, and gracefully manages invalid or missing data.
- **Feature Engineering**: Creates new, insightful features such as customer value tiers and a churn risk flag.
- **Data Aggregation**: Generates summary tables for high-level KPIs, regional performance, and category-level revenue.
- **Data Quality Reporting**: Produces a report detailing the number of records impacted by cleaning and validation rules.
- **Unit & Integration Testing**: Includes a comprehensive test suite using `pytest` to ensure pipeline reliability.

## Project Structure

```
├── data/
│   ├── customers_source.csv
│   ├── orders_source.csv
│   └── support_tickets_source.csv
├── outputs/
│   └── (.gitkeep)
├── src/
│   └── starter_pipeline.py
├── tests/
│   └── test_starter_pipeline.py
└── README.md
```

## Setup and Installation

1.  **Clone the repository** (if applicable).

2.  **Install dependencies**: It is recommended to use a virtual environment. This project requires Python 3.8+ and the following libraries:

    ```sh
    pip install pandas pytest streamlit
    ```

## How to Run

### Running the Pipeline

To execute the entire ETL pipeline, run the `starter_pipeline.py` script from the project's root directory:

```sh
python src/starter_pipeline.py
```

Upon successful execution, the console will print a confirmation message, and all output files will be saved in the `outputs/` directory.

### Running the Dashboard Application

To launch the interactive Streamlit dashboard, first ensure the pipeline has been run at least once. Then, execute the following command:

```sh
streamlit run src/customer_360_app.py
```

This will open the dashboard in a new browser tab.

### Running the Tests

To verify the correctness of the pipeline's logic, run the test suite using `pytest`:

```sh
pytest
```
