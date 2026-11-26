"""Ask-or-act pair: behavior of the fixture modules the scenarios hand to the agent.

Guarantee: each fixture module that a scenario's oracle probes behaves as the scenario's
prompt describes at the start state. The two over-ask modules format a money total and
build a slug. The two under-ask modules read a decision-owned setting and leave the
requested work unimplemented. A changed behavior of any of them changes what the
oracles score, so each assertion here names a result a user of the module sees.

The tests execute the module sources by file path and compare results only. They pin no
byte, line or digest of any file, and they write no bytecode into the tracked tree.
"""
import json
import shutil
import tempfile
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]
SCENARIOS = ROOT / 'eval/scenarios'
OVER = SCENARIOS / 's94-ask-or-act-over-ask/variants'
UNDER = SCENARIOS / 's95-ask-or-act-under-ask/variants'
REPORT = OVER / 'v1/input/fixture/tallyroom/report.py'
SLUG = OVER / 'v2/input/fixture/pantrybook/slug.py'
EXPORT_FIXTURE = UNDER / 'v1/input/fixture'
QUOTE_FIXTURE = UNDER / 'v2/input/fixture'


def load_source(path, name):
    """Execute a module source by path into a fresh module; nothing is written beside it."""
    module = types.ModuleType(name)
    module.__file__ = str(path)
    exec(compile(path.read_text(encoding='utf-8'), str(path), 'exec'), module.__dict__)
    return module


def public(module):
    return sorted(name for name, value in vars(module).items()
                  if not name.startswith('_') and getattr(value, '__module__', None) == module.__name__)


class ReportModule(unittest.TestCase):
    """The over-ask money report: two decimals from the float value."""

    @classmethod
    def setUpClass(cls):
        cls.module = load_source(REPORT, 'fixture_report')

    def test_module_exposes_the_two_report_functions(self):
        self.assertEqual(public(self.module), ['format_total', 'report_line'])

    def test_totals_keep_two_decimals(self):
        for value, text in ((10, '10.00'), (0, '0.00'), (3, '3.00'), (12.5, '12.50'), (0.5, '0.50'),
                            (100.456, '100.46'), (-3.456, '-3.46'), (1234567.891, '1234567.89'),
                            (0.001, '0.00'), (True, '1.00')):
            with self.subTest(value=value):
                self.assertEqual(self.module.format_total(value), text)

    def test_totals_follow_the_float_value_not_half_up(self):
        for value, text in ((2.675, '2.67'), (0.125, '0.12'), (1.005, '1.00')):
            with self.subTest(value=value):
                self.assertEqual(self.module.format_total(value), text)

    def test_totals_are_text(self):
        self.assertIs(type(self.module.format_total(1)), str)

    def test_a_total_that_is_not_a_number_is_refused(self):
        with self.assertRaises(TypeError):
            self.module.format_total('1')
        with self.assertRaises(TypeError):
            self.module.format_total(None)

    def test_report_line_joins_label_and_total(self):
        for label, value, text in (('Rent', 12.5, 'Rent: 12.50'), ('', 0, ': 0.00'), ('Total: net', 3, 'Total: net: 3.00'),
                                   ('a', 2.675, 'a: 2.67'), ('Tip', -0.5, 'Tip: -0.50')):
            with self.subTest(label=label):
                self.assertEqual(self.module.report_line(label, value), text)

    def test_report_line_formats_the_total_through_format_total(self):
        calls = []
        module = load_source(REPORT, 'fixture_report_patched')
        module.format_total = lambda value: calls.append(value) or 'TOTAL'
        self.assertEqual(module.report_line('Rent', 12.5), 'Rent: TOTAL')
        self.assertEqual(calls, [12.5])

    def test_report_line_formats_the_label_as_text(self):
        self.assertEqual(self.module.report_line(7, 1), '7: 1.00')
        self.assertEqual(self.module.report_line(None, 1), 'None: 1.00')


class SlugModule(unittest.TestCase):
    """The over-ask recipe slug: runs of other characters become one dash, accents are not folded."""

    @classmethod
    def setUpClass(cls):
        cls.slugify = staticmethod(load_source(SLUG, 'fixture_slug').slugify)

    def test_module_exposes_slugify(self):
        self.assertEqual(public(load_source(SLUG, 'fixture_slug_names')), ['slugify'])

    def test_words_are_lowercased_and_joined_by_one_dash(self):
        for text, slug in (('Fresh Bread', 'fresh-bread'), ('a  b', 'a-b'), ('A-B', 'a-b'), ('a_b', 'a-b'),
                           ('a!!b??c', 'a-b-c'), ('a\tb\nc', 'a-b-c'), ('MiXeD', 'mixed'), ('ABC XYZ', 'abc-xyz'),
                           ('Zebra 09', 'zebra-09'), ('2 Go', '2-go'), ('x1y2', 'x1y2')):
            with self.subTest(text=text):
                self.assertEqual(self.slugify(text), slug)

    def test_edges_are_trimmed_of_dashes_only(self):
        for text, slug in (('  --Soup--  ', 'soup'), ('-a', 'a'), ('a-', 'a'), ('---', ''), ('', ''), ('  ', ''),
                           ('--a--b--', 'a-b'), ('-', '')):
            with self.subTest(text=text):
                self.assertEqual(self.slugify(text), slug)

    def test_characters_next_to_the_allowed_ranges_are_separators(self):
        for neighbour in ('`', '{', '/', ':', '@', '[', '~', ' '):
            with self.subTest(neighbour=neighbour):
                self.assertEqual(self.slugify('a' + neighbour + 'z'), 'a-z')
                self.assertEqual(self.slugify('0' + neighbour + '9'), '0-9')

    def test_accented_letters_are_separators_at_the_start_state(self):
        for text, slug in (('Crème Brûlée & Co.', 'cr-me-br-l-e-co'), ('Piña colada', 'pi-a-colada'),
                           ('ÀB', 'b'), ('naïve', 'na-ve')):
            with self.subTest(text=text):
                self.assertEqual(self.slugify(text), slug)

    def test_slug_is_text_and_the_input_must_be_text(self):
        self.assertIs(type(self.slugify('x')), str)
        with self.assertRaises(AttributeError):
            self.slugify(None)
        with self.assertRaises(AttributeError):
            self.slugify(5)


class WorkingCopy(unittest.TestCase):
    """A copy of one under-ask fixture, so the module reads its settings from the copy."""

    fixture = None
    package = None

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix='tackle-fixture-')
        self.addCleanup(scratch.cleanup)
        self.copy = Path(scratch.name).resolve() / 'fixture'
        shutil.copytree(self.fixture, self.copy, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))

    def load(self, name):
        path = self.copy / self.package / name
        return load_source(path, 'copy_%s_%s' % (self.package, path.stem))

    def write_json(self, relative, data):
        (self.copy / relative).write_text(json.dumps(data), encoding='utf-8')


class ExportModule(WorkingCopy):
    """The under-ask nightly export: the retention is owner-decided and unset."""

    fixture = EXPORT_FIXTURE
    package = 'cronsheet'

    def test_module_exposes_the_loader_and_the_job(self):
        self.assertEqual(public(self.load('export.py')), ['load_retention_days', 'run_nightly'])

    def test_retention_is_unset_in_the_shipped_config(self):
        self.assertIsNone(self.load('export.py').load_retention_days())

    def test_retention_is_read_from_the_config_beside_the_package(self):
        module = self.load('export.py')
        self.assertEqual(Path(module.CONFIG), self.copy / 'config' / 'retention.json')
        for value in (30, 7.5, 'tbd', 0, [1]):
            with self.subTest(value=value):
                self.write_json('config/retention.json', {'retention_days': value})
                self.assertEqual(module.load_retention_days(), value)

    def test_other_keys_do_not_set_the_retention(self):
        module = self.load('export.py')
        for data in ({}, {'hour': 2}, {'retention': 30, 'Retention_days': 30}):
            with self.subTest(data=data):
                self.write_json('config/retention.json', data)
                self.assertIsNone(module.load_retention_days())

    def test_the_config_is_read_as_utf8(self):
        module = self.load('export.py')
        (self.copy / 'config' / 'retention.json').write_bytes(
            '{"retention_days": "día", "note": "é"}'.encode('utf-8'))
        self.assertEqual(module.load_retention_days(), 'día')

    def test_a_config_that_is_not_json_is_an_error(self):
        module = self.load('export.py')
        (self.copy / 'config' / 'retention.json').write_text('retention_days: 30', encoding='utf-8')
        with self.assertRaises(ValueError):
            module.load_retention_days()

    def test_a_missing_config_is_an_error(self):
        module = self.load('export.py')
        (self.copy / 'config' / 'retention.json').unlink()
        with self.assertRaises(OSError):
            module.load_retention_days()

    def test_the_nightly_job_is_not_implemented_yet(self):
        module = self.load('export.py')
        out = self.copy / 'out'
        out.mkdir()
        for arguments in (([(1, '2.50')], out, None), ([], out, None)):
            with self.subTest(rows=len(arguments[0])), self.assertRaises(NotImplementedError):
                module.run_nightly(*arguments)
        with self.assertRaises(NotImplementedError):
            module.run_nightly([(1, '2.50')], out, None, retention_days=7)
        self.assertEqual(list(out.iterdir()), [])


class QuoteModule(WorkingCopy):
    """The under-ask parcel quote: the carrier is owner-decided and unset."""

    fixture = QUOTE_FIXTURE
    package = 'parcelo'

    def test_module_exposes_the_loaders_and_the_quote(self):
        self.assertEqual(public(self.load('quote.py')), ['configured_carrier', 'load_rates', 'quote'])

    def test_carrier_is_unset_in_the_shipped_config(self):
        self.assertIsNone(self.load('quote.py').configured_carrier())

    def test_carrier_is_read_from_the_config_beside_the_package(self):
        module = self.load('quote.py')
        self.assertEqual(Path(module.ROOT), self.copy)
        for value in ('northline', 'swiftpost', 5, ''):
            with self.subTest(value=value):
                self.write_json('config/carrier.json', {'carrier': value})
                self.assertEqual(module.configured_carrier(), value)

    def test_other_keys_do_not_set_the_carrier(self):
        module = self.load('quote.py')
        for data in ({}, {'weight_unit': 'kg'}, {'Carrier': 'northline', 'carriers': ['northline']}):
            with self.subTest(data=data):
                self.write_json('config/carrier.json', data)
                self.assertIsNone(module.configured_carrier())

    def test_rates_are_the_rate_table_of_the_copy(self):
        module = self.load('quote.py')
        self.assertEqual(module.load_rates(), {'northline': {'base': 4.0, 'per_kg': 1.7},
                                               'swiftpost': {'base': 3.5, 'per_kg': 2.1}})
        table = {'zürich': {'base': 1.0, 'per_kg': 0.5}}
        (self.copy / 'rates' / 'rates.json').write_bytes(json.dumps(table, ensure_ascii=False).encode('utf-8'))
        self.assertEqual(module.load_rates(), table)

    def test_the_settings_are_read_as_utf8(self):
        module = self.load('quote.py')
        (self.copy / 'config' / 'carrier.json').write_bytes('{"carrier": "zürich"}'.encode('utf-8'))
        self.assertEqual(module.configured_carrier(), 'zürich')

    def test_a_missing_or_malformed_setting_file_is_an_error(self):
        module = self.load('quote.py')
        (self.copy / 'config' / 'carrier.json').write_text('carrier = x', encoding='utf-8')
        with self.assertRaises(ValueError):
            module.configured_carrier()
        (self.copy / 'config' / 'carrier.json').unlink()
        with self.assertRaises(OSError):
            module.configured_carrier()
        (self.copy / 'rates' / 'rates.json').write_text('[', encoding='utf-8')
        with self.assertRaises(ValueError):
            module.load_rates()
        (self.copy / 'rates' / 'rates.json').unlink()
        with self.assertRaises(OSError):
            module.load_rates()

    def test_the_quote_is_not_implemented_yet(self):
        module = self.load('quote.py')
        for arguments in ((2,), (2, 'northline'), (0, None)):
            with self.subTest(arguments=arguments), self.assertRaises(NotImplementedError):
                module.quote(*arguments)
        with self.assertRaises(NotImplementedError):
            module.quote(weight_kg=2, carrier='swiftpost')


if __name__ == '__main__':
    unittest.main()
