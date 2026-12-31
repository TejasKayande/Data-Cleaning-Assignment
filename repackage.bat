docker build --platform linux/amd64 --provenance=false --sbom=false -t data-pipeline-lambda:v3 .

docker tag data-pipeline-lambda:v3 679835925285.dkr.ecr.ap-south-1.amazonaws.com/data-pipeline-lambda:v3

docker push 679835925285.dkr.ecr.ap-south-1.amazonaws.com/data-pipeline-lambda:v3
