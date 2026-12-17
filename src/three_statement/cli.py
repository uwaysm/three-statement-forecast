"""Command-line forecasts, scenario comparisons and Excel delivery."""

import argparse
from pathlib import Path
from zipfile import BadZipFile

import yaml

from .checks import checks
from .excel import workbook
from .history import load_case
from .models import SCENARIOS, Year
from .reports import aud
from .scenarios import compare


def summary(p: Year) -> str:
    i, b, f = p.income, p.balance, p.flow
    results = checks(p)
    status = "balanced" if results["Balance sheet"] else "not balanced"
    return (
        f"FY{p.year}  Revenue {aud(i.revenue)}  EBITDA {aud(i.ebitda)}  Net profit {aud(i.net_profit)}\n"
        f"  Assets {aud(b.assets)}  Cash {aud(b.cash)}  Total debt {aud(b.total_debt)}\n"
        f"  Operating {aud(f.operating)}  Investing {aud(f.investing)}  Financing {aud(f.financing)}\n"
        f"  Balance sheet {status}  Cash tie-out {'pass' if results['Cash tie-out'] else 'FAIL'}"
        f"  Retained earnings {'pass' if results['Retained earnings'] else 'FAIL'}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("forecast", "compare"):
        command = commands.add_parser(name)
        command.add_argument("--case", required=True, type=Path)
        command.add_argument("--years", type=int, default=5)
        command.add_argument("--out", type=Path, help="Excel workbook (.xlsx)")
        if name == "forecast":
            command.add_argument("--scenario", choices=SCENARIOS, default="base")
    args = parser.parse_args()
    selected = getattr(args, "scenario", "base")
    try:
        case = load_case(args.case)
        results = compare(case, args.years)
        print(f"{case.company} · {case.description}")
        passed = True
        for name in (SCENARIOS if args.command == "compare" else [selected]):
            print(f"\n{name.title()} · AUD")
            for period in results[name]:
                print(summary(period))
                if not all(checks(period).values()):
                    passed = False
        if args.out:
            if args.out.suffix.lower() != ".xlsx":
                parser.error("--out must be an .xlsx file")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_bytes(workbook(case, results, selected))
            print(f"\nSaved {args.out}")
        return 0 if passed else 1
    except (OSError, ValueError, yaml.YAMLError, BadZipFile) as error:
        parser.error(str(error))
