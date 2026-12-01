"""Classification stage: OCR text -> document type with a TF-IDF + logistic regression model."""
import joblib

from . import config, db
from .stage import run_worker

model = joblib.load(config.MODEL_PATH)


def classify(document_id: int) -> str:
    document = db.get_document(document_id)
    probabilities = model.predict_proba([document["ocr_text"]])[0]
    best = probabilities.argmax()
    db.update_document(
        document_id,
        doc_type=str(model.classes_[best]),
        type_confidence=float(probabilities[best]),
    )
    return config.QUEUE_EXTRACT


if __name__ == "__main__":
    run_worker("classify", config.QUEUE_CLASSIFY, running_status="CLASSIFYING",
               done_status="CLASSIFIED", work=classify)
