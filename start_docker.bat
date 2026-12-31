docker run -p 9000:8080 ^
-e S3_BUCKET=data-pipeline-2026-assignment ^
-e AWS_REGION=ap-south-1 ^
-e AWS_DEFAULT_REGION=ap-south-1 ^
-v "%USERPROFILE%\.aws:/root/.aws:ro" ^
data-pipeline-lambda:latest
