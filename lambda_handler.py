import logging

from src.ingestion import run_ingestion
from src.cleaning import run_cleaning
from src.modelling import run_modelling
from run_queries import run_queries


logger = logging.getLogger()
logger.setLevel(logging.INFO)


def lambda_handler(event, context):
    logger.info("Starting complete data pipeline")

    try:
        logger.info("Step 1: Ingestion")
        ingestion_result = run_ingestion()

        logger.info("Step 2: Cleaning")
        cleaning_result = run_cleaning()

        logger.info("Step 3: Modelling")
        modelling_result = run_modelling()

        logger.info("Step 4: SQL analysis")
        query_result = run_queries()

        logger.info("Pipeline completed successfully")

        return {
            "statusCode": 200,
            "body": {
                "status": "SUCCESS",
                "ingestion": ingestion_result,
                "cleaning": cleaning_result,
                "modelling": modelling_result,
                "queries": query_result,
            },
        }

    except Exception:
        logger.exception("Pipeline execution failed")
        raise
