#!/usr/bin/env python3
"""Sincroniza microdados do MDHC e detecta novos semestres publicados."""
import datetime
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager, nullcontext
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time
from urllib.parse import urljoin, urlsplit
import urllib.request
import zipfile

try:
    import requests
    from requests.adapters import HTTPAdapter
    from urllib3.util.retry import Retry
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False

CURRENT_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(CURRENT_SCRIPT_DIR))
from csv2parquet import convert_csv_to_parquet, validate_parquet_against_csv, detect_separator
from disque100_arquivos import parquet_valido, sha256, validar_inicio_csv

PROJECT_ROOT = CURRENT_SCRIPT_DIR.parent
DEFAULT_CATALOG_PATH = PROJECT_ROOT / 'data/disque100_catalogo.json'
PORTAL = 'https://www.gov.br/mdh/pt-br/acesso-a-informacao/dados-abertos/disque100'
BROWSER_HEADERS = {'User-Agent': 'Mozilla/5.0', 'Accept': '*/*'}


def log_print(msg):
    print(msg)


def create_resilient_session():
    if not HAS_REQUESTS:
        return nullcontext(None)
    session = requests.Session()
    session.headers.update(BROWSER_HEADERS)
    session.mount('https://', HTTPAdapter(max_retries=Retry(total=2, backoff_factor=1,
                  status_forcelist=[500, 502, 503, 504])))
    return session


@contextmanager
def resposta(session, url):
    if HAS_REQUESTS:
        with session.get(url, stream=True, timeout=(8, 60), allow_redirects=True) as r:
            r.raise_for_status()
            yield r, r.iter_content(256 * 1024)
    else:
        with urllib.request.urlopen(urllib.request.Request(url, headers=BROWSER_HEADERS), timeout=60) as r:
            yield r, iter(lambda: r.read(256 * 1024), b'')


def load_catalog(catalog_path):
    # Não inventar URLs nem substituir catálogo corrompido por dados presumidos.
    with Path(catalog_path).open(encoding='utf-8') as arquivo:
        catalog = json.load(arquivo)
    nomes = [item['name'] for item in catalog]
    if len(nomes) != len(set(nomes)):
        raise ValueError('Catálogo contém nomes duplicados')
    for item in catalog:
        if Path(item['name']).name != item['name'] or '/' in item['name'] or '\\' in item['name']:
            raise ValueError('Nome de dataset inválido')
    return catalog


def save_catalog(catalog_path, catalog):
    path = Path(catalog_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         suffix='.tmp', delete=False) as arquivo:
            temp = Path(arquivo.name)
            json.dump(catalog, arquivo, ensure_ascii=False, indent=2)
            arquivo.write('\n')
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def resolve_default_raw_dir():
    pasta = PROJECT_ROOT / 'data/raw/disque100'
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def migrate_legacy_raw_files(dest_dir):
    parent = dest_dir.parent
    if parent.name != 'raw':
        return 0
    pares = [(p, dest_dir / p.name) for p in parent.glob('disque100-*.parquet')]
    # Verificar todos os conflitos antes de mover/apagar qualquer arquivo.
    for origem, destino in pares:
        if not parquet_valido(origem):
            raise ValueError(f'Origem inválida preservada: {origem}')
        if destino.exists() and (not parquet_valido(destino) or sha256(origem) != sha256(destino)):
            raise ValueError(f'Conflito de migração; ambas as cópias preservadas: {origem}, {destino}')
    for origem, destino in pares:
        if destino.exists():
            origem.unlink()  # Somente cópias válidas e byte a byte idênticas.
        else:
            origem.replace(destino)
    return len(pares)


def cleanup_converted_csvs(dest_dir, keep_csv=False):
    if keep_csv:
        return 0
    count = 0
    for csv in dest_dir.glob('*.csv'):
        parquet = csv.with_suffix('.parquet')
        if parquet_valido(parquet) and validate_parquet_against_csv(csv, parquet, detect_separator(str(csv))):
            csv.unlink()
            count += 1
    return count


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.extend(v for k, v in attrs if k == 'href' and v)


def periodo_publicado(url):
    slug = urlsplit(url).path.rstrip('/').split('/')[-1].removesuffix('.csv')
    m = re.fullmatch(r'(?:disque100-)?(primeiro|segundo|terceiro|quarto)-(semestre|trimestre)-(?:de-)?(20\d\d)', slug)
    if not m:
        return None
    ordinal, unidade, ano = m.groups()
    numero = {'primeiro': 1, 'segundo': 2, 'terceiro': 3, 'quarto': 4}[ordinal]
    if unidade == 'semestre' and numero > 2:
        return None
    return {'name': f'disque100-{ordinal}-{unidade}-{ano}', 'url': url,
            'type': 'semestral' if unidade == 'semestre' else 'trimestral',
            'year': int(ano), unidade: numero}


def confirmar_csv_remoto(session, url):
    # GET limitado: HEAD do gov.br pode retornar 403 mesmo para CSV disponível.
    with resposta(session, url) as (r, chunks):
        inicio = next(chunks, b'')
        if 'text/html' in r.headers.get('Content-Type', '').lower():
            raise ValueError('Página HTML em vez de CSV')
        validar_inicio_csv(inicio)


def discover_new_periods(session, known_names, max_future_year=None):
    # A descoberta de semestres é independente do recorte utilizado pela análise.
    with resposta(session, PORTAL) as (_, chunks):
        html = b''.join(chunks).decode('utf-8')
    parser = Links()
    parser.feed(html)
    encontrados = {}
    for href in parser.hrefs:
        url = urljoin(PORTAL, href).split('#')[0]
        if urlsplit(url).hostname not in (urlsplit(PORTAL).hostname, 'dadosabertos.mdh.gov.br'):
            continue
        item = periodo_publicado(url)
        if item and item['type'] == 'semestral' and item['name'] not in known_names and item['name'] not in encontrados:
            confirmar_csv_remoto(session, url)
            encontrados[item['name']] = item
    limite = max(datetime.date.today().year + 1, max_future_year or 2027)
    for ano in range(2026, limite + 1):
        for ordinal, numero in [('primeiro', 1), ('segundo', 2)]:
            name = f'disque100-{ordinal}-semestre-{ano}'
            if name in known_names or name in encontrados:
                continue
            # Mantém a sondagem futura, confirmando conteúdo CSV em vez de apenas HTTP 200.
            for slug in (name, f'{ordinal}-semestre-de-{ano}'):
                url = PORTAL.rstrip('/') + '/' + slug
                try:
                    confirmar_csv_remoto(session, url)
                except Exception:
                    continue
                encontrados[name] = {'name': name, 'url': url, 'type': 'semestral',
                                     'year': ano, 'semestre': numero}
                break
    return sorted(encontrados.values(), key=lambda x: x['name'])


def download_file_resilient(session, url, target_path, progress=None, task_id=None, max_retries=2):
    temp = target_path.with_suffix(target_path.suffix + '.part')
    extraido = target_path.with_suffix(target_path.suffix + '.extract.part')
    for attempt in range(max_retries):
        try:
            with resposta(session, url) as (_, chunks), temp.open('wb') as arquivo:
                for chunk in chunks:
                    arquivo.write(chunk)
            if zipfile.is_zipfile(temp):
                with zipfile.ZipFile(temp) as arquivo:
                    membros = [m for m in arquivo.namelist() if m.lower().endswith('.csv')]
                    if len(membros) != 1:
                        raise ValueError('ZIP deve conter exatamente um CSV')
                    with arquivo.open(membros[0]) as entrada, extraido.open('wb') as saida:
                        shutil.copyfileobj(entrada, saida)
                # O ZIP precisa estar fechado antes de unlink no Windows.
                temp.unlink()
                extraido.replace(temp)
            with temp.open('rb') as arquivo:
                validar_inicio_csv(arquivo.read(64 * 1024))
            temp.replace(target_path)
            return True
        except Exception as erro:
            temp.unlink(missing_ok=True)
            extraido.unlink(missing_ok=True)
            if attempt + 1 == max_retries:
                log_print(f'Falha no download de {url}: {erro}')
                return False
            time.sleep(0.5)
    return False


def process_single_dataset(item, dest_dir, progress=None, task_id=None, delete_csv_after=True):
    name = item['name']
    csv = dest_dir / f'{name}.csv'
    parquet = dest_dir / f'{name}.parquet'
    temp = dest_dir / f'{name}.parquet.part'
    if parquet_valido(parquet):
        return name, 'JA_EXISTE'
    try:
        with create_resilient_session() as session:
            if not csv.exists() and not download_file_resilient(session, item['url'], csv):
                return name, 'ERRO_DOWNLOAD'
        with csv.open('rb') as arquivo:
            validar_inicio_csv(arquivo.read(64 * 1024))
        convert_csv_to_parquet(str(csv), str(temp), validate=True)
        if not parquet_valido(temp):
            raise ValueError('Parquet vazio ou incompatível')
        temp.replace(parquet)
        if delete_csv_after:
            csv.unlink()
        return name, 'SUCESSO'
    except Exception as erro:
        return name, f'ERRO_CONVERSAO: {erro}'
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-w', '--workers', type=int, default=3)
    parser.add_argument('--keep-csv', action='store_true')
    parser.add_argument('-dir', '--directory')
    parser.add_argument('-cat', '--catalog', default=str(DEFAULT_CATALOG_PATH))
    parser.add_argument('--no-discover', action='store_true')
    args = parser.parse_args()
    if args.workers < 1:
        parser.error('--workers deve ser positivo')
    dest = Path(args.directory).resolve() if args.directory else resolve_default_raw_dir()
    dest.mkdir(parents=True, exist_ok=True)
    catalog_path = Path(args.catalog)
    catalog = load_catalog(catalog_path)
    migrate_legacy_raw_files(dest)
    cleanup_converted_csvs(dest, keep_csv=args.keep_csv)
    new = []
    if not args.no_discover:
        with create_resilient_session() as session:
            new = discover_new_periods(session, {x['name'] for x in catalog})
    new = [x for x in new if x['type'] == 'semestral']
    results = {}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(process_single_dataset, item, dest,
                   delete_csv_after=not args.keep_csv): item for item in catalog + new}
        for future in as_completed(futures):
            item = futures[future]
            try:
                _, status = future.result()
            except Exception as erro:
                status = f'ERRO: {erro}'
            results[item['name']] = status
            log_print(f'{item["name"]}: {status}')
    # Novos períodos só entram no catálogo após conversão e validação completas.
    confirmados = [x for x in new if results[x['name']] in ('SUCESSO', 'JA_EXISTE')]
    if confirmados:
        save_catalog(catalog_path, confirmados + catalog)
    erros = [name for name, status in results.items() if status not in ('SUCESSO', 'JA_EXISTE')]
    if erros:
        raise RuntimeError(f'Sincronização incompleta: {erros}')
    log_print('Sincronização dos períodos semestrais/anuais concluída.')


if __name__ == '__main__':
    try:
        main()
    except (Exception, KeyboardInterrupt) as erro:
        log_print(f'Sincronização interrompida: {erro}')
        sys.exit(1)
