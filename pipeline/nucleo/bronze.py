"""Camada BRONZE: guarda a resposta da fonte exatamente como veio.

Cada coleta vira um arquivo imutável:

    data/bronze/<fonte>/<recurso>/<AAAAMMDDTHHMMSSffffffZ>_<sha12>.<ext>
    data/bronze/<fonte>/<recurso>/<AAAAMMDDTHHMMSSffffffZ>_<sha12>.meta.json

O `.meta.json` guarda a linhagem (URL, parâmetros, status, data de referência
da fonte). Se o conteúdo for idêntico ao da última versão (mesmo SHA-256), nada
é gravado de novo: a coleta é idempotente e o resto do pipeline sabe que não
precisa reprocessar.

Algumas fontes carimbam cada resposta (o Overpass manda `osm3s.timestamp_osm_base`),
então duas respostas com o mesmo dado nunca têm bytes iguais. Para essas, o
coletor passa `hash_de`: os bytes da parte estável. O arquivo guardado continua
sendo a resposta inteira; só a comparação ignora o carimbo.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pipeline.nucleo.config import carregar

VERSOES_MANTIDAS = 5


def sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def sha256_texto(caminho: Path) -> str:
    """Hash de um arquivo de texto (código, TOML) que ignora o fim de linha.

    Assim o checkout no Windows (CRLF) e no Linux (LF) dão o mesmo hash e não
    disparam reprocessamento à toa.
    """
    return sha256(caminho.read_bytes().replace(b"\r\n", b"\n"))


def sha256_arquivo(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class VersaoBronze:
    fonte: str
    recurso: str
    caminho: Path
    sha256: str
    bytes: int
    coletado_em: datetime      # quando este conteúdo chegou pela primeira vez (= última mudança)
    metadados: Dict[str, Any]
    nova: bool = True          # False quando o conteúdo repetiu a versão anterior
    verificado_em: Optional[datetime] = None   # última vez que a fonte foi consultada

    @property
    def ultima_verificacao(self) -> datetime:
        return max(self.coletado_em, self.verificado_em or self.coletado_em)

    @property
    def idade_horas(self) -> float:
        """Horas desde a última consulta à fonte (é por ela que a periodicidade vence)."""
        return (agora_utc() - self.ultima_verificacao).total_seconds() / 3600.0

    def ler_bytes(self) -> bytes:
        return self.caminho.read_bytes()

    def ler_json(self) -> Any:
        with open(self.caminho, "r", encoding="utf-8") as f:
            return json.load(f)

    def resumo(self) -> Dict[str, Any]:
        d = asdict(self)
        d["caminho"] = str(self.caminho.relative_to(carregar().caminhos.raiz))
        d["coletado_em"] = self.coletado_em.isoformat()
        d["verificado_em"] = self.ultima_verificacao.isoformat()
        d["idade_horas"] = round(self.idade_horas, 2)
        return d


def _pasta(fonte: str, recurso: str) -> Path:
    pasta = carregar().caminhos.bronze / fonte / recurso
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _ler_versao(fonte: str, recurso: str, meta_path: Path) -> VersaoBronze:
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    return VersaoBronze(
        fonte=fonte,
        recurso=recurso,
        caminho=meta_path.parent / meta["arquivo"],
        sha256=meta["sha256"],
        bytes=meta["bytes"],
        coletado_em=datetime.fromisoformat(meta["coletado_em"]),
        metadados=meta.get("origem", {}),
        nova=False,
        verificado_em=datetime.fromisoformat(meta["verificado_em"]) if meta.get("verificado_em") else None,
    )


def versoes(fonte: str, recurso: str) -> List[VersaoBronze]:
    """Todas as versões guardadas, da mais antiga para a mais recente."""
    pasta = _pasta(fonte, recurso)
    vs = [_ler_versao(fonte, recurso, p) for p in pasta.glob("*.meta.json")]
    return sorted(vs, key=lambda v: v.coletado_em)


def ultima(fonte: str, recurso: str) -> Optional[VersaoBronze]:
    vs = versoes(fonte, recurso)
    return vs[-1] if vs else None


def gravar(
    fonte: str,
    recurso: str,
    conteudo: bytes,
    extensao: str,
    origem: Optional[Dict[str, Any]] = None,
    hash_de: Optional[bytes] = None,
) -> VersaoBronze:
    """Grava uma nova versão, ou devolve a anterior se o conteúdo não mudou.

    `hash_de`: bytes usados para identificar o conteúdo, quando a resposta crua
    traz partes voláteis (carimbo de hora). Padrão: a própria resposta.
    """
    digest = sha256(conteudo if hash_de is None else hash_de)
    anterior = ultima(fonte, recurso)
    if anterior is not None and anterior.sha256 == digest and anterior.caminho.exists():
        # conteúdo igual: não grava de novo, mas anota que a fonte foi consultada agora,
        # senão a periodicidade venceria para sempre e a fonte seria baixada toda execução
        meta_path = anterior.caminho.parent / (anterior.caminho.name.rsplit(".", 1)[0] + ".meta.json")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        anterior.verificado_em = agora_utc()
        meta["verificado_em"] = anterior.verificado_em.isoformat()
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
        return anterior

    momento = agora_utc()
    base = f"{momento.strftime('%Y%m%dT%H%M%S%fZ')}_{digest[:12]}"
    pasta = _pasta(fonte, recurso)
    arquivo = pasta / f"{base}.{extensao.lstrip('.')}"
    temporario = arquivo.with_suffix(arquivo.suffix + ".parcial")
    temporario.write_bytes(conteudo)
    temporario.replace(arquivo)          # gravação atômica: nunca fica meio arquivo

    meta = {
        "fonte": fonte,
        "recurso": recurso,
        "arquivo": arquivo.name,
        "sha256": digest,
        "sha256_arquivo": sha256(conteudo),
        "bytes": len(conteudo),
        "coletado_em": momento.isoformat(),
        "origem": origem or {},
    }
    (pasta / f"{base}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    _podar(fonte, recurso)
    return VersaoBronze(fonte, recurso, arquivo, digest, len(conteudo), momento, origem or {}, nova=True)


def _podar(fonte: str, recurso: str, manter: int = VERSOES_MANTIDAS) -> None:
    """Mantém só as últimas versões; as antigas ficam registradas em meta.cargas."""
    vs = versoes(fonte, recurso)
    for v in vs[:-manter] if len(vs) > manter else []:
        v.caminho.unlink(missing_ok=True)
        meta = v.caminho.parent / (v.caminho.name.rsplit(".", 1)[0] + ".meta.json")
        meta.unlink(missing_ok=True)
