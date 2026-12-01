"""Owned local release processes and explicit candidate/runtime bindings."""
from pathlib import Path
import atexit,datetime,hashlib,importlib.util,json,os,shutil,signal,stat,subprocess,sys,tempfile,time

_receipt_spec=importlib.util.spec_from_file_location('git_status_receipt',Path(__file__).with_name('git_status_receipt.py'))
_receipt=importlib.util.module_from_spec(_receipt_spec);_receipt_spec.loader.exec_module(_receipt)

def absolute(args, names):
    def convert(value, name):
        if value is None:
            return None
        if isinstance(value, list):
            return [convert(item, name) for item in value]
        if not value:
            print('empty path argument: --' + name.replace('_', '-'), file=sys.stderr)
            raise SystemExit(2)
        return value if os.path.isabs(value) else os.path.abspath(value)
    for name in names:
        setattr(args, name, convert(getattr(args, name), name))

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require_candidate(root,candidate,*,clean=True,receipt=None):
    """Bind to the candidate HEAD and, unless clean is false, a clean worktree decided by one status query.

    A dirty tree raises ValueError('candidate worktree is not clean:' + the deciding output); when `receipt`
    names a directory, the raw output of that same query is written there as git-status.txt.
    """
    root=Path(root).resolve(strict=True)
    if subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()!=candidate:
        raise ValueError('candidate HEAD drift')
    if clean:
        tidy,raw,_=_receipt.status(root,receipt)
        if not tidy:
            raise ValueError('candidate worktree is not clean:\n'+_receipt.show(raw))
    return root

def probe(interpreter):
    selected=Path(interpreter).resolve(strict=True)
    output=subprocess.check_output([str(selected),'-I','-B','-c','import json,sys; print(json.dumps(list(sys.version_info[:3])))'],text=True,timeout=30)
    version=json.loads(output)
    return {'resolved':str(selected),'version':version,'binary_sha256':sha(selected)}

def runtime_path(records,links):
    """Bind the pinned interpreters from a temporary directory and record their identity as data.

    Writes records/runtime.json, links each name in a fresh directory under the temporary directory, removes
    that directory when the process ends and returns it. Refuses before any write when the temporary directory
    lies inside the records or their repository, or when runtime.json exists.
    """
    records=Path(os.path.realpath(records));temp=Path(os.path.realpath(tempfile.gettempdir()))
    repo=next((path for path in (records,*records.parents) if os.path.lexists(path/'.git')),None)
    if temp.is_relative_to(records) or (repo is not None and temp.is_relative_to(repo)):
        raise ValueError('temporary directory lies inside the records or their repository')
    target=records/'runtime.json'
    if os.path.lexists(target):raise ValueError('runtime identity already recorded')
    identities={name:probe(path) for name,path in links.items()}
    with target.open('x') as handle:handle.write(json.dumps({'links':identities},indent=2,sort_keys=True)+'\n')
    shim=Path(tempfile.mkdtemp(prefix='tackle-runtime-',dir=temp))
    atexit.register(shutil.rmtree,shim,ignore_errors=True)
    for name,identity in identities.items():(shim/name).symlink_to(identity['resolved'])
    return shim

def stop_group(child,grace):
    errors=[]
    def send(sig):
        try:
            if os.name=='posix':os.killpg(child.pid,sig)
            elif sig==signal.SIGTERM:child.terminate()
            else:child.kill()
        except ProcessLookupError:pass
        except OSError as error:errors.append(str(error))
    send(signal.SIGTERM)
    try:child.wait(timeout=grace)
    except subprocess.TimeoutExpired:pass
    # Always address the group: its parent may already have exited while a
    # descendant retains inherited streams or ignores TERM.
    send(signal.SIGKILL)
    try:child.wait(timeout=grace)
    except subprocess.TimeoutExpired:errors.append('owned parent not reaped within kill grace')
    return errors

def capture(name,argv,cwd,out,*,env=None,timeout=600,grace=2,silent=False):
    out=Path(out).resolve();out.mkdir(parents=True,exist_ok=True)
    stdout_path=out/(name+'.stdout');stderr_path=out/(name+'.stderr');meta=out/(name+'.json')
    if meta.exists() or stdout_path.exists() or stderr_path.exists():raise ValueError('capture destination already exists')
    record={'argv':[os.fsdecode(x) for x in argv],'cwd':str(Path(cwd).resolve()),'start':now(),'timeout_seconds':timeout,'timeout':False,'launch_error':None,'native_exit':None,'cleanup_errors':[]}
    child=None
    with stdout_path.open('xb') as stdout,stderr_path.open('xb') as stderr:
        try:
            child=subprocess.Popen(argv,cwd=cwd,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
            record['pid']=child.pid
            try:child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                record['timeout']=True;record['cleanup_errors']=stop_group(child,grace)
            record['native_exit']=child.returncode
        except OSError as error:record['launch_error']=str(error)
    record['finish']=now();record['stdout_sha256']=sha(stdout_path);record['stderr_sha256']=sha(stderr_path)
    record['exit']=124 if record['timeout'] else (127 if record['native_exit'] is None else record['native_exit'])
    record['signal']=-record['native_exit'] if record['native_exit'] is not None and record['native_exit']<0 else None
    record['complete']=not record['timeout'] and record['launch_error'] is None and record['native_exit'] is not None and not record['cleanup_errors']
    record['passed']=record['complete'] and record['native_exit']==0 and (not silent or stdout_path.stat().st_size==stderr_path.stat().st_size==0)
    meta.write_text(json.dumps(record,indent=2)+'\n');return record

def registry(record,version,interpreter,candidate):
    record=Path(record).resolve(strict=True);data=json.loads(record.read_text());actual=probe(interpreter)
    if tuple(actual['version'])!=tuple(version):raise ValueError('selected interpreter version mismatch')
    if data.get('interpreter_identity')!=actual:raise ValueError('registry executable identity mismatch')
    if not data.get('argv') or Path(data['argv'][0]).resolve()!=Path(actual['resolved']):raise ValueError('registry argv interpreter mismatch')
    if data.get('revision')!=candidate or data.get('revision_after')!=candidate:raise ValueError('registry candidate mismatch')
    if type(data.get('exit')) is not int or data['exit']!=0 or data.get('passed') is not True or data.get('complete') is not True or data.get('timeout') is not False:
        raise ValueError('failed or incomplete registry')
    legacy=False
    if 'results_ref' in data:raw=_package_results(record.parent,data['results_ref'])
    elif 'results' in data:
        legacy=True
        try:raw=Path(data['results']).resolve(strict=True).read_bytes()
        except (OSError,TypeError,ValueError):raise ValueError('registry legacy results path missing') from None
    else:raise ValueError('registry result reference missing')
    if hashlib.sha256(raw).hexdigest()!=data.get('results_sha256'):raise ValueError('registry result bytes drift')
    result=json.loads(raw)
    if result.get('passed') is not True or result.get('complete') is not True:raise ValueError('registry result is not complete and passing')
    summary={'record':str(record),'sha256':sha(record),'passed':True,'complete':True,'interpreter':actual,'candidate':candidate,'tests':result['tests']}
    if legacy:summary['results_form']='legacy-absolute'
    return summary

def _package_results(base,reference):
    """Bytes of the results copy a registry record names relative to its metadata directory.

    Every refusal is a fixed ValueError text that never carries the reference or a path.
    """
    if not isinstance(reference,str) or not reference or '\0' in reference:raise ValueError('registry results reference malformed')
    if os.path.isabs(reference):raise ValueError('registry results reference leaves the package')
    parts=reference.split('/')
    if '' in parts:raise ValueError('registry results reference malformed')
    depth=0;dotted=False
    for part in parts:
        if part=='..':
            dotted=True;depth-=1
            if depth<0:raise ValueError('registry results reference leaves the package')
        elif part!='.':depth+=1
    if dotted:raise ValueError('registry results reference malformed')
    base=Path(os.path.realpath(base));current=base
    for index,part in enumerate(parts):
        current=current/part
        try:state=os.lstat(current)
        except FileNotFoundError:raise ValueError('registry results copy missing') from None
        except OSError:raise ValueError('registry results reference malformed') from None
        if stat.S_ISLNK(state.st_mode):raise ValueError('registry results reference leaves the package')
        if index<len(parts)-1:
            if not stat.S_ISDIR(state.st_mode):raise ValueError('registry results reference malformed')
        elif not stat.S_ISREG(state.st_mode):raise ValueError('registry results reference malformed')
    if os.path.commonpath([base,os.path.realpath(current)])!=str(base):raise ValueError('registry results reference leaves the package')
    try:return current.read_bytes()
    except FileNotFoundError:raise ValueError('registry results copy missing') from None
    except OSError:raise ValueError('registry results reference malformed') from None
