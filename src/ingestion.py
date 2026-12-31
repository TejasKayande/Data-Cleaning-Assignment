
import json
import logging
import os
import uuid

from datetime import datetime, timezone

import boto3
import requests

from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
S3_BUCKET = os.getenv("S3_BUCKET")

BASE_URL = "https://dummyjson.com"

PAGE_SIZE = 100
TIMEOUT = 30

ENTITIES = {
    "products": "/products",
    "users": "/users",
    "carts": "/carts",
}


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

logger = logging.getLogger(__name__)


def create_session():
    retry_strategy = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )

    adapter = HTTPAdapter(max_retries=retry_strategy)

    session = requests.Session()
    session.mount("https://", adapter)

    return session


def fetch_entity(session, entity_name, endpoint):
    pages = []
    total = None
    skip = 0
    record_count = 0

    while total is None or skip < total:
        response = session.get(
            f"{BASE_URL}{endpoint}",
            params={
                "limit": PAGE_SIZE,
                "skip": skip,
            },
            timeout=TIMEOUT,
        )

        response.raise_for_status()

        payload = response.json()
        records = payload.get(entity_name, [])

        if total is None:
            total = payload.get("total", 0)

        if not records and skip < total:
            raise RuntimeError(
                f"Unexpected empty page for {entity_name} at offset {skip}"
            )

        pages.append(payload)
        record_count += len(records)

        logger.info(
            "%s: fetched %s records (offset=%s, total=%s)",
            entity_name,
            len(records),
            skip,
            total,
        )

        skip += PAGE_SIZE

    return pages, record_count


def upload_raw_data(s3, entity_name, payload, batch_id, page_number):
    ingestion_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    key = (
        f"bronze/{entity_name}/"
        f"ingestion_date={ingestion_date}/"
        f"batch_id={batch_id}/"
        f"page_{page_number:04d}.json"
    )

    s3.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=json.dumps(payload, default=str).encode("utf-8"),
        ContentType="application/json",
    )

    logger.info("Uploaded s3://%s/%s", S3_BUCKET, key)

    return key


def ingest_entity(session, s3, entity_name, endpoint, batch_id):
    pages, record_count = fetch_entity(
        session,
        entity_name,
        endpoint,
    )

    uploaded_keys = []

    for page_number, payload in enumerate(pages):
        key = upload_raw_data(
            s3,
            entity_name,
            payload,
            batch_id,
            page_number,
        )

        uploaded_keys.append(key)

    return {
        "entity": entity_name,
        "records_fetched": record_count,
        "pages_fetched": len(pages),
        "uploaded_objects": uploaded_keys,
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }


def run_ingestion():
    if not S3_BUCKET:
        raise ValueError("S3_BUCKET is missing from .env")

    s3 = boto3.client(
        "s3",
        region_name=AWS_REGION,
    )

    session = create_session()

    batch_id = str(uuid.uuid4())
    results = []

    manifest = {
        "batch_id": batch_id,
        "status": "FAILED",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "entities": results,
    }

    logger.info("Starting ingestion batch: %s", batch_id)

    try:
        for entity_name, endpoint in ENTITIES.items():
            result = ingest_entity(
                session,
                s3,
                entity_name,
                endpoint,
                batch_id,
            )

            results.append(result)

        manifest["status"] = "SUCCESS"

    except Exception:
        logger.exception("Ingestion batch failed")
        raise

    finally:
        session.close()

        manifest["completed_at"] = datetime.now(timezone.utc).isoformat()

        manifest_key = f"logs/ingestion/{batch_id}.json"

        try:
            s3.put_object(
                Bucket=S3_BUCKET,
                Key=manifest_key,
                Body=json.dumps(manifest, indent=4).encode("utf-8"),
                ContentType="application/json",
            )

            logger.info(
                "Uploaded ingestion manifest: s3://%s/%s",
                S3_BUCKET,
                manifest_key,
            )

        except Exception:
            logger.exception("Failed to upload ingestion manifest")

    logger.info("Ingestion batch completed: %s", batch_id)

    return manifest


if __name__ == "__main__":
    run_ingestion()
