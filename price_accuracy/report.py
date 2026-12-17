"""Outputs: the dated price-accuracy register (Markdown +
JSON) and the store chase list (Markdown) for one chain.

Every number in these files comes from the input files or
from the computation in analyze.py. A value the input does
not contain is rendered as "unknown" or listed as not
checked, never filled in. The dollar figures are the chain's
own overcharges, payouts and leaked margin, never a price
for this tool. Undercharge dollars are totalled on their own
line everywhere they appear and are never added to the
overcharge or claim figures. The chase list is a draft for
one human approval: nothing in it has been sent anywhere,
and a human approves every correction and every claim
response.
"""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path

from .analyze import ChainReport, ClaimMatch, Flag
from .model import Capture, ClaimRecord, TillRecord

CHASE_ACTIONS = {
    1: "Send the reminder to the store with the flag evidence attached.",
    2: "Escalate to the district manager in writing: the item "
       "has stood open past the flyer week and the evidence is "
       "on file.",
}

CHASE_WORDING = {
    1: {
        "EN": "Store {store}: {label} for {sku} has stood open "
              "since {opened}. Please make the correction and "
              "confirm it, so the register can close the item.",
        "FR": "Magasin {store} : {label} pour {sku} demeure "
              "ouvert depuis le {opened}. Merci d'apporter la "
              "correction et de la confirmer, afin que le "
              "registre puisse fermer le point.",
        "ES": "Tienda {store}: {label} para {sku} sigue abierto "
              "desde el {opened}. Por favor haga la corrección "
              "y confírmela, para que el registro pueda cerrar "
              "el punto.",
    },
    2: {
        "EN": "Store {store}: {label} for {sku} has stood open "
              "since {opened} and is now escalated. Please "
              "correct it today and confirm, or state in "
              "writing what blocks the correction.",
        "FR": "Magasin {store} : {label} pour {sku} demeure "
              "ouvert depuis le {opened} et passe maintenant "
              "en escalade. Merci de le corriger aujourd'hui "
              "et de confirmer, ou d'indiquer par écrit ce qui "
              "bloque la correction.",
        "ES": "Tienda {store}: {label} para {sku} sigue abierto "
              "desde el {opened} y ahora pasa a escalación. "
              "Por favor corríjalo hoy y confírmelo, o indique "
              "por escrito qué bloquea la corrección.",
    },
}


def slugify(name: str) -> str:
    decomposed = unicodedata.normalize("NFKD", name)
    plain = "".join(ch for ch in decomposed
                    if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")
    return slug or "chain"


def _money(value: float | None) -> str:
    if value is None:
        return "unknown"
    if value < 0:
        return f"-${abs(value):,.2f}"
    return f"${value:,.2f}"


def _day(value: date | None) -> str:
    return value.isoformat() if value else "no date"


def _flag_dict(flag: Flag) -> dict:
    return {
        "store": flag.store,
        "sku": flag.sku,
        "check_type": flag.check_type,
        "label": flag.label,
        "opened": flag.opened.isoformat() if flag.opened else None,
        "dollars": flag.dollars,
        "evidence": flag.evidence,
        "cured": flag.cured,
        "cure_evidence": flag.cure_evidence or None,
        "capture_id": flag.capture.capture_id if flag.capture else None,
        "claim_id": flag.claim.claim_id if flag.claim else None,
    }


def _claim_dict(match: ClaimMatch) -> dict:
    claim = match.claim
    return {
        "claim_id": claim.claim_id,
        "store": claim.store,
        "sku": claim.sku,
        "claim_date": claim.claim_date.isoformat()
        if claim.claim_date else None,
        "amount": claim.amount,
        "status": claim.status,
        "matched": match.matched,
        "matched_check_type": match.flag.check_type
        if match.flag else None,
        "matched_store": match.flag.store if match.flag else None,
        "matched_date": match.flag.opened.isoformat()
        if match.flag and match.flag.opened else None,
    }


def register_dict(report: ChainReport, run_date: date) -> dict:
    return {
        "chain": report.chain,
        "register_date": run_date.isoformat(),
        "stores_watched": report.stores_watched(),
        "skus_watched": report.skus_watched(),
        "flyer_rows_read": len(report.flyer),
        "captures_read": len(report.captures),
        "till_records_read": len(report.till_records),
        "claims_read": len(report.claim_records),
        "mismatches_by_type": [
            {"check_type": check_type,
             "label": report.flags_of(check_type)[0].label,
             "count": count, "dollars": dollars}
            for check_type, count, dollars
            in report.counts_by_type()
        ],
        "overcharge_dollars_proven": report.overcharge_dollars(),
        "margin_leaked_dollars_noted": report.margin_leaked_dollars(),
        "claims_paid_dollars": report.claims_paid_dollars(),
        "claims_matched": len(report.matched_claims()),
        "claims_without_cause_dollars": round(sum(
            f.dollars for f in report.flags_of("claim_without_cause")
            if f.dollars is not None), 2),
        "cures_confirmed": len(report.cures_confirmed()),
        "open_exposure_count":
            len(report.flags_of("open_exposure")),
        "open_exposure_dollars": report.exposure_dollars(),
        "flags": [_flag_dict(f) for f in report.flags],
        "claims": [_claim_dict(m) for m in report.claim_matches],
        "chases_due": [
            {"store": store, "sku": flag.sku,
             "check_type": flag.check_type, "stage": stage,
             "stage_label": label, "days_open": days}
            for store, flag, stage, label, days
            in report.chase_due(run_date)],
        "not_checked": [
            {"subject": n.subject, "check": n.check,
             "reason": n.reason}
            for n in report.not_checked],
    }


def _flag_line(flag: Flag) -> str:
    cure = (" · CURED: " + flag.cure_evidence) if flag.cured \
        else " · open"
    return (f"- **{flag.store} / {flag.sku}** · {flag.label} · "
            f"**{_money(flag.dollars)}** · opened "
            f"{_day(flag.opened)} · {flag.evidence}{cure}")


def _claim_line(match: ClaimMatch) -> str:
    claim = match.claim
    if match.matched and match.flag is not None:
        pairing = (f"matched to a proven "
                   f"{match.flag.label.lower()} at "
                   f"{match.flag.store} on "
                   f"{_day(match.flag.opened)}")
    else:
        pairing = "no proven mismatch matched"
    return (f"- **{claim.claim_id}** · {claim.store} / "
            f"{claim.sku} · paid out {_money(claim.amount)} · "
            f"status: {claim.status or 'not recorded'} · "
            f"{_day(claim.claim_date)} · {pairing}")


def register_markdown(report: ChainReport, run_date: date) -> str:
    data = register_dict(report, run_date)
    lines = [
        f"# Price accuracy register · {report.chain}",
        f"Dated: {run_date.isoformat()} · Stores watched: "
        f"{len(data['stores_watched'])} "
        f"({', '.join(data['stores_watched']) or 'none recorded'}) "
        f"· SKUs watched: {len(data['skus_watched'])} · "
        f"Captures read: {data['captures_read']} · Till records "
        f"read: {data['till_records_read']} · Claims read: "
        f"{data['claims_read']}",
        "",
        "## Summary",
        f"- Overcharges proven at the till: "
        f"**{_money(data['overcharge_dollars_proven'])}**",
        f"- Margin leaked at the till (undercharges, noted "
        f"apart, never claim dollars): "
        f"**{_money(data['margin_leaked_dollars_noted'])}**",
        f"- Claims paid out: "
        f"**{_money(data['claims_paid_dollars'])}** · claims "
        f"matched to a proven mismatch: "
        f"**{data['claims_matched']}** of {data['claims_read']} · "
        f"claims paid with no proven cause: "
        f"**{_money(data['claims_without_cause_dollars'])}** "
        f"flagged for review",
        f"- Corrections proven (cures confirmed): "
        f"**{data['cures_confirmed']}**",
        f"- Open exposure (proven overcharges no claim "
        f"answered): **{data['open_exposure_count']}** item(s), "
        f"**{_money(data['open_exposure_dollars'])}**",
        f"- Records not checked (the flyer cannot price them): "
        f"**{len(data['not_checked'])}**",
        "",
        "## Mismatches by type",
    ]
    if not data["mismatches_by_type"]:
        lines.append("- None: every priced record matched the "
                     "flyer price in force.")
    for row in data["mismatches_by_type"]:
        lines.append(f"- {row['label']}: **{row['count']}** "
                     f"flag(s), {_money(row['dollars'])}")
    lines += ["", "## Flags in detail"]
    if not report.flags:
        lines.append("- None.")
    for flag in report.flags:
        lines.append(_flag_line(flag))
    lines += ["", "## Claim log"]
    if not report.claim_matches:
        lines.append("- No claims on record.")
    for match in report.claim_matches:
        lines.append(_claim_line(match))
    lines += ["", "## Not checked"]
    if not report.not_checked:
        lines.append("- None: every record in the input was judged.")
    for note in report.not_checked:
        lines.append(f"- {note.subject} · {note.check}: {note.reason}")
    lines += ["",
              "Register rules: every comparison is against the "
              "flyer price in force at that store on that date, "
              "never against the regular price; a record the "
              "flyer cannot price is listed as not checked "
              "rather than flagged; a correction counts only "
              "when a later record proves it; undercharge "
              "dollars are noted apart and never enter the "
              "overcharge or claim figures; a claim paid with "
              "no mismatch in the records is flagged for human "
              "review, never accused. Pricing, promotion and "
              "assortment decisions stay with the retailer, "
              "never with the register."]
    return "\n".join(lines) + "\n"


def chase_markdown(report: ChainReport, run_date: date) -> str:
    due = report.chase_due(run_date)
    lines = [
        f"# Correction chase list (draft): {report.chain}",
        f"Dated: {run_date.isoformat()} · Internal draft for one "
        f"human approval · Items due a chase: {len(due)}",
        "",
        "One entry per uncured tag mismatch and open exposure "
        "past the correction window, grouped by store. Tick "
        "the box to approve the chase; nothing on this list "
        "has been sent anywhere.",
        "",
    ]
    if not due:
        lines.append("- No chases due: no open item is past the "
                     "correction window.")
    current_store = None
    for store, flag, stage, label, days in due:
        if store != current_store:
            current_store = store
            lines += ["", f"## {store}"]
        lines.append(
            f"- [ ] **{flag.sku}** · {flag.label} · "
            f"{_money(flag.dollars)} · opened "
            f"{_day(flag.opened)} ({days} day(s) ago) · stage "
            f"{stage}: {label}")
        lines.append(f"  - Action: {CHASE_ACTIONS[stage]}")
        lines.append(
            f"  - Wording (EN): \""
            + CHASE_WORDING[stage]["EN"].format(
                store=store, label=flag.label, sku=flag.sku,
                opened=_day(flag.opened)) + "\"")
    if due:
        store, flag, stage, label, days = due[0]
        lines += [
            "",
            "---",
            "",
            "## Section en français: brouillon interne",
            "",
            "Formulation suggérée (FR) : « "
            + CHASE_WORDING[stage]["FR"].format(
                store=store, label=flag.label, sku=flag.sku,
                opened=_day(flag.opened))
            + " » Ce document est un brouillon interne; rien "
              "n'a été envoyé.",
            "",
            "## Sección en español: borrador interno",
            "",
            "Redacción sugerida (ES): \""
            + CHASE_WORDING[stage]["ES"].format(
                store=store, label=flag.label, sku=flag.sku,
                opened=_day(flag.opened))
            + "\" Este documento es un borrador interno; no se "
              "ha enviado nada.",
        ]
    return "\n".join(lines) + "\n"


def write_outputs(report: ChainReport, out_dir: Path,
                  run_date: date) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = slugify(report.chain)
    stamp = run_date.isoformat()
    paths = []
    md = out_dir / f"register-{slug}-{stamp}.md"
    md.write_text(register_markdown(report, run_date),
                  encoding="utf-8")
    paths.append(md)
    js = out_dir / f"register-{slug}-{stamp}.json"
    js.write_text(json.dumps(register_dict(report, run_date),
                             indent=2, ensure_ascii=False),
                  encoding="utf-8")
    paths.append(js)
    chase = out_dir / f"chase-{slug}-{stamp}.md"
    chase.write_text(chase_markdown(report, run_date),
                     encoding="utf-8")
    paths.append(chase)
    return paths
