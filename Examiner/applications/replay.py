"""执行应用侧工作流，向裁判交付逐个观察点的 JSONL。"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

from workstation import CASES, new_workspace, run_case, server
import audit_legacy
import audit_inventory
import audit_club
import audit_trading
import audit_online
import audit_station
import audit_reports
import audit_pos


def arguments():
    parser = argparse.ArgumentParser(description='应用侧的营业回放')
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--jsonl',type=Path,required=True)
    parser.add_argument('--gen',type=int)
    parser.add_argument('--id',nargs='+',dest='keys')
    return parser.parse_args()


def main():
    args = arguments()
    records = [case for case in sorted(CASES.values(),key=lambda item:item.id)
               if (not args.gen or case.gen==args.gen) and (not args.keys or case.id in args.keys)]
    if not records:
        print('未匹配到回放项目',file=sys.stderr)
        return 2
    folder = new_workspace()
    project = args.project.resolve()
    regional = any(case.gen in (6,7) or case.name.startswith('线上') for case in records)
    args.jsonl.parent.mkdir(parents=True,exist_ok=True)
    print('界面证据',folder,flush=True)
    with args.jsonl.open('w',encoding='utf-8') as stream:
        with server(project,folder,regional) as url, sync_playwright() as play:
            browser = play.chromium.launch()
            try:
                for scenario in records:
                    run_case(browser,url,stream,scenario,folder)
            finally:
                browser.close()
        return 0 if stream.tell() else 2


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(2)
