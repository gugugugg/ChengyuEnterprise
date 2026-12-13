"""澄屿工作台入口。"""

import argparse
import logging
import os
from pathlib import Path
import sys
import webbrowser

from infrastructure.runtime import Clock, ROOT, Site
from infrastructure.transport import Workstation, load_services


def options():
    args = argparse.ArgumentParser(description='澄屿商业系统')
    args.add_argument('--data-dir', type=Path)
    args.add_argument('--profile', choices=['sample', 'full'], default='sample')
    args.add_argument('--port', type=int, default=7610)
    args.add_argument('--clock', help='指定工作时钟的起点，ISO 日期时间')
    args.add_argument('--stop', action='store_true', help='结束该工作目录中的站点')
    args.add_argument('--open', action='store_true', help='打开浏览器')
    args.add_argument('--local-only', action='store_true', help='门店单机模式，不启动区域订货中心')
    return args.parse_args()


def main():
    args = options()
    default = ROOT / ('var-full' if args.profile == 'full' else 'var')
    site = Site(args.data_dir or default, args.profile, Clock(args.clock))
    if args.stop:
        if site.pid_file.exists():
            site.stop_file.touch()
        return
    site.configure_process()
    load_services()
    logfile = site.directory / 'station.log'
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(name)s %(levelname)s %(message)s',
        handlers=[logging.FileHandler(logfile, encoding='utf-8'), logging.StreamHandler()],
    )
    with Workstation(args.port, site) as server:
        site.stop_file.unlink(missing_ok=True)
        site.pid_file.write_text(str(os.getpid()), encoding='ascii')
        try:
            site.initialize()
            if not args.local_only:
                site.open_office()
            site.open_scheduler()
            address = 'http://127.0.0.1:%s/' % server.server_port
            logging.info('澄屿工作台 %s', address)
            if args.open:
                webbrowser.open(address)
            server.run()
        except KeyboardInterrupt:
            logging.info('正在结束营业站点')
        finally:
            site.close()
            site.pid_file.unlink(missing_ok=True)
            site.stop_file.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
