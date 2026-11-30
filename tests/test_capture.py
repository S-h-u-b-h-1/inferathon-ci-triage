import json
import hashlib
import pytest
from citriage import github_capture as gc


def test_github_capture_verifies_run_sha_job_and_checksum(tmp_path, monkeypatch):
    sha = 'a' * 40
    log = b'FAILED tests/test_api.py::test_client - AssertionError\n'
    def fake_json(url, *, token):
        if '/runs/' in url:
            return {'head_sha':sha,'status':'completed','conclusion':'failure',
                    'html_url':'https://github.com/org/repo/actions/runs/10',
                    'name':'pytest','updated_at':'2026-11-30T12:00:00Z',
                    'run_attempt':1}
        return {'id':25,'run_id':10,'conclusion':'failure',
                'completed_at':'2026-11-30T12:00:00Z','name':'ubuntu',
                'html_url':'https://github.com/org/repo/actions/runs/10/job/25'}
    monkeypatch.setattr(gc, '_read_json', fake_json)
    monkeypatch.setattr(gc, '_read_url', lambda *a,**kw: log)
    receipt = gc.capture_job('org/repo',10,25,tmp_path/'incident',token='DO_NOT_PERSIST')
    assert receipt['run_head_sha']==sha
    assert receipt['checkout_sha'] is None
    assert receipt['checkout_sha_verified'] is False
    assert receipt['log_sha256']==hashlib.sha256(log).hexdigest()
    assert receipt['explicit_pytest_failures']==['tests/test_api.py::test_client']
    assert receipt['verification']['exact_checkout_test_replay'] is False
    assert (tmp_path/'incident'/'job.log').read_bytes()==log
    assert 'DO_NOT_PERSIST' not in (tmp_path/'incident'/'provenance.json').read_text()
    assert not list(tmp_path.glob('citriage-harvest-*'))


def test_github_capture_rejects_unmatched_job(tmp_path, monkeypatch):
    monkeypatch.setattr(gc, '_read_json', lambda url,**kw: {
        'head_sha':'a'*40,'status':'completed','id':24,'run_id':999,'conclusion':'failure',
        'completed_at':'2026-11-30T12:00:00Z'})
    with pytest.raises(ValueError, match='not from the selected'):
        gc.capture_job('org/repo',10,25,tmp_path/'incident')
    assert not (tmp_path/'incident').exists()


def test_github_capture_blocks_unsafe_repo_and_existing_output(tmp_path):
    with pytest.raises(ValueError, match='invalid GitHub'):
        gc.capture_job('../private',10,25,tmp_path/'incident')
    d = tmp_path/'incident'; d.mkdir()
    with pytest.raises((ValueError, FileExistsError)):
        gc.capture_job('org/repo',10,25,d)


def test_redirect_never_leaks_github_bearer_across_hosts():
    import urllib.request
    req = urllib.request.Request('https://api.github.com/repos/org/repo/actions/jobs/25/logs',
                                 headers={'Authorization': 'Bearer SECRET'})
    next_req = gc._SafeRedirect().redirect_request(
        req, None, 302, 'Found', {'Location':'https://pipelines.actions.githubusercontent.com/archive.log'},
        'https://pipelines.actions.githubusercontent.com/archive.log')
    assert next_req is not None
    assert not next_req.has_header('Authorization')
    assert 'SECRET' not in str(next_req.headers)


def test_redirect_refuses_plaintext_transport():
    import urllib.request
    req = urllib.request.Request('https://api.github.com/resource')
    with pytest.raises(ValueError, match='non-HTTPS'):
        gc._SafeRedirect().redirect_request(req, None, 302, 'Found', {}, 'http://example.com/log')
