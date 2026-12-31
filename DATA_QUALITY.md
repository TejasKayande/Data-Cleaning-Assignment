# Data Quality and Validation

## 1. Overview

Data quality is an important part of the data pipeline. The Silver layer applies validation and cleaning rules to records ingested from the DummyJSON API before they are used for analytical modelling.

The objective is to:
- Identify missing or invalid values.
- Reject records that do not satisfy validation rules.
- Remove duplicate records.
- Maintain consistent data types.
- Preserve rejected records for inspection.
- Ensure referential integrity in the Gold layer.

The pipeline applies these checks across three entities: Products, Users, and Carts.

## 2. Data Quality Workflow

```text
       Bronze Layer
        Raw JSON Data
              |
              v
        Load Records
              |
              v
      Apply Validation Rules
              |
        +-----+-----+
        |           |
        v           v
    Valid Rows   Rejected Rows
        |           |
        v           v
    Deduplication  Store Rejection
        |           Reasons
        v
    Silver Parquet
        |
        v
    Gold Modelling
        |
        v
 Referential Integrity
      Validation
```

## 3. Validation Rules

The following validation rules are implemented in `src/cleaning.py`.

### 3.1 Products

| Field | Validation Rule | Action on Failure |
|---|---|---|
| `id` | Must be present and numeric | Reject record |
| `title` | Must not be missing or blank | Reject record |
| `price` | Must be convertible to a numeric value | Reject record |
| `price` | Must be greater than or equal to zero | Reject record |

### 3.2 Users

| Field | Validation Rule | Action on Failure |
|---|---|---|
| `id` | Must be present and numeric | Reject record |
| `email` | Must be present | Reject record |
| `email` | Must contain `@` | Reject record |

Email validation is intentionally basic. It checks for the presence of `@` but does not perform complete email-format validation.

### 3.3 Carts

| Field | Validation Rule | Action on Failure |
|---|---|---|
| `id` | Must be present and numeric | Reject record |
| `total` | Must be convertible to a numeric value | Reject record |
| `total` | Must be greater than or equal to zero | Reject record |

## 4. Rejected Records

Records that fail validation are separated from valid records.

For each rejected record, the pipeline records the reason for rejection in a `rejection_reason` column.

If a record violates multiple rules, the corresponding reasons are combined into a single field, separated by semicolons.

Example:

| id | title | price | rejection_reason |
|---|---|---:|---|
| 101 | Empty title | -10 | price must be non-negative |
| 102 | | 25 | title is missing |
| null | Sample product | 50 | id is missing or invalid |

Rejected records are stored separately in Amazon S3:

```text
silver/
└── rejected/
    ├── products_rejected.parquet
    ├── users_rejected.parquet
    └── carts_rejected.parquet
```

This allows invalid records to be inspected without including them in downstream analytical datasets.

## 5. Deduplication

After validation, duplicate records are removed using the source entity ID.

| Entity | Deduplication Key |
|---|---|
| Products | `id` |
| Users | `id` |
| Carts | `id` |

The pipeline uses `drop_duplicates()` and retains the first occurrence of each ID.

This prevents duplicate source records from being included in the cleaned Silver datasets.

**Limitation:** Since the Bronze layer retains historical ingestion batches, the first occurrence may belong to an older batch. If a record changes between ingestion runs, the current implementation may retain the older version rather than the latest one.

## 6. Data Type Handling

The pipeline uses Pandas to process and validate records.

- Product prices are converted to numeric values.
- Cart totals are converted to numeric values.
- Invalid numeric conversions are treated as validation failures.
- Cleaned datasets are serialized into Parquet format using PyArrow.

Parquet provides a structured, columnar storage format suitable for analytical workloads.

## 7. Referential Integrity

Additional validation is performed during Gold layer modelling in `src/modelling.py`.

The fact table, `fact_cart_items`, contains references to products and customers.

The pipeline verifies that:

- Every `product_id` in the fact table exists in `dim_product`.
- Every `user_id` in the fact table exists in `dim_customer`.

If references to missing dimension records are detected, the modelling process raises an error instead of silently producing an inconsistent analytical dataset.

This helps maintain the integrity of the star schema.

## 8. Data Quality Checks Summary

| Check | Products | Users | Carts |
|---|:---:|:---:|:---:|
| ID presence | Yes | Yes | Yes |
| Numeric ID | Yes | Yes | Yes |
| Required field validation | Title | Email | — |
| Numeric value validation | Price | — | Total |
| Non-negative value validation | Price | — | Total |
| Duplicate removal | Yes | Yes | Yes |
| Rejected record storage | Yes | Yes | Yes |

Additional Gold layer checks:

| Check | Implementation |
|---|---|
| Fact table must not be empty | Yes |
| Product referential integrity | Yes |
| Customer referential integrity | Yes |

## 9. Known Limitations

The current implementation uses basic validation rules suitable for a demonstration pipeline. The following improvements could make it more robust:

1. **Email validation:** Implement stricter email-format validation.
2. **Latest-record handling:** Use ingestion timestamps or version information to retain the latest version of updated records.
3. **Null handling:** Add more comprehensive checks for optional and nested fields.
4. **Data freshness:** Track when individual records were last ingested or updated.
5. **Quality metrics:** Calculate valid-record percentages, rejection rates, and duplicate counts for every pipeline run.
6. **Stale rejected datasets:** Handle cases where a later run produces no rejected records, so an older rejected dataset cannot be mistaken for current results.
7. **Schema validation:** Explicitly validate expected columns and data types before downstream processing.

## 10. Conclusion

The data quality process ensures that records entering the analytical layer satisfy basic validation requirements and that invalid records remain available for inspection.

By combining field-level validation, rejection tracking,
