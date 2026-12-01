"""Renders the demo documents (fictional people and companies) as PNG and PDF scans.

These texts are written by hand and are not produced by the training generator.
"""
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

EXAMPLES = {
    "rg_maria_eduarda.png": [
        ("b", "REPÚBLICA FEDERATIVA DO BRASIL"),
        ("b", "ESTADO DE PERNAMBUCO - CARTEIRA DE IDENTIDADE"),
        ("", "REGISTRO GERAL: 8.123.456    DATA DE EXPEDIÇÃO: 14/03/2019"),
        ("", "NOME: MARIA EDUARDA CAVALCANTI DE MELO"),
        ("", "FILIAÇÃO: JOSÉ ROBERTO DE MELO"),
        ("", "          LUCIANA CAVALCANTI DE MELO"),
        ("", "NATURALIDADE: RECIFE-PE    DATA DE NASCIMENTO: 22/08/2001"),
        ("", "CPF: 123.456.789-09    ÓRGÃO EMISSOR: SDS/PE"),
    ],
    "conta_luz_rafael.png": [
        ("b", "ENERGIA NORDESTE S.A. - SEGUNDA VIA DE CONTA"),
        ("", "CLIENTE: RAFAEL AUGUSTO PEREIRA LINS"),
        ("", "ENDEREÇO: RUA DO HOSPÍCIO, 371, APTO 502 - BOA VISTA"),
        ("", "CIDADE: RECIFE/PE    CEP: 50050-050"),
        ("", "REFERÊNCIA: 10/2026    VENCIMENTO: 18/11/2026"),
        ("", "CONSUMO: 214 kWh    TOTAL A PAGAR: R$ 187,43"),
        ("", "DATA DE EMISSÃO: 03/11/2026"),
    ],
    "historico_julia.pdf": [
        ("b", "FACULDADE DE TECNOLOGIA DO RECIFE"),
        ("b", "HISTÓRICO ESCOLAR"),
        ("", "ALUNA: JÚLIA FERNANDES DE ARAÚJO    MATRÍCULA: 202010345"),
        ("", "CURSO: SISTEMAS DE INFORMAÇÃO"),
        ("", "DISCIPLINA                NOTA   SITUAÇÃO"),
        ("", "Banco de Dados             8,7   APROVADA"),
        ("", "Engenharia de Software     9,1   APROVADA"),
        ("", "Inteligência Artificial    9,4   APROVADA"),
        ("", "MÉDIA GERAL: 8,95    ANO DE CONCLUSÃO: 2024"),
    ],
    "nfse_lab_digital.png": [
        ("b", "NOTA FISCAL DE SERVIÇOS ELETRÔNICA - NFS-e"),
        ("", "NÚMERO: 004512    DATA DE EMISSÃO: 21/10/2026"),
        ("", "PRESTADOR: LAB DIGITAL SOLUÇÕES LTDA    CNPJ: 12.345.678/0001-90"),
        ("", "TOMADOR: CLÍNICA BOA SAÚDE LTDA"),
        ("", "SERVIÇO: Desenvolvimento de sistema de agendamento"),
        ("", "VALOR DOS SERVIÇOS: R$ 8.500,00    ISS: R$ 425,00"),
        ("", "VALOR TOTAL DA NOTA: R$ 8.500,00"),
    ],
    "contrato_aluguel.pdf": [
        ("b", "CONTRATO DE LOCAÇÃO DE IMÓVEL RESIDENCIAL"),
        ("", "LOCADOR (CONTRATANTE): ANTÔNIO CARLOS BEZERRA"),
        ("", "LOCATÁRIO (CONTRATADO): PEDRO HENRIQUE SALES"),
        ("", "CLÁUSULA 1 - OBJETO: locação do apartamento na Rua da Hora, 85, Espinheiro."),
        ("", "CLÁUSULA 2 - VALOR: R$ 2.300,00 mensais, com vencimento todo dia 10."),
        ("", "CLÁUSULA 3 - PRAZO: 30 meses a partir da assinatura."),
        ("", "Recife, 05 de setembro de 2026."),
        ("", "ASSINATURAS: _________________   _________________"),
    ],
}


def render(lines, rng: random.Random) -> Image.Image:
    regular = ImageFont.truetype(FONT, 30)
    bold = ImageFont.truetype(FONT_BOLD, 32)
    page = Image.new("L", (1700, 160 + 70 * len(lines)), color=250)
    draw = ImageDraw.Draw(page)
    y = 80
    for style, text in lines:
        draw.text((90, y), text, fill=25, font=bold if style == "b" else regular)
        y += 70
    page = page.rotate(rng.uniform(-1.2, 1.2), expand=False, fillcolor=250)
    return page.filter(ImageFilter.GaussianBlur(radius=0.6))


def main(output_dir: Path) -> None:
    rng = random.Random(7)
    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, lines in EXAMPLES.items():
        image = render(lines, rng)
        target = output_dir / filename
        if target.suffix == ".pdf":
            image.convert("RGB").save(target, "PDF", resolution=200)
        else:
            image.save(target)
        print(f"wrote {target}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "examples"))
