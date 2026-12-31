
import json
import logging
import os
import io

import boto3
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

s3 = boto3.client("s3", region_name=AWS_REGION)


def read_bronze_records(entity_name):
    prefix = f"bronze/{entity_name}/"

    paginator = s3.get_paginator("list_objects_v2")

    records = []

    for page in paginator.paginate(
        Bucket=S3_BUCKET,
        Prefix=prefix,
    ):
        for obj in page.get("Contents", []):
            response = s3.get_object(
                Bucket=S3_BUCKET,
                Key=obj["Key"],
            )

            payload = json.loads(
                response["Body"].read().decode("utf-8")
            )

            records.extend(payload.get(entity_name, []))

    logger.info(
        "%s: read %s raw records",
        entity_name,
        len(records),
    )

    return records


def clean_entity(entity_name, records):
    df = pd.DataFrame(records)

    if df.empty:
        logger.warning("%s: no records found", entity_name)
        return df, pd.DataFrame()

    rejection_reasons = {}

    def reject(index, reason):
        rejection_reasons.setdefault(index, []).append(reason)

    # Required ID validation
    if "id" not in df.columns:
        raise ValueError(f"{entity_name}: missing ID column")

    for index, value in df["id"].items():
        if pd.isna(value):
            reject(index, "Missing ID")
        elif not str(value).isdigit():
            reject(index, "Invalid ID")

    # Entity-specific validation
    if entity_name == "products":
        for index, row in df.iterrows():
            if pd.isna(row.get("title")) or not str(row["title"]).strip():
                reject(index, "Missing product title")

            try:
                price = float(row.get("price"))
                if price < 0:
                    reject(index, "Negative product price")
            except (TypeError, ValueError):
                reject(index, "Invalid product price")

    elif entity_name == "users":
        for index, row in df.iterrows():
            email = row.get("email")

            if pd.isna(email) or "@" not in str(email):
                reject(index, "Invalid or missing email")

    elif entity_name == "carts":
        for index, row in df.iterrows():
            try:
                total = float(row.get("total"))
                if total < 0:
                    reject(index, "Negative cart total")
            except (TypeError, ValueError):
                reject(index, "Invalid cart total")

    rejected_indices = list(rejection_reasons.keys())

    rejected_df = df.loc[rejected_indices].copy()

    if not rejected_df.empty:
        rejected_df["rejection_reason"] = [
            "; ".join(rejection_reasons[index])
            for index in rejected_df.index
        ]

    valid_df = df.drop(index=rejected_indices).copy()

    duplicate_count = valid_df.duplicated(
        subset=["id"],
        keep="first",
    ).sum()

    valid_df = valid_df.drop_duplicates(
        subset=["id"],
        keep="first",
    )

    logger.info(
        "%s: valid=%s rejected=%s duplicates_removed=%s",
        entity_name,
        len(valid_df),
        len(rejected_df),
        duplicate_count,
    )

    return valid_df, rejected_df


def upload_parquet(df, key):
    if df.empty:
        logger.info("Skipping empty output: %s", key)
        return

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

    logger.info("Uploaded s3://%s/%s", S3_BUCKET, key)


def run_cleaning():
    if not S3_BUCKET:
        raise ValueError("S3_BUCKET is missing from .env")

    summary = {}

    for entity_name in ["products", "users", "carts"]:
        records = read_bronze_records(entity_name)

        valid_df, rejected_df = clean_entity(
            entity_name,
            records,
        )

        silver_key = f"silver/{entity_name}/{entity_name}.parquet"
        rejected_key = f"silver/rejected/{entity_name}_rejected.parquet"

        upload_parquet(valid_df, silver_key)
        upload_parquet(rejected_df, rejected_key)

        summary[entity_name] = {
            "source_records": len(records),
            "valid_records": len(valid_df),
            "rejected_records": len(rejected_df),
        }

    logger.info("Cleaning summary: %s", summary)

    return summary


if __name__ == "__main__":
    run_cleaning()
