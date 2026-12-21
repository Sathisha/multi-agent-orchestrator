"""Generate docs/SOUP.md, the register of third-party software (SOUP), from the lock files.

Sources:
  backend/pyproject.toml + backend/uv.lock      Python packages (direct and transitive)
  frontend/, infrastructure/docker/mcp-bridge/  package.json + package-lock.json
  docker-compose.yml and Dockerfiles            container images
  scripts/deps/soup-metadata.toml               curated purpose, risk class, review date
  backend/.pip-audit-ignore, `npm audit`        known anomalies

Run with `make soup` (uses the backend environment so Python licences can be read
from installed package metadata). Do not edit docs/SOUP.md by hand.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import tomllib
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NPM_PROJECTS = {"frontend": ROOT / "frontend", "mcp-bridge": ROOT / "infrastructure/docker/mcp-bridge"}


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def req_name(spec: str) -> str:
    return norm(re.split(r"[\s\[<>=!~;]", spec, maxsplit=1)[0])


def py_licence(name: str) -> str:
    try:
        meta = metadata.metadata(name)
    except metadata.PackageNotFoundError:
        return "not installed (see SBOM)"
    expr = meta.get("License-Expression")
    if expr:
        return expr
    lic = (meta.get("License") or "").strip()
    if lic and "\n" not in lic and len(lic) < 60:
        return lic
    classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    return ", ".join(classifiers) or "unknown"


def python_section(curated: dict) -> tuple[list[dict], list[dict]]:
    pyproject = tomllib.loads((ROOT / "backend/pyproject.toml").read_text())
    lock = tomllib.loads((ROOT / "backend/uv.lock").read_text())
    proj = pyproject["project"]
    scopes: dict[str, str] = {req_name(d): "runtime" for d in proj["dependencies"]}
    for extra, deps in proj.get("optional-dependencies", {}).items():
        scopes.update({req_name(d): f"extra: {extra}" for d in deps})
    for group, deps in pyproject.get("dependency-groups", {}).items():
        scopes.update({req_name(d): f"{group}" for d in deps if isinstance(d, str)})

    anomalies: dict[str, list[str]] = {}
    ignore_file = ROOT / "backend/.pip-audit-ignore"
    for line in ignore_file.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            vuln_id, _, reason = line.partition(" ")
            pkg = reason.strip().split()[0]
            anomalies.setdefault(norm(pkg), []).append(f"{vuln_id}: {reason.strip()}")

    versions: dict[str, str] = {}
    for p in lock["package"]:
        if "version" in p:  # a package can be locked at several versions (per Python version)
            name = norm(p["name"])
            versions[name] = ", ".join(filter(None, [versions.get(name), p["version"]]))
    direct, transitive = [], []
    for name, version in sorted(versions.items()):
        if name == norm(proj["name"]):
            continue
        row = {"name": name, "version": version, "licence": py_licence(name)}
        if name in scopes:
            meta = curated.get(name, {})
            notes = "; ".join(filter(None, [meta.get("notes"), *anomalies.get(name, [])]))
            row.update(scope=scopes[name], purpose=meta.get("purpose", "MISSING"),
                       risk=meta.get("risk", "MISSING"), reviewed=meta.get("reviewed", "never"), notes=notes)
            direct.append(row)
        else:
            transitive.append(row)
    return direct, transitive


def npm_audit(path: Path) -> dict[str, list[str]]:
    out = subprocess.run(["npm", "audit", "--json", "--package-lock-only"], cwd=path,
                         capture_output=True, text=True, check=False).stdout
    found: dict[str, list[str]] = {}
    for name, vuln in json.loads(out or "{}").get("vulnerabilities", {}).items():
        titles = [v["title"] for v in vuln["via"] if isinstance(v, dict)]
        via = [v for v in vuln["via"] if isinstance(v, str)]
        found[name] = [f"{vuln['severity']}: " + ("; ".join(titles) if titles else "via " + ", ".join(via))]
    return found


def npm_section(path: Path, curated: dict) -> tuple[list[dict], list[dict]]:
    pkg = json.loads((path / "package.json").read_text())
    lock = json.loads((path / "package-lock.json").read_text())
    scopes = {n: "runtime" for n in pkg.get("dependencies", {})}
    scopes.update({n: "dev" for n in pkg.get("devDependencies", {})})
    anomalies = npm_audit(path)
    direct, transitive, seen = [], [], set()
    for key, info in sorted(lock["packages"].items()):
        if not key.startswith("node_modules/"):
            continue
        name = key.split("node_modules/")[-1]
        version = info.get("version", "?")
        if (name, version) in seen:
            continue
        seen.add((name, version))
        row = {"name": name, "version": version, "licence": info.get("license", "unknown")}
        if key == f"node_modules/{name}" and name in scopes:
            meta = curated.get(name, {})
            notes = "; ".join(filter(None, [meta.get("notes"), *anomalies.get(name, [])]))
            row.update(scope=scopes[name], purpose=meta.get("purpose", "MISSING"),
                       risk=meta.get("risk", "MISSING"), reviewed=meta.get("reviewed", "never"), notes=notes)
            direct.append(row)
        else:
            row["notes"] = "; ".join(anomalies.get(name, []))
            transitive.append(row)
    return direct, transitive


def images(curated: dict) -> list[dict]:
    found: dict[tuple[str, str], set[str]] = {}
    files = [ROOT / "docker-compose.yml", *ROOT.glob("**/Dockerfile*")]
    for f in files:
        if "node_modules" in f.parts:
            continue
        for line in f.read_text().splitlines():
            m = re.match(r"\s*(?:image:|FROM)\s+(\S+)", line, re.IGNORECASE)
            if not m or m.group(1).endswith(":local") or m.group(1) in {"base", "dependencies"}:
                continue
            ref = m.group(1).split("@", 1)[0]  # drop the @sha256 pin; the tag is the version
            name, _, tag = ref.rpartition(":") if ":" in ref.split("/")[-1] else (ref, "", "latest")
            found.setdefault((name, tag), set()).add(str(f.relative_to(ROOT)))
    rows = []
    for (name, tag), where in sorted(found.items()):
        meta = curated.get(name, {})
        rows.append({"name": name, "version": tag, "purpose": meta.get("purpose", "MISSING"),
                     "risk": meta.get("risk", "MISSING"), "reviewed": meta.get("reviewed", "never"),
                     "notes": "; ".join(filter(None, [meta.get("notes"), "used in " + ", ".join(sorted(where))]))})
    return rows


def table(rows: list[dict], cols: list[str]) -> str:
    head = "| " + " | ".join(c.capitalize() for c in cols) + " |\n|" + "---|" * len(cols) + "\n"
    return head + "".join("| " + " | ".join(str(r.get(c, "")).replace("|", "\\|") for c in cols) + " |\n" for r in rows)


def main() -> int:
    curated = tomllib.loads((ROOT / "scripts/deps/soup-metadata.toml").read_text())
    direct_cols = ["name", "version", "scope", "licence", "purpose", "risk", "reviewed", "notes"]
    out = [
        "# SOUP register",
        "",
        "Generated by `make soup` from the lock files on "
        f"{dt.date.today().isoformat()}. Do not edit by hand: change "
        "`scripts/deps/soup-metadata.toml` (purpose, risk class, review date) or the lock files, then regenerate.",
        "",
        "Risk classes: **high** has a security role, parses untrusted input or runs code; "
        "**medium** is in the request path without a security role; **low** is build, test or dev tooling.",
        "Known anomalies come from `pip-audit` (accepted advisories in `backend/.pip-audit-ignore`) and `npm audit`.",
        "Machine-readable CycloneDX SBOMs: `make sbom`, and attached to each GitHub release.",
        "",
    ]
    missing: list[str] = []

    py_direct, py_trans = python_section({norm(k): v for k, v in curated["python"].items()})
    out += ["## Python backend (`backend/uv.lock`)", "", table(py_direct, direct_cols),
            f"<details><summary>{len(py_trans)} transitive Python packages</summary>\n",
            table(py_trans, ["name", "version", "licence"]), "</details>", ""]
    missing += [f"python:{r['name']}" for r in py_direct if r["purpose"] == "MISSING"]

    for label, path in NPM_PROJECTS.items():
        d, t = npm_section(path, curated[label])
        rel = path.relative_to(ROOT)
        out += [f"## npm: {label} (`{rel}/package-lock.json`)", "", table(d, direct_cols),
                f"<details><summary>{len(t)} transitive npm packages</summary>\n",
                table(t, ["name", "version", "licence", "notes"]), "</details>", ""]
        missing += [f"{label}:{r['name']}" for r in d if r["purpose"] == "MISSING"]

    imgs = images(curated["images"])
    out += ["## Container images", "", table(imgs, ["name", "version", "purpose", "risk", "reviewed", "notes"])]
    missing += [f"image:{r['name']}" for r in imgs if r["purpose"] == "MISSING"]

    (ROOT / "docs/SOUP.md").write_text("\n".join(out))
    print(f"wrote docs/SOUP.md ({len(py_direct) + len(py_trans)} Python, {len(imgs)} images)")
    if missing:
        print("Add these to scripts/deps/soup-metadata.toml:\n  " + "\n  ".join(missing), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
