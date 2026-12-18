"""Command-line entry point."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path

from rrlint import __version__


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def cmd_corpus_index(args: argparse.Namespace) -> int:
    from rrlint import corpus
    from rrlint.http import Fetcher, FetchError

    fetcher = Fetcher(Path(args.cache), min_interval=args.interval)
    # Read every listing before writing any index, so a failed run leaves data/ as it was.
    indexes = []
    for org in args.org:
        for kind in args.kind:
            try:
                rows = corpus.build_index(fetcher, org, kind, log=_log)
            except FetchError as exc:
                _log(
                    f"error: could not read the CFTC {org} {kind} listing at {exc.url} ({exc}). "
                    "`rrlint corpus index` needs network access to www.cftc.gov; "
                    "no index file was written."
                )
                return 1
            indexes.append((corpus.index_path(org, kind, Path(args.data)), rows))
    for path, rows in indexes:
        corpus.write_jsonl(path, (r.to_dict() for r in rows))
        _log(f"wrote {len(rows)} rows to {path}")
    _log(f"network requests: {fetcher.network_requests}")
    return 0


def cmd_corpus_sample(args: argparse.Namespace) -> int:
    from rrlint import corpus

    data = Path(args.data)
    sample = {}
    for (org, kind), n in corpus.SAMPLE_SIZES.items():
        rows = corpus.load_index(org, kind, data)
        sample[f"{org}-{kind}"] = corpus.stratified_sample(rows, n, seed=args.seed)
    out = data / "sample.json"
    out.write_text(json.dumps({"seed": args.seed, "filings": sample}, indent=1) + "\n")
    _log(f"wrote {sum(len(v) for v in sample.values())} filing IDs to {out}")
    return 0


def cmd_corpus_fetch(args: argparse.Namespace) -> int:
    from rrlint import corpus
    from rrlint.http import Fetcher

    data = Path(args.data)
    fetcher = Fetcher(Path(args.cache), min_interval=args.interval)
    targets: list[tuple[str, str, int]] = []
    recorded: dict[tuple[str, str, int], list[dict]] = {}
    if args.recorded:
        for d in corpus.read_jsonl(data / "documents.jsonl"):
            key = (d["org"], d["kind"], d["filing_id"])
            if key not in recorded:
                recorded[key] = []
                targets.append(key)
            recorded[key].append(d)
    elif args.ids:
        for spec in args.ids:
            org, kind, filing_id = spec.split(":")
            targets.append((org, kind, int(filing_id)))
    else:
        sample = json.loads((data / "sample.json").read_text())["filings"]
        for key, ids in sample.items():
            org, kind = key.split("-")
            targets.extend((org, kind, i) for i in ids)
    path = data / "documents.jsonl"
    failed = 0
    problems: list[str] = []
    for n, (org, kind, filing_id) in enumerate(targets, 1):
        try:
            records = corpus.fetch_filing(fetcher, kind, org, filing_id)
        except OSError as exc:  # network errors: report and continue
            _log(f"{org} {kind} {filing_id}: failed ({exc})")
            failed += 1
            continue
        if args.recorded:
            records, found = corpus.check_recorded(records, recorded[(org, kind, filing_id)])
            for problem in found:
                _log(f"{org} {kind} {filing_id}: {problem}")
            problems.extend(found)
        corpus.merge_documents(path, records)
        if n % 10 == 0 or n == len(targets):
            _log(f"{n}/{len(targets)} filings; network requests {fetcher.network_requests}")
    if args.recorded and (failed or problems):
        _log(
            f"error: {len(problems)} documents differ from {path} and {failed} filings "
            f"could not be fetched; mismatched rows were left as committed. A changed file "
            f"stays in {fetcher.cache_dir}; delete it there to download it again."
        )
        return 1
    return 0


def cmd_corpus_stats(args: argparse.Namespace) -> int:
    from rrlint.report_corpus import corpus_markdown

    text = corpus_markdown(Path(args.data))
    if args.out:
        Path(args.out).write_text(text)
        _log(f"wrote {args.out}")
    else:
        print(text)
    return 0


def cmd_corpus_redlines(args: argparse.Namespace) -> int:
    """Check each downloaded redline against the clean terms filed with it."""
    from collections import defaultdict

    from rrlint.corpus import cached_text, local_pdf, read_jsonl
    from rrlint.http import Fetcher
    from rrlint.pdf import check_redline, redline

    fetcher = Fetcher(Path(args.cache))
    docs = defaultdict(dict)
    for d in read_jsonl(Path(args.data) / "documents.jsonl"):
        if d["kind"] == "amendments":
            docs[(d["org"], d["filing_id"])].setdefault(d["role"], d["url"])
    results = []
    for (org, filing_id), roles in sorted(docs.items()):
        if "redline" not in roles or "terms" not in roles:
            continue
        clean = cached_text(fetcher, roles["terms"])
        segments = redline(local_pdf(fetcher, roles["redline"]))
        check = check_redline(segments, clean)
        results.append(
            {
                "org": org,
                "filing_id": filing_id,
                "agrees": check.agrees,
                "new_coverage": round(check.new_coverage, 4),
                "old_coverage": round(check.old_coverage, 4),
                "deleted_words": check.deleted_words,
                "inserted_words": check.inserted_words,
            }
        )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1) + "\n")
    agree = sum(r["agrees"] for r in results)
    print(f"{agree}/{len(results)} redlines agree with the clean filing; details in {out}")
    return 0


def cmd_corpus_extract(args: argparse.Namespace) -> int:
    """Extract text from every downloaded terms document and record what was found."""
    import logging

    from rrlint.corpus import cached_text, read_jsonl, write_jsonl
    from rrlint.http import Fetcher
    from rrlint.sections import terms_region, terms_sections

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    fetcher = Fetcher(Path(args.cache))
    rows = []
    docs = [d for d in read_jsonl(Path(args.data) / "documents.jsonl") if d["role"] == "terms"]
    for n, d in enumerate(docs, 1):
        text = cached_text(fetcher, d["url"])
        has_text = len(text.strip()) >= 200
        rows.append(
            {
                "org": d["org"],
                "filing_id": d["filing_id"],
                "url": d["url"],
                "chars": len(text),
                "text_layer": has_text,
                "appendix_a": terms_region(text)[0] > 0,
                "sections": len(terms_sections(text)) if has_text else 0,
            }
        )
        if n % 50 == 0:
            _log(f"{n}/{len(docs)}")
    write_jsonl(Path(args.data) / "document-text.jsonl", rows)
    no_text = sum(not r["text_layer"] for r in rows)
    print(f"{len(rows)} terms documents; {no_text} have no text layer")
    return 0


def resolve_document(spec: str, data: Path, cache: Path, role: str = "terms") -> Path:
    """A PDF path, or ``ORG:FILING_ID`` looked up in data/documents.jsonl."""
    if Path(spec).exists():
        return Path(spec)
    from rrlint.corpus import cached_pdf, read_jsonl
    from rrlint.http import Fetcher

    org, _, filing_id = spec.partition(":")
    for d in read_jsonl(data / "documents.jsonl"):
        if d["org"] == org and str(d["filing_id"]) == filing_id and d["role"] == role:
            return cached_pdf(Fetcher(cache), d["url"])
    raise SystemExit(f"no {role} document for {spec} in {data / 'documents.jsonl'}")


def cmd_text(args: argparse.Namespace) -> int:
    from rrlint.pdf import pdf_text
    from rrlint.sections import terms_sections

    text = pdf_text(resolve_document(args.pdf, Path(args.data), Path(args.cache)))
    if args.sections:
        for s in terms_sections(text):
            print(f"[{s.label}] {s.text}\n")
    else:
        print(text)
    return 0


def cmd_gold_select(args: argparse.Namespace) -> int:
    from collections import Counter

    from rrlint.corpus import write_jsonl
    from rrlint.gold import candidates, select

    selection = select(candidates(Path(args.data)), seed=args.seed)
    out = Path(args.out)
    write_jsonl(out, selection)
    counts = Counter((s["org"], s["split"]) for s in selection)
    print(f"wrote {len(selection)} filings to {out}: {dict(sorted(counts.items()))}")
    return 0


def cmd_eval_extraction(args: argparse.Namespace) -> int:
    from rrlint.evaluate import evaluate, markdown, write

    result = evaluate(
        Path(args.labels), Path(args.data), Path(args.cache), args.split, args.reviewed
    )
    suffix = "-reviewed" if args.reviewed else ""
    write(result, Path(args.out or f"results/extraction-{args.split}{suffix}.json"))
    print(markdown(result, pending_review=args.split == "test"))
    return 0


def _read_rule(spec: str, data: Path, cache: Path) -> str:
    """Rule text from a .txt file, a PDF, or ORG:FILING_ID; '-' reads standard input."""
    if spec == "-":
        return sys.stdin.read()
    path = Path(spec)
    if path.exists() and path.suffix.lower() != ".pdf":
        return path.read_text()
    from rrlint.pdf import pdf_text

    return pdf_text(resolve_document(spec, data, cache))


def cmd_check(args: argparse.Namespace) -> int:
    from rrlint.card import card
    from rrlint.lint import lint

    text = _read_rule(args.rule, Path(args.data), Path(args.cache))
    spec, findings = lint(text)
    if args.json:
        print(
            json.dumps(
                {"spec": spec.to_dict(), "findings": [f.to_dict() for f in findings]},
                indent=1,
                ensure_ascii=False,
            )
        )
    elif args.card:
        first_sentence = re.split(r"(?<=[.?!])\s", " ".join(text.split()), maxsplit=1)[0]
        print(card(spec, findings, title=first_sentence[:160]))
    else:
        for f in findings:
            where = ""
            if f.span:
                snippet = " ".join(text[f.span.start : f.span.end].split())[:60]
                where = f'  [at "{snippet}"]'
            print(f"{f.severity:5} {f.rule} {f.message}{where}")
        counts = {s: sum(f.severity == s for f in findings) for s in ("error", "warn", "info")}
        print(f"{counts['error']} errors, {counts['warn']} warnings, {counts['info']} notes")
    return 1 if any(f.severity == "error" for f in findings) else 0


def cmd_diff(args: argparse.Namespace) -> int:
    from rrlint.diff import diff

    a = _read_rule(args.a, Path(args.data), Path(args.cache))
    b = _read_rule(args.b, Path(args.data), Path(args.cache))
    result = diff(a, b)
    if args.json:
        print(json.dumps(result.to_dict(), indent=1, ensure_ascii=False))
        return 0
    print(f"verdict: {result.verdict.replace('_', ' ')}")
    for d in result.differences:
        print(f"\n- {d.field}: A = {d.a} | B = {d.b}\n  scenario: {d.scenario}")
    if result.undetermined:
        print(f"\nnot extracted on one side: {', '.join(result.undetermined)}")
    return 0


def cmd_eval_synthetic(args: argparse.Namespace) -> int:
    from rrlint.corpus import cached_text, read_jsonl
    from rrlint.eval_pairs import run, synthetic_table
    from rrlint.http import Fetcher

    fetcher = Fetcher(Path(args.cache))
    urls = {
        (d["org"], d["filing_id"]): d["url"]
        for d in read_jsonl(Path(args.data) / "documents.jsonl")
        if d["role"] == "terms"
    }
    texts = {
        f"{r['org']}:{r['filing_id']}": cached_text(fetcher, urls[(r["org"], r["filing_id"])])
        for r in read_jsonl(Path(args.selection))
    }
    result = run(texts)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n")
    for line in synthetic_table(result):
        print(line)
    return 0


def cmd_eval_false_alarms(args: argparse.Namespace) -> int:
    import hashlib

    from rrlint.corpus import cached_text, read_jsonl, write_jsonl
    from rrlint.eval_lint import format_judgements, judgement_summary, precision_sample, stats
    from rrlint.http import Fetcher

    data = Path(args.data)
    fetcher = Fetcher(Path(args.cache))
    gold = {(r["org"], r["filing_id"]) for r in read_jsonl(Path(args.selection))}
    sample = json.loads((data / "sample.json").read_text())["filings"]
    in_sample = {
        (k.split("-")[0], i) for k, ids in sample.items() if k.endswith("products") for i in ids
    }
    usable = {
        (t["org"], t["filing_id"]): t["url"]
        for t in read_jsonl(data / "document-text.jsonl")
        if t["text_layer"]
    }
    pool = sorted(
        (k for k in in_sample if k in usable and k not in gold),
        key=lambda k: hashlib.sha256(f"fa:{k[0]}:{k[1]}".encode()).hexdigest(),
    )[: args.n]
    texts = {f"{o}:{i}": cached_text(fetcher, usable[(o, i)]) for o, i in pool}
    summary, findings = stats(texts)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + "\n")
    sample_path = Path(args.sample_out)
    if not sample_path.exists():  # never overwrite judgements already made
        rows = [{**f, "judgement": None, "note": ""} for f in precision_sample(findings)]
        write_jsonl(sample_path, rows)
    print(json.dumps({k: v for k, v in summary.items() if k != "rules"}))
    for rule, r in summary["rules"].items():
        print(rule, r)
    for line in format_judgements(judgement_summary(read_jsonl(sample_path)), str(sample_path)):
        print(line)
    return 0


def cmd_eval_pairs(args: argparse.Namespace) -> int:
    from rrlint.corpus import cached_text, read_jsonl
    from rrlint.eval_pairs import real_pairs
    from rrlint.http import Fetcher

    fetcher = Fetcher(Path(args.cache))
    urls = {
        (d["org"], d["filing_id"]): d["url"]
        for d in read_jsonl(Path(args.data) / "documents.jsonl")
        if d["role"] == "terms"
    }
    labels = read_jsonl(Path(args.labels))
    keys = {("QCEX", r["pmus"]) for r in labels} | {("KEX", r["kalshi"]) for r in labels}
    texts = {k: cached_text(fetcher, urls[k]) for k in keys if k in urls}
    result = real_pairs(labels, texts)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n")
    print(f"{result['pairs_scored']} pairs; verdicts {result['verdicts']} (pending author review)")
    print("| Field | Precision | Recall | Differ (labelled) |")
    print("| --- | --- | --- | --- |")
    for f, r in result["fields"].items():
        print(f"| {f} | {r['precision']} | {r['recall']} | {r['tp'] + r['fn']} |")
    a = result["all_fields"]
    print(f"| all six | {a['precision']} | {a['recall']} | {a['tp'] + a['fn']} |")
    return 0


def cmd_eval_disputes(args: argparse.Namespace) -> int:
    from rrlint.corpus import read_jsonl
    from rrlint.eval_disputes import evaluate
    from rrlint.pdf import pdf_text

    data, cache = Path(args.data), Path(args.cache)

    def text_for(case: dict) -> str | None:
        if case["text_kind"] == "filing":
            return pdf_text(resolve_document(case["ref"], data, cache))
        return case["text"]

    result = evaluate(read_jsonl(Path(args.cases)), text_for)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1) + "\n")
    o, x = result["overall"], result["excluding_vague_only_cases"]
    print(
        f"recall {o['recalled']}/{o['cases']}; without vague-predicate matches "
        f"{x['recalled']}/{x['cases']} (labels pending author review)"
    )
    for kind, r in result["by_text_kind"].items():
        print(f"  {kind}: {r['recalled']}/{r['cases']}")
    for label, r in result["by_mechanism"].items():
        print(f"  {label}: flagged in {r['flagged']} of {r['cases']} cases")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    import logging

    from rrlint.report import write_report

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    md, page = write_report(Path(args.data), Path(args.cache), Path(args.out))
    print(f"wrote {md} and {page}")
    return 0


def cmd_review_sheet(args: argparse.Namespace) -> int:
    import logging

    from rrlint.corpus import cached_text, read_jsonl
    from rrlint.http import Fetcher
    from rrlint.review import SECTIONS, build_items, label_hashes, payload, render_html

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    root = Path(args.root)
    fetcher = Fetcher(Path(args.cache), min_interval=args.interval)
    docs = {
        f"{d['org']}:{d['filing_id']}": {
            "file": d["url"].rsplit("/", 1)[-1],
            "url": d["url"],
            "sha256": d["sha256"],
            "text": None,
        }
        for d in read_jsonl(Path(args.data) / "documents.jsonl")
        if d["role"] == "terms"
    }
    missing: list[str] = []

    def text_for(ref: str) -> str | None:
        doc = docs.get(ref)
        if doc is None:
            missing.append(ref)
            return None
        if doc["text"] is None:
            if args.offline and not fetcher.is_cached(doc["url"]):
                missing.append(ref)
                return None
            doc["text"] = cached_text(fetcher, doc["url"])
        return doc["text"]

    hide = set(SECTIONS) & set(args.hide_engine)
    items = build_items(root, text_for)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html(payload(items, docs, label_hashes(root), hide)))
    fields = sum(len(it["fields"]) for it in items)
    print(f"wrote {out}: {len(items)} items, {fields} fields to review")
    if missing:
        print(f"no text for {len(set(missing))} filings: {', '.join(sorted(set(missing)))}")
    return 0


def cmd_review_compare(args: argparse.Namespace) -> int:
    from rrlint.review import build_items, compare, label_hashes, read_export, report_markdown

    root = Path(args.root)
    report = compare(read_export(Path(args.export)), build_items(root), label_hashes(root))
    md = report_markdown(report)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md)
        print(f"wrote {out}")
    else:
        print(md, end="")
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rrlint",
        description="Lint and compare event-contract resolution rules.",
    )
    parser.add_argument("--version", action="version", version=f"rrlint {__version__}")
    sub = parser.add_subparsers(dest="command")

    corpus = sub.add_parser("corpus", help="build the CFTC filing corpus")
    corpus_sub = corpus.add_subparsers(dest="corpus_command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data", default="data", help="committed metadata directory")
    common.add_argument("--cache", default="cache", help="download cache (git-ignored)")
    common.add_argument("--interval", type=float, default=2.0, help="seconds between requests")

    p = corpus_sub.add_parser("index", parents=[common], help="index the listing pages")
    p.add_argument("--org", nargs="+", default=["KEX", "QCEX"])
    p.add_argument("--kind", nargs="+", default=["products", "amendments"])
    p.set_defaults(func=cmd_corpus_index)

    p = corpus_sub.add_parser("sample", parents=[common], help="draw the stratified sample")
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_corpus_sample)

    p = corpus_sub.add_parser("fetch", parents=[common], help="download sampled documents")
    p.add_argument("--ids", nargs="*", help="ORG:KIND:ID instead of the sample")
    p.add_argument(
        "--recorded",
        action="store_true",
        help="every filing in data/documents.jsonl, checked against its SHA-256",
    )
    p.set_defaults(func=cmd_corpus_fetch)

    p = corpus_sub.add_parser("stats", parents=[common], help="summarize the corpus")
    p.add_argument("--out", help="write Markdown here instead of stdout")
    p.set_defaults(func=cmd_corpus_stats)

    p = corpus_sub.add_parser("redlines", parents=[common], help="validate redline parsing")
    p.add_argument("--out", default="results/redline-check.json")
    p.set_defaults(func=cmd_corpus_redlines)

    p = corpus_sub.add_parser("extract", parents=[common], help="extract text of terms PDFs")
    p.set_defaults(func=cmd_corpus_extract)

    gold = sub.add_parser("gold", help="gold set for the extraction evaluation")
    gold_sub = gold.add_subparsers(dest="gold_command", required=True)
    p = gold_sub.add_parser("select", parents=[common], help="pick and split the gold set")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="eval/gold/selection.jsonl")
    p.set_defaults(func=cmd_gold_select)

    p = sub.add_parser("check", parents=[common], help="lint one rule")
    p.add_argument("rule", help="a .txt or .pdf file, ORG:FILING_ID, or - for standard input")
    p.add_argument("--card", action="store_true", help="plain-English card instead of findings")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("diff", parents=[common], help="compare two rules")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_diff)

    p = sub.add_parser("report", parents=[common], help="corpus report (Markdown and HTML)")
    p.add_argument("--out", default="docs")
    p.set_defaults(func=cmd_report)

    ev = sub.add_parser("eval", help="evaluations")
    ev_sub = ev.add_subparsers(dest="eval_command", required=True)
    p = ev_sub.add_parser("extraction", parents=[common], help="score extraction on gold labels")
    p.add_argument("--split", choices=["dev", "test"], default="dev")
    p.add_argument("--labels", default="eval/gold/labels.jsonl")
    p.add_argument("--out")
    p.add_argument(
        "--reviewed",
        action="store_true",
        help="score only filings with a review record, skipping fields it left unclear",
    )
    p.set_defaults(func=cmd_eval_extraction)

    p = ev_sub.add_parser("synthetic", parents=[common], help="diff on one-field edits")
    p.add_argument("--selection", default="eval/gold/selection.jsonl")
    p.add_argument("--out", default="results/diff-synthetic.json")
    p.set_defaults(func=cmd_eval_synthetic)

    p = ev_sub.add_parser("false-alarms", parents=[common], help="lint undisputed filings")
    p.add_argument("--n", type=int, default=200)
    p.add_argument("--selection", default="eval/gold/selection.jsonl")
    p.add_argument("--out", default="results/false-alarms.json")
    p.add_argument("--sample-out", default="eval/false-alarms/sample.jsonl")
    p.set_defaults(func=cmd_eval_false_alarms)

    p = ev_sub.add_parser("pairs", parents=[common], help="diff on real cross-venue pairs")
    p.add_argument("--labels", default="eval/pairs/labels.jsonl")
    p.add_argument("--out", default="results/diff-pairs.json")
    p.set_defaults(func=cmd_eval_pairs)

    p = ev_sub.add_parser("disputes", parents=[common], help="recall on dispute cases")
    p.add_argument("--cases", default="eval/disputes/cases.jsonl")
    p.add_argument("--out", default="results/dispute-recall.json")
    p.set_defaults(func=cmd_eval_disputes)

    p = sub.add_parser("text", parents=[common], help="print the text of a filing PDF")
    p.add_argument("pdf", help="a PDF path, or ORG:FILING_ID from data/documents.jsonl")
    p.add_argument("--sections", action="store_true", help="split into labelled sections")
    p.set_defaults(func=cmd_text)

    review = sub.add_parser("review", help="worksheet for reviewing the draft labels")
    review_sub = review.add_subparsers(dest="review_command", required=True)
    p = review_sub.add_parser("sheet", parents=[common], help="write the HTML review worksheet")
    p.add_argument("--root", default=".", help="repository root holding eval/ and README.md")
    p.add_argument("--out", default="cache/review/worksheet.html")
    p.add_argument("--offline", action="store_true", help="use cached filings only")
    p.add_argument(
        "--hide-engine",
        nargs="*",
        default=["gold"],
        metavar="SECTION",
        help="sections whose extractor output stays hidden until a conclusion is recorded "
        "(gold, disputes, pairs, false_alarms, readme; default: gold; none: give no value)",
    )
    p.set_defaults(func=cmd_review_sheet)
    p = review_sub.add_parser("compare", help="compare an exported review with the draft labels")
    p.add_argument("export", help="JSON or CSV exported from the worksheet")
    p.add_argument("--root", default=".")
    p.add_argument("--out", help="write the Markdown report here instead of stdout")
    p.add_argument("--json", help="also write the report as JSON here")
    p.set_defaults(func=cmd_review_compare)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    from rrlint.corpus import MissingCacheError, UnreadablePdfError

    try:
        return args.func(args)
    except MissingCacheError as exc:
        _log(f"error: {exc}")
        return 1
    except UnreadablePdfError as exc:
        advice = ""
        cache = getattr(args, "cache", None)
        if cache and exc.path.resolve().is_relative_to(Path(cache).resolve()):
            advice = (
                " It is in the download cache: delete it and run "
                "`rrlint corpus fetch --recorded` to download it again."
            )
        _log(f"error: {exc}{advice}")
        return 1
