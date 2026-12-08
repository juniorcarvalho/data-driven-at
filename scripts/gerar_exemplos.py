"""Gera docs/exemplos.md com entradas e saídas reais (core + LLM do Groq) na partida 8658.

Uso: python -m scripts.gerar_exemplos   (ou `make exemplos`). Exige GROQ_API_KEY no .env.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from app.api.llm import get_llm, narrate_match, summarize_match
from app.core import players as pl
from app.core import statsbomb_client as client
from app.core.config import get_settings
from app.ui.agent import build_agent, perguntar
from app.ui.chains import build_llm, run_narration, run_summary

MATCH_ID = 8658
OUT = Path(__file__).resolve().parent.parent / "docs" / "exemplos.md"
PERGUNTAS = [
    "Quem deu mais passes na partida?",
    "Qual jogador teve mais finalizações no primeiro tempo?",
]


def pausa() -> None:
    """O plano gratuito do Groq limita os tokens por minuto: espaça as chamadas."""
    time.sleep(25)


def bloco(conteudo: str, lang: str = "") -> str:
    return f"```{lang}\n{conteudo}\n```\n"


def js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def main() -> None:
    settings = get_settings()
    out: list[str] = [
        "# Exemplos de entrada e saída\n",
        (
            f"Gerado por `scripts/gerar_exemplos.py` na partida **{MATCH_ID}** (final da Copa de 2018) com o modelo "
            f"`{settings.model_name}`. Os textos do LLM variam a cada execução.\n"
        ),
    ]

    raw = client.get_match_raw(MATCH_ID, limit=2)
    out += [
        "## 1. Dados brutos (`get_match_raw`)\n",
        bloco(
            js(
                {
                    "match_id": raw["match_id"],
                    "total_events": raw["total_events"],
                    "events (2 primeiros, recortados)": [
                        {k: v for k, v in e.items() if k in ("type", "minute", "team", "player")} for e in raw["events"]
                    ],
                    "lineups": {t: len(v) for t, v in raw["lineups"].items()},
                }
            ),
            "json",
        ),
    ]

    llm = get_llm()
    info, key_events, summary = summarize_match(MATCH_ID, llm)
    out += [
        "## 2. Sumarização (FastAPI + SDK openai)\n",
        f'`POST /match_summary` com `{{"match_id": {MATCH_ID}}}`. Placar: **{info.scoreline}**.\n',
        "Eventos principais (primeiros 8):\n",
        bloco("\n".join(e.to_line() for e in key_events[:8])),
        bloco(summary),
    ]

    prof = pl.player_profile(MATCH_ID, "Kylian Mbappé Lottin")
    out += [
        "## 3. Perfil de jogador\n",
        '`POST /player_profile` com `"player_name": "Kylian Mbappé Lottin"`.\n',
        bloco(js(prof.to_dict()), "json"),
    ]

    out.append("## 4. Narração nos três estilos (FastAPI)\n")
    for style in ("formal", "humoristico", "tecnico"):
        pausa()
        _, text = narrate_match(MATCH_ID, style, llm)
        out += [f"### {style}\n", bloco(text)]

    lc = build_llm(settings)
    pausa()
    out += [
        "## 5. Versão LangChain (chains `prompt | llm | parser`)\n",
        "### Sumarização\n",
        bloco(run_summary(lc, MATCH_ID)),
        "### Narração humorística\n",
        bloco(run_narration(lc, MATCH_ID, "humoristico")),
    ]

    out += [
        "## 6. Comparação Griezmann × Modrić\n",
        bloco(js(pl.compare_players(MATCH_ID, "Griezmann", "Modrić")), "json"),
    ]

    agent = build_agent(MATCH_ID, llm=lc)
    out.append("## 7. Agente ReAct (Streamlit)\n")
    for i, q in enumerate(PERGUNTAS):
        pausa()
        r = perguntar(agent, q, f"exemplos-{i}")
        passos = "\n".join(
            f"Ação: {p.acao}({json.dumps(p.entrada, ensure_ascii=False)})\nObservação: {p.observacao[:600]}"
            for p in r.passos
        )
        out += [f"**Pergunta:** {q}\n", "Rastro ReAct:\n", bloco(passos), f"**Resposta:** {r.texto}\n"]

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"Gravado em {OUT}")


if __name__ == "__main__":
    main()
