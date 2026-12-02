"""Localização e validação dos arquivos de entrada do Disque 100."""
from pathlib import Path
import csv
import hashlib
import re

from colunas_disque100 import ResolvedorColunas


def dentro_recorte(nome):
    """Recorte escolhido: arquivos anuais 2011–2019 e semestres até 2026/1."""
    nome = Path(nome).stem
    anual = re.fullmatch(r'disque100-(20\d\d)', nome)
    if anual:
        return 2011 <= int(anual[1]) <= 2019
    semestral = re.fullmatch(r'disque100-(primeiro|segundo)-semestre-(20\d\d)', nome)
    if semestral:
        return (2020, 1) <= (int(semestral[2]), 1 if semestral[1] == 'primeiro' else 2) <= (2026, 1)
    return False


def listar_microdados(raiz: Path):
    """Prefere a pasta canônica; mantém compatibilidade com entradas antigas."""
    raiz = Path(raiz)
    for pasta in (raiz / 'data/raw/disque100', raiz / 'data/raw', raiz):
        arquivos = sorted(pasta.glob('disque100-*.parquet'))
        if arquivos:
            selecionados = [p for p in arquivos if dentro_recorte(p.name)]
            if not selecionados:
                raise FileNotFoundError('Nenhum microdado dentro do recorte da análise (2011 a 2026/1)')
            return selecionados
    raise FileNotFoundError(f'Nenhum microdado do Disque 100 em {raiz}')


def validar_colunas(colunas):
    resolvedor = ResolvedorColunas(colunas)
    ausentes = [c for c in ('uf', 'municipio', 'violacao', 'data_cadastro')
                if resolvedor.coluna(c) is None]
    if ausentes:
        raise ValueError(f'Esquema incompatível com Disque 100; campos ausentes: {ausentes}')


def validar_inicio_csv(conteudo: bytes):
    try:
        texto = conteudo.decode('utf-8-sig').lstrip()
    except UnicodeDecodeError:
        texto = conteudo.decode('latin-1').lstrip()
    if not texto or texto.startswith(('<', '{', '[')):
        raise ValueError('Resposta vazia, HTML ou JSON em vez de microdados CSV')
    primeira = texto.splitlines()[0]
    validar_colunas(next(csv.reader([primeira], delimiter=';')))


def parquet_valido(caminho: Path):
    try:
        import pyarrow.parquet as pq
        with pq.ParquetFile(caminho) as arquivo:
            validar_colunas(arquivo.schema_arrow.names)
            if arquivo.metadata.num_rows == 0:
                return False
            # Lê um grupo: o footer sozinho não detecta páginas truncadas.
            arquivo.read_row_group(0, columns=[arquivo.schema_arrow.names[0]])
        return True
    except Exception:
        return False


def sha256(caminho: Path):
    with Path(caminho).open('rb') as arquivo:
        return hashlib.file_digest(arquivo, 'sha256').digest()
