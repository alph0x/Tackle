"""Validation and derived values for a release configuration."""
import importlib.util
import json
from pathlib import Path

_spec = importlib.util.spec_from_file_location('identity_check', Path(__file__).with_name('identity_check.py'))
identity_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(identity_check)


def load(path, *, check_policy=True):
    """Read and validate a release configuration.

    The optional `identity_policy` shape is validated when present and `check_policy` is true. The phase runner
    passes false so that an invalid policy surfaces as an `indeterminate` identity fact in a recorded phase.
    """
    data = json.loads(Path(path).read_text())

    def obj(value, fields, where):
        if type(value) is not dict:
            raise ValueError(f'{where}: expected object')
        for key, check in fields.items():
            if key not in value:
                raise ValueError(f'{where}.{key}: missing required key')
            check(value[key], f'{where}.{key}')

    def scalar(kind):
        def check(value, where):
            if type(value) is not kind:
                raise ValueError(f'{where}: expected {kind.__name__}')
        return check

    string, integer = scalar(str), scalar(int)
    def sequence(item, length=None):
        def check(value, where):
            if type(value) is not list or (length is not None and len(value) != length):
                raise ValueError(f'{where}: expected list' + (f' of length {length}' if length else ''))
            for i, v in enumerate(value):
                item(v, f'{where}[{i}]')
        return check
    def nested(fields):
        return lambda value, where: obj(value, fields, where)
    runtime = nested({'path': string, 'version': sequence(integer, 3)})
    claim = nested({k: string for k in ('source', 'section', 'unit', 'kind', 'reason')})
    obj(data, {'schema': string, 'version': string, 'from_version': string, 'base': string,
               'branch': string, 'catalog_revision': sequence(integer, 2),
               'runtimes': nested({'py310': runtime, 'py314': runtime}), 'workspace': string,
               'initiative': string, 'changelog': nested({'path': string, 'sha256': string}),
               'record': nested({'path': string, 'sha256': string, 'destination': string}),
               'claims': sequence(claim), 'parts': sequence(string), 'install_count': integer,
               'expected_ledger_gate': string, 'expected_sweep': string,
               'gating_workspaces': sequence(string)}, 'config')
    if 'selected_workspaces' in data:
        sequence(string)(data['selected_workspaces'], 'config.selected_workspaces')
    if check_policy and 'identity_policy' in data:
        problem = identity_check.validate_policy(data['identity_policy'])
        if problem:
            raise ValueError(f'config.identity_policy: {problem}')
    for key, value in (
        ('workspace', data['workspace']),
        ('changelog.path', data['changelog']['path']),
        ('record.path', data['record']['path']),
        ('runtimes.py310.path', data['runtimes']['py310']['path']),
        ('runtimes.py314.path', data['runtimes']['py314']['path']),
    ):
        if not Path(value).is_absolute():
            raise ValueError(f'config.{key}: expected absolute path')
    if data['schema'] != 'tackle-release/1':
        raise ValueError('config.schema: expected tackle-release/1')
    valid = ['format', 'stamp', 'changelog', 'migrate', 'readme']
    if data['parts'] != [p for p in valid if p in data['parts']]:
        raise ValueError('config.parts: expected ordered subset of release parts')
    return data


def titles(config):
    v = config['version']
    return {'format': 'Format the unit dispositions file', 'stamp': f'Stamp Tackle {v}',
            'changelog': f'Record the Tackle {v} changes',
            'migrate': f'Target the migration catalog at Tackle {v}',
            'readme': f'Point the README at Tackle {v}'}


def runtime_ok(config, label, observed):
    return tuple(observed) == tuple(config['runtimes'][label]['version'])
