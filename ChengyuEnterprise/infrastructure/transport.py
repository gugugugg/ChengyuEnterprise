"""同机工作台和服务共用的站点。"""

from __future__ import annotations

import http.server
import json
import logging
import mimetypes
import re
import sqlite3
import urllib.parse

from infrastructure.runtime import BusinessError, ROOT, encode

routes = {'GET': [], 'POST': []}
log = logging.getLogger('station')

mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('image/svg+xml', '.svg')


def route(method, pattern):
    def register(target):
        expr = re.sub(r'<(\w+)>', r'(?P<\1>[^/]+)', pattern)
        routes[method].append((re.compile(expr), target))
        return target
    return register


def get(pattern):
    return route('GET', pattern)


def post(pattern):
    return route('POST', pattern)


def current_handler(verb, path):
    for expr, handler in routes[verb]:
        match = expr.fullmatch(path)
        if match is not None:
            return handler, match.groupdict()
    raise BusinessError('工作台没有该功能', 404)


def load_services():
    from services.roster import collections as gate_readings
    from services.placards import workshop as rail_control
    from services.placards import courier as rack_transfer, press as label_room, survey as shelf_survey
    from services.placards import rack as shelf_rails, rates as shelf_rates, orders as panel_orders
    from services.film import shelf as record_store, exposure as issue_films, reader as film_reader
    from services.film import indexer as film_delivery, storage as film_storage, counting as film_counting
    from services.film import perforation as duplication
    from services.film import inspection as film_review, bindery as film_jobs, booklet as archive_books
    from services.film import circulation as reading_room, counter as film_counter
    from services.assistance import clearing as joint_bills
    from services.assistance import inspection as return_inspection, remittance as return_mail
    from services.assistance import requests as joint_returns
    from services.assistance import links as joint_service, lookup as joint_lookup
    from services.balancing import printout as balance_print
    from services.balancing import cases as settlement_cases, followup as settlement_followup
    from services.balancing import catalogue as reconciliation_tables, series as proofs_issued, policies as tolerances
    from services.handoff import registry as district, capture as handoff_capture, mail as district_mail, desk as district_office
    from services.switchover import surveys, remedy
    from services.switchover import inbox, install as pack_install, reading, pilots, selection as trial_selection
    from services.transition import booklets, exchange as legacy_sheets, counter as master_records
    from services.international import rates, statements, quotefile, promises, group, planning, drawer, cashier, cashroom, clearing, calendar as bank_calendar
    from services.international import partners, intercompany, netting, exposure
    from services.archives import intake, transmit
    from services.concessions import letters as tenant_letters, invoices as tenant_papers, analysis as joint_performance
    from services.concessions import exchange as mall_exchange, volumes as mall_volumes
    from services.concessions import cash as tenant_cash, instructions as tenant_instructions, receipts as bank_advice
    from services.concessions import payables, closing as mall_closing, adjustments as mall_fees, rent as mall_rent
    from services.concessions import office as concourse, tenancy, agreements, handover as mall_handover, posting as mall_sales, daily as mall_day
    from services.forms import layouts as form_layouts, editions, proofs, circulation
    from services.merchandise import baskets as merchandising_baskets, floor, displays, assortment, review as selection_review, targets, scorecard
    from services.roster import calendar as work_dates, people, patterns, leave, planning as staffing, exchange as swaps, clocking, timecards, pay, traffic, output as productivity, workload
    from services.inbound import office as dock, diary, capacity, handling, turnaround
    from services.planning import rules, demand, reviews, release, testing, alternatives
    from services.reporting import sales, inventory, movement, network as network_report, clients, loyalty, campaigns as campaign_report
    from services.retail import catalog, counter, trade
    from services.replication import station, pricefeed, crosswalk, stockcopy, courier, mail
    from services.delivery import locations, fleet, waybills, routing, rounds, driver, exceptions, settlement as freight, readings
    from services.work import queue, calendar, callbacks, documents, interchange, reconciliation
    from services.commerce import offers, gateway, postings, mirror, baskets, aftercare, pickplan, waves, picking, sorting, lockers, pickup, callboard
    from services.devices import registry, scales, reader, printer, terminal
    from services.finance import accounts, journal, closing, invoices, settlement, expense, concessions
    from services.membership import profiles, points, wallet, relationships, awards, insights, cardbay
    from services.marketing import campaigns, segments
    from services.orders import returns, history, overview, desk
    from services.stock import inquiry, transfer, cycle, quality, reservations
    from services.purchasing import vendors, ordering, receipt, performance, invitations, selection, awards as bid_awards


def frontend():
    modern = ROOT / 'applications' / 'dist'
    if (modern / 'index.html').is_file():
        return modern
    return ROOT / 'applications' / 'public'


class WorkstationHandler(http.server.SimpleHTTPRequestHandler):
    server_version = 'ChengyuStation/1'
    protocol_version = 'HTTP/1.1'

    def __init__(self, *args, **kw):
        super().__init__(*args, directory=str(frontend()), **kw)

    def log_message(self, fmt, *args):
        log.debug(fmt, *args)

    def send_result(self, status, obj):
        body = encode(obj).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def dispatch(self):
        url = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(url.path)[4:].rstrip('/') or '/'
        query = urllib.parse.parse_qs(url.query)
        data = {name: val[-1] for name, val in query.items()}
        try:
            if self.command == 'POST':
                size = int(self.headers.get('Content-Length', 0))
                if size:
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body, dict):
                        raise BusinessError('业务参数须为一个对象')
                    data.update(body)
            result = self.server.site.dispatch(self.command, path, data)
        except BusinessError as ex:
            self.send_result(ex.status, {'error': str(ex)})
        except sqlite3.IntegrityError as ex:
            log.info('业务记录冲突 %s %s', path, ex)
            self.send_result(409, {'error': '业务记录重复或仍被其他单据引用'})
        except (ValueError, KeyError) as ex:
            self.send_result(400, {'error': '请检查输入的业务字段 ' + str(ex)})
        except Exception:
            log.exception('服务未完成请求 %s', path)
            self.send_result(500, {'error': '操作未完成，请核对站点日志'})
        else:
            self.send_result(200, {'data': result})

    def do_GET(self):
        if self.path.startswith('/api/'):
            self.dispatch()
            return
        if self.path == '/' and not (frontend() / 'index.html').is_file():
            self.path = '/legacy/index.html'
        super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/'):
            self.dispatch()
        else:
            self.send_error(404)


class Workstation(http.server.ThreadingHTTPServer):
    def __init__(self, port, site):
        self.site = site
        super().__init__(('127.0.0.1', port), WorkstationHandler)
        self.timeout = 0.4

    def run(self):
        while not (self.site.stop_file.exists() or self.site.stop_event.is_set()):
            self.handle_request()
