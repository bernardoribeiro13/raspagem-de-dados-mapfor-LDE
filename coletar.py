"""Raspagem de dados MapFor LDE - coleta da API do SimCAQ (Piauí).

Só usa a biblioteca padrão do Python. Feito para rodar no GitHub Actions.

    python coletar.py --listar           mostra os blocos
    python coletar.py --bloco 1          coleta um bloco (estado e municípios)
    python coletar.py --bloco 1 --refazer   coleta de novo o que já existe

Cada pedido é de UM ANO só: com vários anos juntos e a dimensão "city", a API
perde linhas em /teacher e /university_enrollment.

Códigos de saída: 0 = tudo certo; 1 = houve falhas; 3 = parou antes do fim
(tempo esgotado ou muitas falhas seguidas).
"""
import argparse
import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://simcaq.c3sl.ufpr.br/api/v1"
ESTADO, REGIAO, ANO_INICIAL = 22, 2, 2012
TENTATIVAS, TEMPO_LIMITE, PAUSA = 4, 90, 0.5
MAX_FALHAS_SEGUIDAS = 5

BASICA = {
    "adm_dependency": [1, 2, 3, 4],
    "location": [1, 2],
    "education_level_mod": list(range(1, 13)),
}
SUPERIOR = {
    "upper_adm_dependency": list(range(1, 8)),
    "upper_education_mod": [1, 2, 3],
    "academic_organization": [1, 2, 3, 4, 5],
}
CONTRATO = {"contract_type": ["null", 1, 2, 3, 4]}
LICENCIATURA = "academic_level:[2]"

# pasta, endpoint, dims, ano final, filtro fixo, filtros (aplicados um por vez)
BLOCOS = [
    ("Nível de formação docente", "/teacher", "initial_training", 2020, "", BASICA),
    ("Formação em licenciatura", "/teacher", "licentiate_degree", 2020, "", {**BASICA, **CONTRATO}),
    ("Formação em pós-graduação", "/teacher", "pos_training", 2020, "", BASICA),
    ("Adequação da formação docente por disciplina ministrada", "/disciplines", "discipline", 2020, "", BASICA),
    # /disciplines ignora os filtros do ensino superior, por isso eles ficam de fora
    ("Demanda de docências de professores com formação adequada", "/disciplines", "discipline", 2020, "", CONTRATO),
    ("Oferta de cursos de licenciatura", "/course_count/count_by_name", "academic_level", 2019, LICENCIATURA, SUPERIOR),
    ("Concluintes por ano em cursos de licenciatura", "/university_enrollment", "finish", 2019, LICENCIATURA, SUPERIOR),
    ("Matrículas em cursos de licenciatura", "/university_enrollment", "academic_level", 2019, LICENCIATURA, SUPERIOR),
    ("Matrículas em cursos de licenciatura - Ingresso", "/university_enrollment/enter_situation", "student_enter_situation", 2019, LICENCIATURA, SUPERIOR),
    ("Situação dos estudantes em cursos de licenciatura no ano", "/university_enrollment/enrollment_situation", "student_enter_situation", 2019, LICENCIATURA, SUPERIOR),
]
NIVEIS = ["estado", "municipios"]


def configurar_log():
    pasta = os.path.join(AQUI, "logs")
    os.makedirs(pasta, exist_ok=True)
    rodada = os.environ.get("COLETA_ID") or datetime.now().strftime("%Y%m%d_%H%M%S")
    completo = logging.FileHandler(os.path.join(pasta, f"log_completo_{rodada}.txt"), encoding="utf-8")
    erros = logging.FileHandler(os.path.join(pasta, f"log_erros_{rodada}.txt"), encoding="utf-8")
    erros.setLevel(logging.WARNING)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                        handlers=[completo, erros, logging.StreamHandler(sys.stdout)])


def ler_cidades():
    with open(os.path.join(AQUI, "municipios_piaui.json"), encoding="utf-8") as f:
        return {c["id"] for c in json.load(f)["result"]}


def montar_url(endpoint, dims, ano, filtros):
    partes = [f"min_year:[{ano}]", f"max_year:[{ano}]", f"region:[{REGIAO}]", f"state:[{ESTADO}]"]
    partes += [f for f in filtros if f]
    return f"{BASE_URL}{endpoint}?" + urllib.parse.urlencode({"dims": dims, "filter": ",".join(partes)})


def zerada(linha):
    """True se todos os valores numéricos da linha (fora códigos e ano) são zero ou vazios."""
    for chave, valor in linha.items():
        if chave == "year" or chave.endswith("_id") or valor is None:
            continue
        if isinstance(valor, str):
            try:
                valor = float(valor)
            except ValueError:
                continue  # texto, como nomes
        if isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor != 0:
            return False
    return True


def pedir(url, ano):
    """Faz o pedido, com novas tentativas, e devolve as linhas do ano pedido.

    A API às vezes manda junto linhas de outros anos, todas zeradas: essas são
    descartadas. Linha de outro ano com valor diferente de zero é erro.
    """
    for tentativa in range(1, TENTATIVAS + 1):
        try:
            with urllib.request.urlopen(url, timeout=TEMPO_LIMITE) as resposta:
                linhas = json.load(resposta)["result"]
            if not isinstance(linhas, list):
                raise ValueError("'result' não é uma lista")
            do_ano, descartadas = [], 0
            for linha in linhas:
                if linha.get("year", ano) == ano:
                    do_ano.append(linha)
                elif zerada(linha):
                    descartadas += 1
                else:
                    raise ValueError(f"pedi {ano} e veio {linha['year']} com valores: {str(linha)[:200]}")
            if descartadas:
                logging.info("Descartei %d linhas zeradas de outros anos | %s", descartadas, url)
            time.sleep(PAUSA)
            return do_ano
        except Exception as e:
            logging.warning("Tentativa %d de %d falhou | %s | %s: %s", tentativa, TENTATIVAS, url, type(e).__name__, e)
            if tentativa == TENTATIVAS:
                raise
            time.sleep(10 * tentativa)


def coletar_arquivo(bloco, nivel, extra, caminho, cidades):
    _, endpoint, dims, ano_final, fixo, _ = bloco
    if nivel == "municipios":
        dims += ",city"
    linhas, sem_municipio = [], []
    for ano in range(ANO_INICIAL, ano_final + 1):
        for linha in pedir(montar_url(endpoint, dims, ano, [extra, fixo]), ano):
            linha.setdefault("year", ano)
            if nivel == "municipios" and linha.get("city_id") is None:
                if not zerada(linha):  # linhas zeradas sem cidade não dizem nada
                    sem_municipio.append(linha)
            else:
                linhas.append(linha)

    saida = {"result": linhas}
    if sem_municipio:
        saida["sem_municipio"] = sem_municipio
        logging.warning("LINHAS SEM MUNICÍPIO (guardadas à parte) | %s | %d", caminho, len(sem_municipio))
    if nivel == "municipios":
        fora = {l["city_id"] for l in linhas} - cidades
        if fora:
            logging.warning("CIDADES FORA DA LISTA | %s | %s", caminho, sorted(fora))

    # grava em arquivo temporário para nunca deixar um JSON pela metade
    with open(caminho + ".tmp", "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(caminho + ".tmp", caminho)
    logging.info("%s | %s | %d linhas", "OK" if linhas else "OK, SEM DADOS", caminho, len(linhas))


def coletar_bloco(bloco, refazer):
    cidades = ler_cidades()
    prazo = float(os.environ.get("COLETA_PRAZO") or "inf")
    pasta, _, _, ano_final, _, filtros = bloco
    nomes = [("dados_gerais", "")] + [(f"{n}_{v}", f"{n}:[{v}]") for n, vs in filtros.items() for v in vs]
    feitos = pulados = 0
    falhas, seguidas = [], 0
    logging.info("Iniciando bloco: %s", pasta)
    for nivel in NIVEIS:
        destino = os.path.join("dados", pasta, f"range_{ANO_INICIAL}_{ano_final}", nivel)
        os.makedirs(os.path.join(AQUI, destino), exist_ok=True)
        for nome, extra in nomes:
            caminho = os.path.join(AQUI, destino, nome + ".json")
            if os.path.exists(caminho) and not refazer:
                pulados += 1
                continue
            if time.time() > prazo:
                logging.error("TEMPO ESGOTADO | parei em %s | rode de novo para continuar", caminho)
                return 3
            try:
                coletar_arquivo(bloco, nivel, extra, caminho, cidades)
                feitos, seguidas = feitos + 1, 0
            except Exception as e:
                falhas.append(os.path.join(destino, nome + ".json"))
                seguidas += 1
                logging.error("FALHA | %s | %s: %s", falhas[-1], type(e).__name__, e)
                if seguidas >= MAX_FALHAS_SEGUIDAS:
                    logging.error("PAREI: %d falhas seguidas, a API parece fora do ar", seguidas)
                    return 3
    logging.info("Fim do bloco: %s | novos: %d | já existiam: %d | falhas: %d", pasta, feitos, pulados, len(falhas))
    for f in falhas:
        logging.error("FICOU FALTANDO | %s", f)
    return 1 if falhas else 0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--bloco", type=int, choices=range(1, len(BLOCOS) + 1))
    p.add_argument("--refazer", action="store_true")
    p.add_argument("--listar", action="store_true")
    a = p.parse_args()
    if a.listar or not a.bloco:
        for i, b in enumerate(BLOCOS, 1):
            print(i, b[0])
        return 0
    configurar_log()
    return coletar_bloco(BLOCOS[a.bloco - 1], a.refazer)


if __name__ == "__main__":
    sys.exit(main())
