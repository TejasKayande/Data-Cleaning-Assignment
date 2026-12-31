
import io
import json
import logging
import os

import boto3
import numpy as np
import pandas as pd

from dotenv import load_dotenv


load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
S3_BUCKET = os.getenv("S3_BUCKET")


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)

s3 = boto3.client(
    "s3",
    region_name=AWS_REGION,
)


def read_parquet(key):
    response = s3.get_object(
        Bucket=S3_BUCKET,
        Key=key,
    )

    buffer = io.BytesIO(
        response["Body"].read()
    )

    df = pd.read_parquet(buffer)

    logger.info(
        "Read s3://%s/%s (%s rows)",
        S3_BUCKET,
        key,
        len(df),
    )

    return df


def upload_parquet(df, key):
    buffer = io.BytesIO()

    df.to_parquet(
        buffer,
        index=False,
        engine="pyarrow",
    )

    buffer.seek(0)

    s3.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=buffer.getvalue(),
        ContentType="application/octet-stream",
    )

    logger.info(
        "Uploaded s3://%s/%s (%s rows)",
        S3_BUCKET,
        key,
        len(df),
    )


def build_product_dimension(products):
    columns = [
        "id",
        "title",
        "category",
        "brand",
        "price",
        "rating",
        "stock",
    ]

    available_columns = [
        column
        for column in columns
        if column in products.columns
    ]

    dim_product = products[available_columns].copy()

    dim_product = dim_product.rename(
        columns={
            "id": "product_id",
        }
    )

    dim_product = dim_product.drop_duplicates(
        subset=["product_id"]
    )

    return dim_product


def build_customer_dimension(users):
    columns = [
        "id",
        "firstName",
        "lastName",
        "email",
        "gender",
        "age",
    ]

    available_columns = [
        column
        for column in columns
        if column in users.columns
    ]

    dim_customer = users[available_columns].copy()

    dim_customer = dim_customer.rename(
        columns={
            "id": "user_id",
            "firstName": "first_name",
            "lastName": "last_name",
        }
    )

    dim_customer = dim_customer.drop_duplicates(
        subset=["user_id"]
    )

    return dim_customer


def build_cart_item_fact(carts):
    fact_rows = []

    for _, cart in carts.iterrows():
        products = cart.get("products", [])

        # Handle JSON strings
        if isinstance(products, str):
            try:
                products = json.loads(products)
            except json.JSONDecodeError:
                logger.warning(
                    "Cart %s has invalid products JSON",
                    cart.get("id"),
                )
                continue

        # Handle NumPy arrays
        if isinstance(products, np.ndarray):
            products = products.tolist()

        if not isinstance(products, list):
            logger.warning(
                "Cart %s has invalid products data: %s",
                cart.get("id"),
                type(products).__name__,
            )
            continue

        for product in products:
            if not isinstance(product, dict):
                continue

            fact_rows.append({
                "cart_id": cart.get("id"),
                "user_id": cart.get("userId"),
                "product_id": product.get("id"),
                "quantity": product.get("quantity"),
                "unit_price": product.get("price"),
                "line_total": product.get("total"),
                "discount_percentage": product.get(
                    "discountPercentage"
                ),
                "discounted_total": product.get(
                    "discountedTotal"
                ),
            })

    columns = [
        "cart_id",
        "user_id",
        "product_id",
        "quantity",
        "unit_price",
        "line_total",
        "discount_percentage",
        "discounted_total",
    ]

    fact = pd.DataFrame(
        fact_rows,
        columns=columns,
    )

    numeric_columns = [
        "cart_id",
        "user_id",
        "product_id",
        "quantity",
        "unit_price",
        "line_total",
        "discount_percentage",
        "discounted_total",
    ]

    for column in numeric_columns:
        fact[column] = pd.to_numeric(
            fact[column],
            errors="coerce",
        )

    # Remove records without valid identifiers
    fact = fact.dropna(
        subset=[
            "cart_id",
            "user_id",
            "product_id",
        ]
    )

    # One row per product in a cart
    fact = fact.drop_duplicates(
        subset=[
            "cart_id",
            "product_id",
        ],
        keep="first",
    )

    return fact


def validate_referential_integrity(
    fact_cart_items,
    dim_product,
    dim_customer,
):
    if fact_cart_items.empty:
        raise ValueError(
            "Fact cart items table is empty. "
            "No valid cart products were extracted."
        )

    product_ids = set(
        dim_product["product_id"].dropna()
    )

    customer_ids = set(
        dim_customer["user_id"].dropna()
    )

    fact_product_ids = set(
        fact_cart_items["product_id"].dropna()
    )

    fact_customer_ids = set(
        fact_cart_items["user_id"].dropna()
    )

    missing_products = fact_product_ids - product_ids
    missing_customers = fact_customer_ids - customer_ids

    if missing_products:
        raise ValueError(
            f"Fact table contains unknown product IDs: "
            f"{missing_products}"
        )

    if missing_customers:
        raise ValueError(
            f"Fact table contains unknown customer IDs: "
            f"{missing_customers}"
        )

    logger.info("Referential integrity checks passed")


def run_modelling():
    if not S3_BUCKET:
        raise ValueError(
            "S3_BUCKET is missing from .env"
        )

    logger.info("Starting Gold layer modelling")

    # Read Silver datasets
    products = read_parquet(
        "silver/products/products.parquet"
    )

    users = read_parquet(
        "silver/users/users.parquet"
    )

    carts = read_parquet(
        "silver/carts/carts.parquet"
    )

    # Build dimensions
    dim_product = build_product_dimension(
        products
    )

    dim_customer = build_customer_dimension(
        users
    )

    # Build fact table
    fact_cart_items = build_cart_item_fact(
        carts
    )

    # Validate relationships
    validate_referential_integrity(
        fact_cart_items,
        dim_product,
        dim_customer,
    )

    # Upload Gold datasets
    upload_parquet(
        dim_product,
        "gold/dim_product/dim_product.parquet",
    )

    upload_parquet(
        dim_customer,
        "gold/dim_customer/dim_customer.parquet",
    )

    upload_parquet(
        fact_cart_items,
        "gold/fact_cart_items/fact_cart_items.parquet",
    )

    logger.info(
        "Gold layer modelling completed successfully"
    )

    logger.info(
        "Dimension products: %s",
        len(dim_product),
    )

    logger.info(
        "Dimension customers: %s",
        len(dim_customer),
    )

    logger.info(
        "Fact cart items: %s",
        len(fact_cart_items),
    )


if __name__ == "__main__":
    run_modelling()
