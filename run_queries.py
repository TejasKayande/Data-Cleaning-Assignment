
import io
import os

import boto3
import duckdb

from dotenv import load_dotenv


load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
S3_BUCKET = os.getenv("S3_BUCKET")


def load_parquet_from_s3(s3_client, connection, key, table_name):
    response = s3_client.get_object(
        Bucket=S3_BUCKET,
        Key=key
    )

    parquet_data = response["Body"].read()

    connection.register(
        table_name,
        connection.read_parquet(io.BytesIO(parquet_data))
    )

    print(f"Loaded {table_name} from S3")


def run_queries():
    if not S3_BUCKET:
        raise ValueError("S3_BUCKET is missing")

    s3_client = boto3.client(
        "s3",
        region_name=AWS_REGION
    )

    connection = duckdb.connect(":memory:")

    try:
        load_parquet_from_s3(
            s3_client,
            connection,
            "gold/dim_product/dim_product.parquet",
            "dim_product"
        )

        load_parquet_from_s3(
            s3_client,
            connection,
            "gold/dim_customer/dim_customer.parquet",
            "dim_customer"
        )

        load_parquet_from_s3(
            s3_client,
            connection,
            "gold/fact_cart_items/fact_cart_items.parquet",
            "fact_cart_items"
        )

        with open("queries.sql", "r", encoding="utf-8") as file:
            sql = file.read()

        sql = "\n".join(
            line for line in sql.splitlines()
            if not line.strip().startswith("--")
        )

        queries = [
            query.strip()
            for query in sql.split(";")
            if query.strip()
        ]

        for index, query in enumerate(queries, start=1):
            print(f"\n{'=' * 60}")
            print(f"QUERY {index}")
            print("=" * 60)

            result = connection.execute(query)
            print(result.fetchdf().to_string(index=False))

        return {
            "status": "SUCCESS",
            "queries_executed": len(queries)
        }

    finally:
        connection.close()


if __name__ == "__main__":
    run_queries()
