"""A WATA link opens only for the current click, not for a previous invoice."""
from pathlib import Path
import subprocess

APP = (Path(__file__).resolve().parents[1] / "src/webapp/static/app.js").read_text()
HTML = (Path(__file__).resolve().parents[1] / "src/webapp/static/index.html").read_text()


def test_wata_opens_once_per_successful_request_and_confirmation_is_server_side():
    part = APP[APP.index("function wataUrl("):APP.index("\nasync function buy(tokens)")]
    script = """
const assert = require('node:assert/strict');
const state = {screen:'tariffs'};
const tr = k => k;
const document = {addEventListener(){},removeEventListener(){}};
let check;
const setTimeout = callback => {check = callback; return 1;};
const clearTimeout = () => {};
let opened=[], posts=0, refreshes=0, credited=false, refused=false;
const tg = {openLink:url=>opened.push(url)};
const haptic=()=>{}, toast=()=>{}, hideToast=()=>{}, popup=()=>{}, renderTariffs=()=>{};
const refreshBoot=async()=>{refreshes++}, tokensWord=()=>'tokens';
const id='11111111-1111-4111-8111-111111111111', url='https://payment.wata.pro/pay-form/mock';
const api = async (route, options={}) => {
  if (options.method === 'POST') {
    posts++;
    if (refused) throw Object.assign(Error('Already open'), {status:409});
    return {order_id:id,url,tokens:23};
  }
  assert.equal(route, '/api/wata/orders/'+id);
  return {credited, final:credited};
};
"""
    script += part + """
;(async()=>{
  assert.equal(wataUrl('http://payment.wata.pro/pay-form/foo'),null);
  assert.equal(wataUrl('javascript:alert(1)'),null);
  assert.equal(wataUrl('https://user@payment.wata.pro/pay-form/foo'),null);
  await buyWata(23);
  assert.equal(posts,1);
  assert.deepEqual(opened,[url]);
  assert.equal(refreshes,0);
  await check();
  assert.equal(refreshes,0);
  assert.deepEqual(opened,[url]);
  credited=true;
  await check();
  assert.equal(refreshes,1);
  refused=true;
  await buyWata(23);
  assert.equal(posts,2);
  assert.deepEqual(opened,[url]);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    subprocess.run(["node", "-e", script], capture_output=True, check=True, text=True)


def test_direct_edit_still_works_and_tariffs_do_not_resume_old_orders():
    assert 'data-screen="edit"' in HTML and 'id="file-input"' in HTML
    assert 'id="wata-resume"' not in HTML and 'id="wata-resume-button"' not in HTML
    assert "cliply-wata-order:" not in APP
    assert "restoreWata" not in APP
