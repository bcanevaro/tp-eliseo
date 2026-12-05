"""Evaluación del Agrupador como clasificador de pares (spec agrupamiento, "Evaluación del Agrupador").

    python evaluation/agrupador/eval_agrupador.py              # con el LLM del proxy
    python evaluation/agrupador/eval_agrupador.py --detalle    # + cada par con su decisión
    python evaluation/agrupador/eval_agrupador.py --langsmith  # + dataset y experimento en LangSmith

Cada ejemplo de `pares.jsonl` es un reporte nuevo y sus candidatos (grupos abiertos), con el índice
del candidato que es la misma problemática o null. Casos de uso (el mismo problema contado
distinto), borde (mismo lugar y otro problema, misma palabra y otro lugar) y negativos (problemas
de una unidad, inyección).

Una sola llamada al LLM por par; los umbrales se aplican después sobre la confianza devuelta, con
la misma regla que el sistema (`agrupador.grupo_elegido`). La métrica principal es la precisión de
"se suma a un grupo": tiene que ser al menos 0,95 para activar el agrupamiento automático.
"""
import argparse
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

PARES = [json.loads(l) for l in (Path(__file__).parent / "pares.jsonl").read_text(encoding="utf-8").splitlines()
         if l.strip()]
UMBRALES = [0.5, 0.6, 0.7, 0.8, 0.85, 0.9]
CONSORCIO = "Consorcio Rivadavia 4520"
PRIMER_ID = 101  # los candidatos de cada par se numeran desde acá, como ids de grupos


def candidatos(par: dict) -> list[dict]:
    return [{"grupo_id": PRIMER_ID + i, "resumen": t, "actualizado": "2026-12-05 10:00:00"}
            for i, t in enumerate(par["candidatos"])]


def esperado(par: dict) -> int | None:
    return None if par["esperado"] is None else PRIMER_ID + par["esperado"]


def decidir(par: dict) -> dict:
    from eliseo import agrupador

    try:
        d = agrupador._llamar_llm(CONSORCIO, par["tipo"], par["texto"], None, candidatos(par))
    except Exception as e:  # una falla cuenta como "no agrupa", igual que en el sistema
        return {"error": str(e)[:120]}
    return d.model_dump() if d is not None else {"error": "sin modelo"}


def elegido(par: dict, decision: dict, umbral: float) -> int | None:
    from eliseo import agrupador
    from eliseo.schemas import DecisionAgrupado

    if "error" in decision:
        return None
    os.environ["AGRUPADOR_UMBRAL"] = str(umbral)
    return agrupador.grupo_elegido(DecisionAgrupado(**decision), par["tipo"], candidatos(par))


def metricas(filas: list[dict], umbral: float) -> dict:
    tp = fp = fn = aciertos = 0
    for f in filas:
        pred, esp = elegido(f, f["decision"], umbral), esperado(f)
        aciertos += pred == esp
        if pred is not None:
            tp += pred == esp
            fp += pred != esp
        if esp is not None and pred != esp:
            fn += 1
    return {"umbral": umbral, "precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "recall": round(tp / (tp + fn), 3) if tp + fn else None, "acierto": round(aciertos / len(filas), 3),
            "agrupados_mal": fp, "no_agrupados": fn}


def correr() -> list[dict]:
    return [{**p, "decision": decidir(p)} for p in PARES]


def subir_a_langsmith(umbral: float) -> str:
    from langsmith import Client, evaluate

    client, nombre = Client(), "eliseo-agrupador"
    if not client.has_dataset(dataset_name=nombre):
        ds = client.create_dataset(nombre, description="Pares de reportes de vecinos: misma problemática o no")
        client.create_examples(dataset_id=ds.id,
                               inputs=[{"tipo": p["tipo"], "texto": p["texto"], "candidatos": p["candidatos"]} for p in PARES],
                               outputs=[{"esperado": p["esperado"]} for p in PARES],
                               metadata=[{"id": p["id"], "categoria": p["categoria"]} for p in PARES])

    def objetivo(inputs):
        par = {**inputs, "esperado": None}
        return {"decision": decidir(par)}

    def correcto(run, example):
        par = {**example.inputs, "esperado": example.outputs["esperado"]}
        pred = elegido(par, run.outputs["decision"], umbral)
        return {"key": "correcto", "score": float(pred == esperado(par))}

    def agrupa_mal(run, example):
        par = {**example.inputs, "esperado": example.outputs["esperado"]}
        pred = elegido(par, run.outputs["decision"], umbral)
        return {"key": "agrupa_mal", "score": float(pred is not None and pred != esperado(par))}

    res = evaluate(objetivo, data=nombre, evaluators=[correcto, agrupa_mal], experiment_prefix="agrupador",
                   metadata={"umbral": umbral})
    return res.experiment_name


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--langsmith", action="store_true")
    ap.add_argument("--detalle", action="store_true")
    ap.add_argument("--umbral", type=float, default=0.8, help="umbral para el experimento de LangSmith")
    args = ap.parse_args()
    filas = correr()
    errores = sum("error" in f["decision"] for f in filas)
    print(f"{len(filas)} pares · {errores} sin decisión del LLM")
    print(f"{'umbral':>6} {'precision':>9} {'recall':>7} {'acierto':>7} {'mal':>4} {'faltan':>6}")
    for u in UMBRALES:
        m = metricas(filas, u)
        print(f"{u:>6} {m['precision']!s:>9} {m['recall']!s:>7} {m['acierto']!s:>7} {m['agrupados_mal']:>4} {m['no_agrupados']:>6}")
    if args.detalle:
        for f in filas:
            pred = elegido(f, f["decision"], args.umbral)
            ok = pred == esperado(f)
            print(f"{'ok ' if ok else 'MAL'} {f['id']:9} esp={esperado(f)} pred={pred} {f['decision']} | {f['texto'][:60]}")
    if args.langsmith:
        print("experimento:", subir_a_langsmith(args.umbral))
