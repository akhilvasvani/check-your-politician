#!/usr/bin/env python3
"""Offline base-to-candidate review of published data.

CI compares against the PR base SHA. The refresh workflow compares its
verified working tree against its checkout before opening the PR. A report
lists all changed donor identities, loss of employer/occupation, type or
contribution changes, record changes, reporting-period and retrieval changes.
Warnings require human review; unsupported freshness claims fail CI.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path, PurePosixPath

from pipeline import validation

ROOT = Path(__file__).resolve().parent.parent
ATTESTATIONS = "data/sources/funding_period_attestations.json"


def read_snapshot(read):
    """Read a complete snapshot using a working-tree or Git-tree reader."""
    officials = read("data/officials.json")
    registry = read("data/sources/registry.json")["officials"]
    snapshots = {}
    for official in officials:
        oid = official["id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", oid):
            raise ValueError(f"invalid official ID {oid!r}")
        fixture = registry[oid]["record"]["fixture"]
        path = PurePosixPath(fixture)
        if path.is_absolute() or ".." in path.parts or path.parts[:3] != ("data", "sources", "records"):
            raise ValueError(f"invalid record fixture path for {oid}")
        snapshots[oid] = {
            "identity": {key: official[key] for key in ("id", "name", "office")},
            "funding": read(f"data/officials/{oid}/funding.json"),
            "record": read(f"data/officials/{oid}/record.json"),
            "fixture": read(fixture, optional=True) or {},
        }
    attestations = read(ATTESTATIONS, optional=True)
    return {
        "officials": snapshots,
        "freshness": read("data/freshness.json", optional=True) or {},
        "attestations": {} if attestations is None else attestations,
    }


def without_retrieval(value):
    if isinstance(value, dict):
        return {k: without_retrieval(v) for k, v in value.items() if k != "retrieved_at"}
    if isinstance(value, list):
        return [without_retrieval(v) for v in value]
    return value


def normalized_donor(donor):
    data = without_retrieval(donor)
    data["contributions"] = sorted(data.get("contributions", []), key=lambda c: json.dumps(c, sort_keys=True))
    return data


def periods(funding, generated_date):
    """Valid published periods, excluding future periods as the builder does."""
    for donor in funding.get("donors", []):
        for c in donor.get("contributions", []):
            p = (c.get("provenance") or {}).get("reporting_period") or {}
            end = p.get("to")
            if validation.is_valid_date(end) and (not generated_date or end <= generated_date):
                yield end, c.get("source_url")


def compare(old, new):
    results, errors, warnings = [], [], []
    af = old["freshness"].get("officials", {})
    bf = new["freshness"].get("officials", {})
    if af and not bf:
        errors.append("existing freshness manifest or its official entries were removed")
    generated_date = new["freshness"].get("generated_at", "")[:10]
    attestations = new["attestations"]
    if not isinstance(attestations, dict):
        errors.append("funding period attestations must be an object keyed by official ID")
        attestations = {}
    for oid, evidence in attestations.items():
        if (oid not in new["officials"] or not isinstance(evidence, dict)
                or not validation.is_valid_date(evidence.get("period_end"))
                or not validation.is_ethics_filing_url(evidence.get("source_url"))):
            errors.append(f"{oid}: invalid supporting funding-period attestation")
    for oid in sorted(set(old["officials"]) | set(new["officials"])):
        before, after = old["officials"].get(oid, {}), new["officials"].get(oid, {})
        a, b = before.get("funding", {}), after.get("funding", {})
        if before and not after:
            errors.append(f"{oid}: existing profile removed; archive it instead")
        if before.get("identity") and after.get("identity") and before["identity"] != after["identity"]:
            errors.append(f"{oid}: existing profile identity changed; use a new ID for a successor")
        ad = {d["name"]: d for d in a.get("donors", [])}
        bd = {d["name"]: d for d in b.get("donors", [])}
        removed = sorted(ad.keys() - bd.keys())
        added = sorted(bd.keys() - ad.keys())
        common = sorted(ad.keys() & bd.keys())
        changed = [n for n in common if normalized_donor(ad[n]) != normalized_donor(bd[n])]
        employer_losses = [n for n in common if ad[n].get("employer") and not bd[n].get("employer")]
        occupation_losses = [n for n in common if ad[n].get("occupation") and not bd[n].get("occupation")]
        removed_details = [n for n in removed if ad[n].get("employer") or ad[n].get("occupation")]
        type_changes = [{"name": n, "before": ad[n].get("type"), "after": bd[n].get("type")}
                        for n in common if ad[n].get("type") != bd[n].get("type")]
        a_f, b_f = af.get(oid, {}).get("funding", {}), bf.get(oid, {}).get("funding", {})
        a_r, b_r = af.get(oid, {}).get("record", {}), bf.get(oid, {}).get("record", {})
        old_end, end = a_f.get("latest_reporting_period_end"), b_f.get("latest_reporting_period_end")
        old_review, reviewed = a_r.get("reviewed_through"), b_r.get("reviewed_through")
        record_changed = without_retrieval(before.get("record", {})) != without_retrieval(after.get("record", {}))
        if removed and len(removed) / max(len(ad), 1) >= 0.2:
            warnings.append(f"{oid}: {len(removed)}/{len(ad)} displayed donors removed; compare the top-30 cutoff and source rows")
        if employer_losses or occupation_losses or removed_details:
            warnings.append(f"{oid}: {len(employer_losses)} employer loss(es), {len(occupation_losses)} occupation loss(es), {len(removed_details)} removed donor(s) with populated details")
        if type_changes:
            warnings.append(f"{oid}: {len(type_changes)} donor type change(s); verify against filings")
        if b_f and old_end == end and a_f.get("source_retrieved_at") != b_f.get("source_retrieved_at"):
            warnings.append(f"{oid}: retrieval changed but latest reporting period did not advance")
        if b_f and b_f.get("status") in {"failed", "skipped"} and a_f:
            carried = ("last_success_at", "source_type", "source_retrieved_at", "latest_reporting_period_end", "displayed_donor_count", "matched_row_count")
            if any(a_f.get(k) != b_f.get(k) for k in carried):
                errors.append(f"{oid}: failed/skipped funding build changed claims about retained data")
            if a != b:
                errors.append(f"{oid}: failed/skipped funding build changed published contents")
        p = list(periods(b, generated_date))
        if b_f and p and (not end or max(x[0] for x in p) > end):
            errors.append(f"{oid}: freshness reporting period is earlier than a published contribution's reporting period")
        if b_f and end and (not old_end or end > old_end):
            evidence = attestations.get(oid, {})
            attested = isinstance(evidence, dict) and evidence.get("period_end") == end and validation.is_ethics_filing_url(evidence.get("source_url"))
            witnessed = any(period == end and validation.is_ethics_filing_url(url) for period, url in p)
            if not (witnessed or attested):
                errors.append(f"{oid}: advanced reporting period {end} has no linked displayed row or maintainer filing attestation in {ATTESTATIONS}")
        if b_r and reviewed != old_review:
            fixture = after.get("fixture", {})
            if "reviewed_through" not in fixture or fixture["reviewed_through"] != reviewed or (reviewed is not None and b_r.get("status") != "ok"):
                errors.append(f"{oid}: reviewed_through changed without a matching human-authored fixture attestation and applicable build status")
        if b_r and b_r.get("status") in {"failed", "skipped"} and a_r:
            if any(a_r.get(k) != b_r.get(k) for k in ("last_success_at", "item_count")) or before.get("record") != after.get("record"):
                errors.append(f"{oid}: failed/skipped record build changed retained data or claims")
        if b_f and b_f.get("displayed_donor_count") != len(bd):
            errors.append(f"{oid}: freshness displayed_donor_count differs from funding.json")
        if b_r and b_r.get("item_count") != len(after.get("record", {}).get("items", [])):
            errors.append(f"{oid}: freshness item_count differs from record.json")
        results.append({
            "official": oid, "added": added, "removed": removed, "changed": changed,
            "donor_details": [{"name": n, "before": ad.get(n), "after": bd.get(n)} for n in sorted(set(added + removed + changed))],
            "employer_losses": employer_losses, "occupation_losses": occupation_losses,
            "removed_with_details": removed_details, "type_changes": type_changes,
            "matched_rows_before": a_f.get("matched_row_count"), "matched_rows_after": b_f.get("matched_row_count"),
            "reporting_period_before": old_end, "reporting_period_after": end,
            "retrieved_before": a_f.get("source_retrieved_at"), "retrieved_after": b_f.get("source_retrieved_at"),
            "reviewed_before": old_review, "reviewed_after": reviewed,
            "record_changed": record_changed,
            "funding_metadata_changed": without_retrieval({k: v for k, v in a.items() if k != "donors"}) != without_retrieval({k: v for k, v in b.items() if k != "donors"}),
        })
    return {"officials": results, "errors": errors, "warnings": warnings}


def safe(value):
    # Source-derived values may contain Markdown or newlines. Keep them as
    # text in PR summaries; do not allow actions output delimiters or HTML.
    return html.escape(" ".join(str(value).split())[:180]).translate({ord(c): f"&#{ord(c)};" for c in "|@`[]*_:!\\"})


def names(values):
    return ", ".join(safe(n) for n in values[:5]) + (f" (+{len(values)-5} more; see JSON report)" if len(values) > 5 else "")


def markdown(report):
    out = ["## Published snapshot comparison", "", "| Official | Added | Removed | Changed | Matched rows | Reporting period | Record changed |", "| --- | ---: | ---: | ---: | --- | --- | --- |"]
    for r in report["officials"]:
        def transition(before, after):
            return safe(before) if before == after else f"{safe(before)} → {safe(after)}"
        out.append(f"| {safe(r['official'])} | {len(r['added'])} | {len(r['removed'])} | {len(r['changed'])} | "
                   f"{transition(r['matched_rows_before'], r['matched_rows_after'])} | {transition(r['reporting_period_before'], r['reporting_period_after'])} | {'yes' if r['record_changed'] else 'no'} |")
        # Details are appended below the table, not within it.
    out += ["", "### Donor and profile changes"]
    for r in report["officials"]:
        for key, label in (("added", "Added"), ("removed", "Removed"), ("changed", "Changed"), ("employer_losses", "Employer lost"), ("occupation_losses", "Occupation lost"), ("removed_with_details", "Removed with employment details")):
            if r[key]:
                out.append(f"- {safe(r['official'])}: {label}: {names(r[key])}")
        if r["type_changes"]:
            labels = ["{} ({} → {})".format(x["name"], x["before"], x["after"]) for x in r["type_changes"]]
            out.append(f"- {safe(r['official'])}: Types: {names(labels)}")
        if r["funding_metadata_changed"]:
            out.append(f"- {safe(r['official'])}: funding profile metadata changed.")
        if r["reviewed_before"] != r["reviewed_after"]:
            out.append(f"- {safe(r['official'])}: record reviewed through: {safe(r['reviewed_before'])} → {safe(r['reviewed_after'])}.")
    for key, label in (("errors", "Blocking checks"), ("warnings", "Maintainer review warnings")):
        out += ["", f"### {label}"]
        out += [f"- {safe(x)}" for x in report[key]] or ["None."]
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="base Git commit (SHA or HEAD)")
    parser.add_argument("--markdown", type=Path, required=True)
    parser.add_argument("--json", type=Path, required=True)
    parser.add_argument("--report-only", action="store_true", help="write blocking checks to the report but allow creation of a PR for review; CI never uses this option")
    args = parser.parse_args()
    def git(*parts):
        return subprocess.check_output(["git", "-C", str(ROOT), *parts], text=True)
    root = Path(git("rev-parse", "--show-toplevel").strip())
    prefix = ROOT.relative_to(root).as_posix()
    if args.base != "HEAD" and not re.fullmatch(r"[0-9a-fA-F]{40}", args.base):
        parser.error("--base must be a full commit SHA or HEAD")
    base = git("rev-parse", "--verify", args.base + "^{commit}").strip()
    paths = set(git("ls-tree", "--full-tree", "-r", "--name-only", base).splitlines())
    def base_read(path, optional=False):
        name = f"{prefix}/{path}" if prefix != "." else path
        if optional and name not in paths:
            return None
        return json.loads(git("show", f"{base}:{name}"))
    def current_read(path, optional=False):
        file = ROOT / path
        if optional and not file.exists():
            return None
        return json.loads(file.read_text(encoding="utf-8"))
    report = compare(read_snapshot(base_read), read_snapshot(current_read))
    report["base_sha"] = base
    for path, content in ((args.markdown, markdown(report)), (args.json, json.dumps(report, indent=2) + "\n")):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    print(f"Refresh review: {len(report['errors'])} blocking checks, {len(report['warnings'])} review warnings")
    if report["errors"] and not args.report_only:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
