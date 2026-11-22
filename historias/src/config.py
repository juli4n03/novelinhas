"""Configuração de produção da esteira (historias/config.yaml): modo de animação, teto por história, alvo de falas em
cena e parâmetros do lip-sync e do Flow. O que faltar no arquivo usa o padrão abaixo."""
import copy
import os
from pathlib import Path

import yaml

# NOVELINHAS_CONFIG aponta outro arquivo (testes, ou um modo diferente sem mexer no padrão)
ARQUIVO = Path(os.environ.get("NOVELINHAS_CONFIG") or Path(__file__).resolve().parent.parent / "config.yaml")
MODOS_ANIMACAO = ("atual", "lipsync", "flow")
PADRAO = {
    "modo_animacao": "atual",
    "teto_usd_historia": 8.0,
    "alvo_fala_em_cena": 0.6,
    "lipsync": {
        "modelo": "wavespeed-ai/infinitetalk", "resolucao": "480p", "preco_por_s": 0.03, "minimo_s": 3, "seed": 42,
        "prompt": "The character speaks the line with natural, clearly visible mouth movements and small head "
                  "movements, same face, same clothes, same 3D animated style.",
        "tentativas": 2, "espera_max_min": 15, "consulta_s": 5,
    },
    # Formato Flow (bíblia): vídeo gerado à mão no Google Flow; números medidos nos testes de 2026-11-09 e 2026-11-21
    "flow": {
        "modelo": "Omni 1.2 Flash", "resolucao": "720p", "duracoes_s": [4, 8], "creditos_por_s": 3,
        "creditos_mes": 1000, "palavras_por_s": 2.3, "inicio_s": 1.0, "pausa_troca_s": 0.6, "folga_fim_s": 0.5,
        "max_falas_tomada": 2, "margem_inicio_s": 0.15, "margem_fim_s": 0.30, "limiar_silencio_db": -30,
        "ruido_ponta_s": 0.35, "silencio_min_s": 0.25, "dur_cartela_s": 1.5,
    },
    "saida": {"largura": 1080, "altura": 1920},
}


def _juntar(base: dict, extra: dict) -> dict:
    for k, v in (extra or {}).items():
        base[k] = _juntar(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) else v
    return base


def ler_config(arquivo: Path = ARQUIVO) -> dict:
    cfg = copy.deepcopy(PADRAO)
    if arquivo.exists():
        _juntar(cfg, yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {})
    if cfg["modo_animacao"] not in MODOS_ANIMACAO:
        raise ValueError(f"config.yaml: modo_animacao '{cfg['modo_animacao']}' (use {' | '.join(MODOS_ANIMACAO)})")
    return cfg
