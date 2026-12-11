"""Measure the sheet agents and optionally export a diagnostic trace as JSON."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bauen import __version__
from bauen.reading_agents import analyze
from bauen.storage import digest
from bauen.text_validation import default_rules


def counts(rows):
    return dict(sorted(Counter(row['rule']['code'] for row in rows).items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--page', type=int, default=1, help='Página começando em 1')
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--trace', action='store_true', help='Incluir candidatos e motivos de revisão')
    args = parser.parse_args()
    if args.page < 1 or args.runs < 1:
        parser.error('Página e número de execuções devem ser positivos.')

    times, stages = [], []
    rules = default_rules()
    results_agree = True
    for _ in range(args.runs):
        start = perf_counter()
        result = analyze(args.pdf, args.page - 1, [], rules, [], {}, diagnostics=True)
        times.append(perf_counter() - start)
        diagnostics = result.pop('diagnostics')
        stages.append(diagnostics['stage_seconds'])
        if len(times) == 1:
            first = result
        results_agree &= result == first

    report = dict(version=__version__, platform=platform.platform(), python=platform.python_version(),
                  pymupdf=version('PyMuPDF'), pdf=args.pdf.name, sha256=digest(args.pdf),
                  page=args.page, runs=args.runs, seconds=times, median_seconds=median(times),
                  p95_seconds=sorted(times)[math.ceil(.95 * len(times)) - 1],
                  stage_medians_seconds={key: median(run[key] for run in stages) for key in stages[0]},
                  consistent=results_agree, eligible_by_code=counts(result['validated']),
                  review_by_code=counts(result['review']),
                  alerts={alert['name']: len(alert['points']) for alert in result['alerts']},
                  coverage=diagnostics['coverage'])
    if args.trace:
        report['result'] = result
        report['trace'] = diagnostics
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
