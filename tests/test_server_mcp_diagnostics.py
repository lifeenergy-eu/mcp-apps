#!/usr/bin/env python3
"""Diagnostic regressions: no raw exception/input data in logs; same denial paths."""
import ast
import importlib.util
import io
import json
import logging
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import secrets
from typing import Any

BASE=Path(__file__).resolve().parents[1]/'packages/universal_server_mcp'
RID='MIG-'+'a'*40
MARKER='NEVER_LOG_PRIVATE_INPUT'
def load(name):
    spec=importlib.util.spec_from_file_location(name,BASE/(name+'.py'))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

class DiagnosticsTest(unittest.TestCase):
    def setUp(self):
        self.admin=load('admin_executor')
        self.root=load('root_helper')
    def event(self, emit):
        args,kw=emit.call_args
        self.assertNotIn(MARKER,str(emit.call_args_list))
        return args[0],kw
    def test_validation(self):
        with patch.object(self.admin,'_emit') as emit:
            with self.assertRaises(self.admin.AdminError):
                self.admin.execute({'operation':'write_file','path':'/tmp/'+MARKER,'data_base64':MARKER+'$','request_id':RID})
            ev,kw=self.event(emit)
            self.assertEqual((ev,kw['reason'],kw['stage'],kw['request_id']),('executor_failure','INVALID_BASE64','WRITE_CONTENT',RID))
    def test_os_failure(self):
        with patch.object(self.admin.subprocess,'run',side_effect=FileNotFoundError(2,MARKER)) ,patch.object(self.admin,'_emit') as emit:
            with self.assertRaises(FileNotFoundError):
                self.admin.execute({'operation':'run','argv':[MARKER],'request_id':RID})
            _,kw=self.event(emit)
            self.assertEqual((kw['exception'],kw['errno'],kw['stage']),('FileNotFoundError',2,'RUN_SUBPROCESS'))
    def test_root_removal_still_denied(self):
        with patch.object(self.admin,'_emit') as emit:
            with self.assertRaises(self.admin.AdminError):
                self.admin.execute({'operation':'remove','path':'/','request_id':RID})
            self.assertEqual(self.event(emit)[1]['reason'],'ROOT_REMOVAL_DENIED')
    def test_timeout_limit_and_timeout(self):
        with patch.object(self.admin,'_emit') as emit,patch.object(self.admin.subprocess,'run') as run:
            self.assertEqual(self.admin.execute({'operation':'run','argv':['true'],'timeout_seconds':121,'request_id':RID})['code'],'TIMEOUT_MAX_120_SECONDS')
            run.assert_not_called()
            self.assertEqual(self.event(emit)[1]['stage'],'RUN_VALIDATE')
            run.side_effect=subprocess.TimeoutExpired(MARKER,1)
            self.assertEqual(self.admin.execute({'operation':'run','argv':[MARKER],'timeout_seconds':1,'request_id':RID})['code'],'TIMEOUT')
            self.assertEqual(self.event(emit)[1]['reason'],'TIMEOUT')
    def test_argument_limits(self):
        with patch.object(self.admin,'_emit') as emit,patch.object(self.admin.subprocess,'run') as run:
            for argv,code in ((['x']*65,'ARGV_TOO_MANY_ITEMS'),(['x'*4097],'ARGUMENT_TOO_LONG')):
                result=self.admin.execute({'operation':'run','argv':argv,'request_id':RID})
                self.assertEqual(result['code'],code)
                self.assertEqual(self.event(emit)[1]['stage'],'RUN_VALIDATE')
            run.assert_not_called()
            for argv in (['x']*64,['x'*4096]):
                run.return_value=SimpleNamespace(returncode=0,stdout=b'',stderr=b'')
                self.assertEqual(self.admin.execute({'operation':'run','argv':argv,'request_id':RID})['status'],'PASS')
            run.side_effect=OSError(7,MARKER)
            self.assertEqual(self.admin.execute({'operation':'run','argv':['x'],'request_id':RID})['code'],'OS_ARGUMENT_LIST_TOO_LONG')
            self.assertEqual(self.event(emit)[1]['errno'],7)
    def test_invalid_timeout(self):
        with patch.object(self.admin,'_emit') as emit:
            with self.assertRaises(self.admin.AdminError):
                self.admin.execute({'operation':'run','argv':['true'],'timeout_seconds':MARKER,'request_id':RID})
            self.assertEqual(self.event(emit)[1]['reason'],'INVALID_TIMEOUT')
    def test_nonzero(self):
        with patch.object(self.admin,'_emit') as emit,patch.object(self.admin.subprocess,'run',return_value=SimpleNamespace(returncode=7,stdout=b'',stderr=MARKER.encode())):
            self.assertEqual(self.admin.execute({'operation':'run','argv':['false'],'request_id':RID})['status'],'COMMAND_FAILED')
            self.assertEqual(self.event(emit)[1]['returncode'],7)
    def test_logging_failure_preserves_denial(self):
        with patch.object(self.admin,'_emit',side_effect=OSError(MARKER)):
            with self.assertRaises(self.admin.AdminError):
                self.admin.execute({'operation':'run','argv':[]})
    def test_root_profile_failure(self):
        with patch.object(self.root.os,'geteuid',return_value=0),patch.object(self.root,'PROFILE_PATH',Path('/nonexistent-profile-'+MARKER)),patch.object(self.root,'_emit') as emit,patch('sys.stdout',new_callable=io.StringIO) as out:
            self.assertEqual(self.root.main(),2)
            self.assertEqual(json.loads(out.getvalue()),{'status':'FAIL_CLOSED','code':'ROOT_REQUEST_REJECTED'})
            self.assertEqual(self.event(emit)[1]['stage'],'PROFILE_STAT')
    def test_untrusted_log_fields(self):
        m=self.admin._request_meta({'operation':MARKER,'request_id':MARKER+'a'*40})
        self.assertEqual(m,{'operation':'unknown','request_id':'unavailable'})
    def test_transport(self):
        tree=ast.parse((BASE/'server.py').read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='invoke')
        scope=dict(Any=Any,logging=logging,secrets=secrets,subprocess=subprocess,json=json,HELPER='/fixed/helper',PROFILE={'target_id':'TEST'})
        exec(compile(ast.Module(body=[node],type_ignores=[]),'server.py','exec'),scope)
        with patch.object(subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout='',stderr='sudo: a password is required '+MARKER)),self.assertLogs('universal-server-mcp',level='WARNING') as logs:
            result=scope['invoke']('run',argv=[MARKER])
            self.assertEqual(result['code'],'ROOT_HELPER_FAILURE')
            self.assertIn('SUDO_AUTH_REQUIRED',str(logs.output))
            self.assertIn(result['request_id'],str(logs.output))
            self.assertNotIn(MARKER,str(logs.output))
        with patch.object(subprocess,'run',return_value=SimpleNamespace(returncode=2,stdout='{"status":"FAIL_CLOSED","code":"ROOT_REQUEST_REJECTED"}',stderr='')),self.assertLogs('universal-server-mcp',level='WARNING'):
            result=scope['invoke']('run',argv=['true'])
            self.assertEqual(result['code'],'ROOT_REQUEST_REJECTED')
            self.assertIn('request_id',result)
        with patch.object(subprocess,'run') as run,self.assertLogs('universal-server-mcp',level='WARNING') as logs:
            result=scope['invoke']('run',argv=[MARKER*100000])
            self.assertEqual(result['code'],'REQUEST_TOO_LARGE')
            self.assertNotIn(MARKER,str(logs.output))
            run.assert_not_called()
        with patch.object(subprocess,'run',side_effect=subprocess.TimeoutExpired(MARKER,140)),self.assertLogs('universal-server-mcp',level='WARNING') as logs:
            result=scope['invoke']('run',argv=['true'])
            self.assertEqual(result['code'],'ROOT_HELPER_TIMEOUT')
            self.assertNotIn(MARKER,str(logs.output))
if __name__=='__main__': unittest.main()
