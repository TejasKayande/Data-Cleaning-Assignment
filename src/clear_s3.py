import os

import boto3

from dotenv import load_dotenv


load_dotenv()

AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
S3_BUCKET = os.getenv("S3_BUCKET")

ROOT_FOLDERS = [
    "bronze/",
    "silver/",
    "gold/",
    "logs/",
    "checkpoints/"
]


def clear_bucket():
    if not S3_BUCKET:
        raise ValueError("S3_BUCKET is not configured in .env")

    s3 = boto3.client("s3", region_name=AWS_REGION)

    print(f"Bucket: {S3_BUCKET}")
    print("The following folders will be preserved:")

    for folder in ROOT_FOLDERS:
        print(f"  {folder}")

    confirmation = input(
        "\nType DELETE to confirm bucket cleanup: "
    )

    if confirmation != "DELETE":
        print("Cleanup cancelled.")
        return

    paginator = s3.get_paginator("list_objects_v2")

    deleted_count = 0

    for page in paginator.paginate(Bucket=S3_BUCKET):
        objects_to_delete = []

        for obj in page.get("Contents", []):
            key = obj["Key"]

            # Preserve root folder markers.
            if key in ROOT_FOLDERS:
                continue

            objects_to_delete.append({"Key": key})

        if objects_to_delete:
            response = s3.delete_objects(
                Bucket=S3_BUCKET,
                Delete={
                    "Objects": objects_to_delete,
                    "Quiet": True
                }
            )

            errors = response.get("Errors", [])

            if errors:
                for error in errors:
                    print(
                        f"Failed: {error['Key']} - "
                        f"{error['Message']}"
                    )

            deleted_count += (
                len(objects_to_delete) - len(errors)
            )

    print(f"\nCleanup completed. Deleted {deleted_count} objects.")
    print("Root folder markers were preserved.")


if __name__ == "__main__":
    clear_bucket()
