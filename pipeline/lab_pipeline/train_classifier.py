"""Trains the document-type classifier on synthetic OCR-like texts and saves it with joblib.

The training set is generated here (fictional names and numbers, with OCR-style noise),
so the accuracy printed at the end measures the model on synthetic data only.
"""
import random
import sys
from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import cross_val_score
from sklearn.pipeline import make_pipeline

FIRST_NAMES = ["Ana", "Bruno", "Carla", "Diego", "Elisa", "Fábio", "Gabriela", "Heitor", "Isabela", "João",
               "Karina", "Lucas", "Mariana", "Nicolas", "Olívia", "Paulo", "Renata", "Samuel", "Tatiana", "Vitor"]
LAST_NAMES = ["Silva", "Souza", "Oliveira", "Santos", "Lima", "Ferreira", "Costa", "Rodrigues", "Almeida",
              "Barbosa", "Cavalcanti", "Monteiro", "Araújo", "Pereira", "Nascimento"]
CITIES = ["Recife", "Olinda", "Jaboatão dos Guararapes", "Caruaru", "Petrolina", "Paulista", "Garanhuns"]
STREETS = ["Rua da Aurora", "Av. Boa Viagem", "Rua do Sol", "Av. Caxangá", "Rua Real da Torre",
           "Av. Conde da Boa Vista", "Rua das Flores", "Estrada do Arraial"]
COMPANIES = ["Companhia Energética", "Companhia de Saneamento", "Telecom Nordeste", "Gás Natural PE"]
COURSES = ["Ciência da Computação", "Direito", "Medicina", "Engenharia Civil", "Psicologia", "Administração"]
SCHOOLS = ["Universidade Católica", "Faculdade de Tecnologia", "Instituto Federal", "Escola Estadual Joaquim Nabuco"]
SERVICES = ["prestação de serviços de manutenção", "locação de imóvel residencial",
            "desenvolvimento de software", "consultoria em tecnologia", "fornecimento de material de escritório"]


def person(rng):
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} {rng.choice(LAST_NAMES)}".upper()


def digits(rng, n):
    return "".join(str(rng.randint(0, 9)) for _ in range(n))


def cpf(rng):
    d = digits(rng, 11)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"


def cnpj(rng):
    d = digits(rng, 14)
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def date(rng):
    return f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(1960, 2025)}"


def money(rng):
    return f"R$ {rng.randint(10, 99999):,}.{rng.randint(0, 99):02d}".replace(",", "X").replace(".", ",").replace("X", ".")


def identity(rng):
    return (f"REPÚBLICA FEDERATIVA DO BRASIL\nSECRETARIA DE DEFESA SOCIAL\nCARTEIRA DE IDENTIDADE\n"
            f"REGISTRO GERAL {digits(rng, 7)} DATA DE EXPEDIÇÃO {date(rng)}\nNOME {person(rng)}\n"
            f"FILIAÇÃO {person(rng)}\n{person(rng)}\nNATURALIDADE {rng.choice(CITIES).upper()}-PE\n"
            f"DATA DE NASCIMENTO {date(rng)}\nCPF {cpf(rng)}\nÓRGÃO EMISSOR SDS/PE\nASSINATURA DO TITULAR")


def residence(rng):
    return (f"{rng.choice(COMPANIES).upper()}\nCONTA DE CONSUMO - SEGUNDA VIA\nCLIENTE {person(rng)}\n"
            f"ENDEREÇO DE ENTREGA {rng.choice(STREETS)}, {rng.randint(1, 3000)} - {rng.choice(CITIES)}/PE\n"
            f"CEP {digits(rng, 5)}-{digits(rng, 3)}\nREFERÊNCIA {rng.randint(1, 12):02d}/2026 VENCIMENTO {date(rng)}\n"
            f"CONSUMO {rng.randint(50, 900)} kWh TOTAL A PAGAR {money(rng)}\nDATA DE EMISSÃO {date(rng)}")


def transcript(rng):
    lines = "\n".join(f"{rng.choice(['Cálculo', 'Algoritmos', 'Física', 'Estatística', 'Redes', 'Ética'])} "
                      f"{rng.randint(40, 100) / 10:.1f} APROVADO" for _ in range(rng.randint(3, 7)))
    return (f"{rng.choice(SCHOOLS).upper()}\nHISTÓRICO ESCOLAR\nALUNO(A) {person(rng)}\n"
            f"CURSO {rng.choice(COURSES)} MATRÍCULA {digits(rng, 9)}\nDISCIPLINA NOTA SITUAÇÃO\n{lines}\n"
            f"COEFICIENTE DE RENDIMENTO {rng.randint(50, 100) / 10:.2f}\nANO DE CONCLUSÃO {rng.randint(2000, 2026)}\n"
            f"SECRETARIA ACADÊMICA")


def invoice(rng):
    return (f"NOTA FISCAL DE SERVIÇOS ELETRÔNICA - NFS-e\nNÚMERO {digits(rng, 6)} DATA DE EMISSÃO {date(rng)}\n"
            f"PRESTADOR {person(rng)} LTDA CNPJ {cnpj(rng)}\nTOMADOR {person(rng)} CPF {cpf(rng)}\n"
            f"DISCRIMINAÇÃO DOS SERVIÇOS {rng.choice(SERVICES)}\nVALOR DOS SERVIÇOS {money(rng)}\n"
            f"ISS RETIDO NÃO VALOR TOTAL DA NOTA {money(rng)}\nCÓDIGO DE VERIFICAÇÃO {digits(rng, 8)}")


def contract(rng):
    return (f"CONTRATO DE {rng.choice(SERVICES).upper()}\nCONTRATANTE: {person(rng)}, CPF {cpf(rng)}\n"
            f"CONTRATADA: {person(rng)} SERVIÇOS LTDA, CNPJ {cnpj(rng)}\nCLÁUSULA PRIMEIRA - DO OBJETO\n"
            f"O presente contrato tem por objeto a {rng.choice(SERVICES)}.\nCLÁUSULA SEGUNDA - DO VALOR\n"
            f"O valor total é de {money(rng)}, pago em {rng.randint(1, 12)} parcelas.\n"
            f"CLÁUSULA TERCEIRA - DO FORO\n{rng.choice(CITIES)}, {date(rng)}.\nASSINATURA DAS PARTES E TESTEMUNHAS")


GENERATORS = {
    "identidade": identity,
    "comprovante_residencia": residence,
    "historico_escolar": transcript,
    "nota_fiscal": invoice,
    "contrato": contract,
}
OCR_CONFUSIONS = {"o": "0", "l": "1", "e": "c", "a": "à", "i": "í", "S": "5", "B": "8"}


def add_ocr_noise(text: str, rng: random.Random, rate: float) -> str:
    noisy = []
    for char in text:
        roll = rng.random()
        if roll < rate / 3:
            continue
        if roll < rate and char in OCR_CONFUSIONS:
            noisy.append(OCR_CONFUSIONS[char])
        else:
            noisy.append(char)
    lines = "".join(noisy).split("\n")
    if rng.random() < 0.2:
        rng.shuffle(lines)
    return "\n".join(lines)


def build_dataset(samples_per_class: int, seed: int = 42):
    rng = random.Random(seed)
    texts, labels = [], []
    for label, generate in GENERATORS.items():
        for _ in range(samples_per_class):
            texts.append(add_ocr_noise(generate(rng), rng, rate=rng.uniform(0.0, 0.12)))
            labels.append(label)
    return texts, labels


def main(output: Path) -> None:
    texts, labels = build_dataset(samples_per_class=300)
    model = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, min_df=2),
        LogisticRegression(max_iter=2000),
    )
    scores = cross_val_score(model, texts, labels, cv=5)
    print(f"accuracy (5-fold, synthetic data): {scores.mean():.3f} ± {scores.std():.3f}")
    model.fit(texts, labels)
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, output)
    print(f"model saved to {output}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "model/classifier.joblib"))
