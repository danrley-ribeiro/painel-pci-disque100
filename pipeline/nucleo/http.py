"""Cliente HTTP da coleta: identificado, com nova tentativa e troca de espelho.

Regras de coleta responsável que todas as fontes seguem:
- User-Agent com nome do projeto e contato (vem de `config/pipeline.toml`);
- nova tentativa só para falhas temporárias (429, 5xx, timeout), com espera
  exponencial e respeito ao cabeçalho `Retry-After`;
- quando a fonte tem espelhos (Overpass), passa ao próximo antes de desistir;
- a resposta é validada pelo chamador antes de ir ao bronze (uma página de erro
  com status 200 não pode virar dado).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Optional

import requests

from pipeline.nucleo.config import carregar
from pipeline.nucleo.log import obter

log = obter("http")


class ErroColeta(RuntimeError):
    """A fonte não respondeu com conteúdo válido depois de todas as tentativas."""


@dataclass
class Resposta:
    url: str
    status: int
    conteudo: bytes
    tipo: str
    cabecalhos: Dict[str, str]
    tentativas: int

    def json(self) -> Any:
        import json

        return json.loads(self.conteudo)


def _espera(tentativa: int, inicial: float, maximo: float, retry_after: Optional[str]) -> float:
    if retry_after:
        try:
            return min(float(retry_after), maximo)
        except ValueError:
            pass
    return min(inicial * (2 ** (tentativa - 1)), maximo)


class ClienteHttp:
    def __init__(self, parametros: Optional[Dict[str, Any]] = None) -> None:
        p = dict(carregar().http)
        p.update(parametros or {})
        self.timeout = float(p["timeout_s"])
        self.tentativas = int(p["tentativas"])
        self.backoff_inicial = float(p["backoff_inicial_s"])
        self.backoff_maximo = float(p["backoff_maximo_s"])
        self.status_repetir = set(p["status_repetir"])
        self.sessao = requests.Session()
        self.sessao.headers.update({"User-Agent": p["user_agent"], "Accept-Encoding": "gzip"})

    def requisitar(
        self,
        metodo: str,
        urls: Iterable[str] | str,
        *,
        validar: Optional[Callable[[Resposta], Optional[str]]] = None,
        **kwargs: Any,
    ) -> Resposta:
        """Faz a requisição tentando cada URL (espelho) em ordem.

        `validar` recebe a resposta e devolve uma mensagem de erro ou None. Serve
        para recusar respostas 200 que não são dado (ex.: Overpass sobrecarregado
        devolve um JSON com `remark` de timeout e lista vazia).
        """
        lista = [urls] if isinstance(urls, str) else list(urls)
        kwargs.setdefault("timeout", self.timeout)
        erros = []
        for url in lista:
            for tentativa in range(1, self.tentativas + 1):
                try:
                    r = self.sessao.request(metodo, url, **kwargs)
                except (requests.ConnectionError, requests.Timeout) as e:
                    motivo, retry_after = f"{type(e).__name__}: {e}", None
                else:
                    if r.status_code == 200:
                        resp = Resposta(url, r.status_code, r.content,
                                        r.headers.get("Content-Type", ""), dict(r.headers), tentativa)
                        problema = validar(resp) if validar else None
                        if problema is None:
                            return resp
                        motivo, retry_after = f"conteúdo inválido: {problema}", None
                    elif r.status_code in self.status_repetir:
                        motivo, retry_after = f"HTTP {r.status_code}", r.headers.get("Retry-After")
                    else:
                        # 4xx que não é limite de taxa: repetir não resolve
                        erros.append(f"{url}: HTTP {r.status_code} {r.text[:200]!r}")
                        break
                espera = _espera(tentativa, self.backoff_inicial, self.backoff_maximo, retry_after)
                erros.append(f"{url} (tentativa {tentativa}): {motivo}")
                if tentativa < self.tentativas:
                    log.warning("%s tentativa %d/%d falhou (%s); nova tentativa em %.0fs",
                                url, tentativa, self.tentativas, motivo, espera)
                    time.sleep(espera)
            log.warning("desistindo de %s, passando ao próximo espelho", url)
        raise ErroColeta("; ".join(erros[-6:]))

    def get(self, urls: Iterable[str] | str, **kwargs: Any) -> Resposta:
        return self.requisitar("GET", urls, **kwargs)

    def post(self, urls: Iterable[str] | str, **kwargs: Any) -> Resposta:
        return self.requisitar("POST", urls, **kwargs)
