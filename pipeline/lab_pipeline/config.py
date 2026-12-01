import os
import socket

DB_DSN = os.environ.get("DB_DSN", "postgresql://pipeline@db/documentos")
AMQP_URL = os.environ.get("AMQP_URL", "amqp://pipeline@fila:5672/%2F")
LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8080")
MODEL_PATH = os.environ.get("MODEL_PATH", "/opt/lab-pipeline/model/classifier.joblib")
EXAMPLES_DIR = os.environ.get("EXAMPLES_DIR", "/opt/lab-pipeline/examples")
METRICS_PORT = int(os.environ.get("METRICS_PORT", "8001"))
NODE_NAME = os.environ.get("NODE_NAME", "?")
HOST_NAME = socket.gethostname()

QUEUE_OCR = "ocr"
QUEUE_CLASSIFY = "classify"
QUEUE_EXTRACT = "extract"
ALL_QUEUES = (QUEUE_OCR, QUEUE_CLASSIFY, QUEUE_EXTRACT)
