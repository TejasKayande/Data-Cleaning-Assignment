# AWS Data Engineering Pipeline

An end-to-end data engineering project that ingests data from the DummyJSON API, processes and validates it through a multi-layer data pipeline, stores analytical datasets in Amazon S3, and provides interactive analytics through a Streamlit dashboard.

## Project Overview

This project implements a cloud-based data pipeline using Python and AWS services. It extracts product, user, and cart data from the DummyJSON API, transforms the raw records into structured datasets, and builds analytical tables for reporting.

The pipeline follows a **Medallion Architecture** with three layers:

- **Bronze:** Stores raw API responses in JSON format.
- **Silver:** Contains cleaned, validated, deduplicated data in Parquet format.
- **Gold:** Contains analytical dimension and fact tables ready for querying and visualization.

## Architecture

```text
             DummyJSON API
                   |
                   v
          Data Ingestion
          (Python + Requests)
                   |
                   v
             Amazon S3
             BRONZE LAYER
             Raw JSON Data
                   |
                   v
           Data Cleaning
          (Pandas + PyArrow)
                   |
                   v
             Amazon S3
             SILVER LAYER
       Cleaned Parquet Datasets
                   |
                   v
          Data Modelling
          (Pandas + PyArrow)
                   |
                   v
             Amazon S3
              GOLD LAYER
        Dimension and Fact Tables
                   |
             +-----+------+
             |            |
             v            v
          DuckDB       Streamlit
          SQL Queries   Dashboard
```

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Pipeline implementation |
| Requests | API communication |
| Pandas | Data transformation and cleaning |
| PyArrow | Parquet serialization |
| Boto3 | AWS service integration |
| Amazon S3 | Cloud data storage |
| AWS Lambda | Pipeline execution |
| Docker | Lambda container packaging |
| DuckDB | Analytical SQL queries |
| Streamlit | Interactive dashboard |
| Plotly | Data visualizations |

## Data Source

The pipeline uses the [DummyJSON API](https://dummyjson.com/) as its data source.

Three entities are ingested:

- **Products:** Product information such as title, category, brand, price, rating, and stock.
- **Users:** Customer information such as name, email, gender, and age.
- **Carts:** Cart information, including user references and nested product details.

The API supports pagination. The ingestion process retrieves records in pages using the `limit` and `skip` parameters.

## Pipeline Stages

### 1. Bronze Layer — Data Ingestion

Implemented in `src/ingestion.py`.

The ingestion process:

1. Connects to the DummyJSON API.
2. Fetches products, users, and carts using pagination.
3. Uses HTTP retries to handle temporary API failures.
4. Generates a unique batch ID for each ingestion run.
5. Stores the raw API responses as JSON objects in Amazon S3.
6. Generates an ingestion manifest containing execution metadata and status.

S3 object structure:

```text
bronze/
├── products/
│   └── ingestion_date=YYYY-MM-DD/
│       └── batch_id=<uuid>/
│           └── page_0001.json
├── users/
│   └── ingestion_date=YYYY-MM-DD/
│       └── batch_id=<uuid>/
│           └── page_0001.json
└── carts/
    └── ingestion_date=YYYY-MM-DD/
        └── batch_id=<uuid>/
            └── page_0001.json

logs/
└── ingestion/
    └── <batch_id>.json
```

Each run uses a unique batch ID, preserving previously ingested raw data rather than overwriting it.

**Note:** The current implementation performs full ingestion. Incremental ingestion and change tracking are not implemented.

### 2. Silver Layer — Data Cleaning

Implemented in `src/cleaning.py`.

The cleaning process reads raw records from the Bronze layer and applies validation rules.

**Validation rules:**

| Entity | Validation |
|---|---|
| Products | ID must be present and numeric |
| Products | Title must not be empty |
| Products | Price must be numeric and non-negative |
| Users | ID must be present and numeric |
| Users | Email must be present and contain `@` |
| Carts | ID must be present and numeric |
| Carts | Total must be numeric and non-negative |

Records that fail validation are moved into separate rejected datasets with rejection reasons.

Valid records are deduplicated using their respective IDs.

The cleaned datasets are stored in Parquet format.

S3 structure:

```text
silver/
├── products/
│   └── products.parquet
├── users/
│   └── users.parquet
├── carts/
│   └── carts.parquet
└── rejected/
    ├── products_rejected.parquet
    ├── users_rejected.parquet
    └── carts_rejected.parquet
```

### 3. Gold Layer — Data Modelling

Implemented in `src/modelling.py`.

The Gold layer transforms cleaned Silver datasets into an analytical star schema.

**Dimension tables**

- `dim_product`: Product attributes including category, brand, price, rating, and stock.
- `dim_customer`: Customer attributes including name, email, gender, and age.

**Fact table**

- `fact_cart_items`: Contains individual product entries extracted from cart records.

The nested product arrays inside cart records are flattened into individual rows.

**Fact table grain:** One row per unique product per cart.

Important measures include:

- `quantity`
- `unit_price`
- `line_total`
- `discount_percentage`
- `discounted_total`

The modelling process also validates referential integrity to ensure that product and customer references in the fact table exist in their corresponding dimension tables.

S3 structure:

```text
gold/
├── dim_product/
│   └── dim_product.parquet
├── dim_customer/
│   └── dim_customer.parquet
└── fact_cart_items/
    └── fact_cart_items.parquet
```

## Analytics and Dashboard

The interactive dashboard is implemented in `dashboard.py` using Streamlit, DuckDB, and Plotly.

The dashboard loads Gold datasets directly from Amazon S3 and provides:

- Total product, customer, and cart counts.
- Total quantity of products in carts.
- Gross and discounted cart-item values.
- Category-wise cart value analysis.
- Top 10 products by quantity.
- Top customers by cart-item value.
- Interactive category and brand filters.
- Data exploration of the analytical tables.

The dashboard uses DuckDB for analytical queries and Plotly for interactive visualizations.

**Important:** Cart values represent cart activity, not confirmed sales or realized revenue.

## SQL Analytics

Analytical queries are maintained in `queries.sql` and can be executed using DuckDB through `run_queries.py`.

Example:

```sql
SELECT
    p.category,
    SUM(f.line_total) AS total_cart_value
FROM fact_cart_items f
JOIN dim_product p
    ON f.product_id = p.product_id
GROUP BY p.category
ORDER BY total_cart_value DESC
LIMIT 5;
```

## AWS Deployment

The pipeline is packaged as a Docker container for execution through AWS Lambda.

- **Amazon S3** stores the Bronze, Silver, and Gold datasets.
- **AWS Lambda** provides the execution environment for the pipeline.
- **Docker** packages the application and its dependencies into a container image.
- **Boto3** handles communication with Amazon S3.

The dashboard reads the Gold datasets from S3.

## Project Structure

```text
Data-Pipeline-Assignment/
│
├── src/
│   ├── ingestion.py
│   ├── cleaning.py
│   ├── modelling.py
│   └── clear_s3.py
│
├── .github/
│   └── workflows/
│       └── deploy.yml
│
├── dashboard.py
├── lambda_handler.py
├── run_queries.py
├── queries.sql
├── requirements.txt
├── Dockerfile
├── build_docker.bat
├── repackage.bat
├── .env
└── README.md
```

## Local Setup

### Prerequisites

- Python 3.10 or higher
- AWS account
- An Amazon S3 bucket
- AWS credentials with appropriate S3 permissions

### 1. Clone the repository

```bash
git clone <repository-url>
cd Data-Pipeline-Assignment
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
AWS_REGION=ap-south-1
S3_BUCKET=your-s3-bucket-name
```

Configure AWS credentials using an appropriate AWS credential provider, such as the AWS CLI.

Never commit AWS credentials or the `.env` file to version control.

### 5. Execute the pipeline

Run the pipeline stages in order:

```bash
python src/ingestion.py
python src/cleaning.py
python src/modelling.py
```

### 6. Run SQL analytics

```bash
python run_queries.py
```

### 7. Launch the dashboard

```bash
streamlit run dashboard.py
```

## Assumptions and Limitations

- The pipeline currently performs full ingestion rather than incremental ingestion.
- Bronze retains separate ingestion batches; Silver and Gold datasets are regenerated using the available Bronze data.
- Data validation applies basic structural and business-rule checks, not exhaustive domain validation.
- Cart records are treated as cart activity, not completed transactions.
- The fact table does not include a dedicated date dimension or transaction timestamp, limiting time-series analysis.
- Deduplication uses source IDs and keeps the first occurrence.
- The project uses DummyJSON as a demonstration data source rather than a production transactional system.

## Conclusion

This project demonstrates an end-to-end data engineering workflow covering API ingestion, cloud storage, data quality validation, dimensional modelling, analytical querying, and interactive visualization using Python and AWS.
