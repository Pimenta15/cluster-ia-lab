"""Extraction stage: OCR text + document type -> structured fields with a local LLM (llama.cpp)."""
import json
import logging
import time

import httpx

from . import config, db
from .stage import run_worker

FIELDS_BY_TYPE = {
    "identidade": ["nome", "numero_rg", "cpf", "data_nascimento", "nome_mae", "orgao_emissor"],
    "comprovante_residencia": ["nome", "endereco", "cidade", "cep", "data_emissao", "empresa"],
    "historico_escolar": ["nome", "instituicao", "curso", "ano_conclusao", "media_geral"],
    "nota_fiscal": ["emitente", "cnpj_emitente", "destinatario", "data_emissao", "valor_total"],
    "contrato": ["contratante", "contratado", "objeto", "valor", "data_assinatura"],
}
FIELD_HINTS = {
    "nome": "nome da pessoa titular (pode aparecer como NOME, CLIENTE, ALUNO ou ALUNA)",
    "numero_rg": "número do REGISTRO GERAL (RG)",
    "nome_mae": "nome da mãe (segunda linha da FILIAÇÃO)",
    "orgao_emissor": "órgão emissor, por exemplo SDS/PE",
    "media_geral": "média geral ou coeficiente de rendimento",
    "emitente": "quem emitiu a nota (PRESTADOR)",
    "destinatario": "quem recebeu o serviço (TOMADOR)",
    "contratante": "parte contratante (pode ser o LOCADOR)",
    "contratado": "parte contratada (pode ser o LOCATÁRIO)",
}
MAX_TEXT_CHARS = 3000
LLM_ATTEMPTS = 12
LLM_RETRY_SECONDS = 10

log = logging.getLogger(__name__)

PROMPT = """Você extrai dados de documentos brasileiros lidos por OCR (o texto pode ter erros).
Tipo do documento: {doc_type}
Devolva um JSON com exatamente estes campos:
{fields}
Copie os valores letra por letra como aparecem no texto. Use "" quando o campo não estiver no texto. Não invente.

Texto do documento:
\"\"\"
{text}
\"\"\""""


def extract_fields(document_id: int) -> None:
    document = db.get_document(document_id)
    fields = FIELDS_BY_TYPE[document["doc_type"]]
    schema = {
        "type": "object",
        "properties": {field: {"type": "string"} for field in fields},
        "required": fields,
        "additionalProperties": False,
    }
    field_list = "\n".join(
        f"- {field}" + (f": {FIELD_HINTS[field]}" if field in FIELD_HINTS else "") for field in fields
    )
    prompt = PROMPT.format(
        doc_type=document["doc_type"], fields=field_list,
        text=document["ocr_text"][:MAX_TEXT_CHARS],
    )
    request = {
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 400,
        "response_format": {"type": "json_schema", "json_schema": {"name": "campos", "schema": schema}},
    }
    values = json.loads(ask_llm(request))
    db.update_document(document_id, fields=values)
    return None


def ask_llm(request: dict) -> str:
    """Retries while the LLM server is starting (503) or unreachable, e.g. after a restart."""
    for attempt in range(1, LLM_ATTEMPTS + 1):
        try:
            response = httpx.post(f"{config.LLM_URL}/v1/chat/completions", json=request, timeout=900)
            if response.status_code != 503:
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"]
            reason = "503 (model loading)"
        except httpx.TransportError as exc:
            reason = f"unreachable ({exc.__class__.__name__})"
        if attempt == LLM_ATTEMPTS:
            raise RuntimeError(f"LLM unavailable after {LLM_ATTEMPTS} attempts: {reason}")
        log.warning("LLM %s, attempt %d/%d, retrying in %ds", reason, attempt, LLM_ATTEMPTS, LLM_RETRY_SECONDS)
        time.sleep(LLM_RETRY_SECONDS)


if __name__ == "__main__":
    run_worker("extract", config.QUEUE_EXTRACT, running_status="EXTRACTING",
               done_status="DONE", work=extract_fields)
