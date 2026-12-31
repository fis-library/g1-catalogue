"""Compara un contrato de docs/openapi con el OpenAPI que genera un micro.

Uso (con el venv del micro, que ya trae PyYAML):
    python manage.py spectacular --file generado.yaml
    python scripts/compare_openapi.py ruta/a/docs/openapi/catalogue.yaml generado.yaml

Por cada operación implementada compara operationId, parámetros (nombre y tipo)
y códigos de respuesta. Las operaciones del contrato que el código aún no tiene
solo se cuentan: no son un error mientras su tarea no esté hecha.
Sale con código 1 si hay diferencias en lo implementado o rutas que no están en el contrato.
"""
import sys
from pathlib import Path

import yaml

METHODS = ("get", "post", "put", "patch", "delete")
# Las devuelve el gateway, no el micro: solo están en el contrato.
GATEWAY_RESPONSES = {"429"}


def resolve(doc, param):
    if "$ref" in param:
        return doc["components"]["parameters"][param["$ref"].split("/")[-1]]
    return param


def operations(doc):
    found = {}
    for path, item in doc.get("paths", {}).items():
        shared = item.get("parameters", [])
        for method in METHODS:
            if method in item:
                op = dict(item[method])
                op["parameters"] = [resolve(doc, p) for p in shared + op.get("parameters", [])]
                found[(method.upper(), path)] = op
    return found


def params(op):
    return {(p["name"], p["in"]): p for p in op["parameters"]}


def main(contract_path, generated_path):
    contract, generated = (
        yaml.safe_load(Path(p).read_text(encoding="utf-8")) for p in (contract_path, generated_path)
    )
    c_ops, g_ops = operations(contract), operations(generated)
    failed = False

    extra = sorted(set(g_ops) - set(c_ops))
    if extra:
        failed = True
        print("Rutas en el código que no están en el contrato:", extra)

    both = sorted(set(c_ops) & set(g_ops))
    print(f"Implementadas {len(both)} de {len(c_ops)} operaciones del contrato")
    for key in both:
        c, g = c_ops[key], g_ops[key]
        issues = []
        if c.get("operationId") != g.get("operationId"):
            issues.append(f"operationId {g.get('operationId')} (contrato: {c.get('operationId')})")
        cp, gp = params(c), params(g)
        if set(cp) - set(gp):
            issues.append(f"faltan parámetros {sorted(n for n, _ in set(cp) - set(gp))}")
        if set(gp) - set(cp):
            issues.append(f"parámetros de más {sorted(n for n, _ in set(gp) - set(cp))}")
        for name in sorted(set(cp) & set(gp)):
            ct, gt = cp[name].get("schema", {}).get("type"), gp[name].get("schema", {}).get("type")
            if ct and gt and ct != gt:
                issues.append(f"parámetro {name[0]}: {gt} (contrato: {ct})")
        cr, gr = set(map(str, c.get("responses", {}))), set(map(str, g.get("responses", {})))
        missing = cr - gr - GATEWAY_RESPONSES
        if missing:
            issues.append(f"faltan respuestas {sorted(missing)}")
        if gr - cr:
            issues.append(f"respuestas de más {sorted(gr - cr)}")
        failed |= bool(issues)
        print(f"{key[0]:6} {key[1]}: " + ("OK" if not issues else "; ".join(issues)))
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
