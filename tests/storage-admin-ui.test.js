'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dir = path.join(__dirname, '../public/storage-admin');
const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8');
const code = fs.readFileSync(path.join(dir, 'app.js'), 'utf8');

test('operation feedback is inside the operation card, before the buttons', () => {
    const card = html.match(/<section class="card"><h2>操作<\/h2>[\s\S]*?<\/section>/)[0];
    assert.ok(card.indexOf('id="message"') >= 0);
    assert.ok(card.indexOf('id="message"') < card.indexOf('id="eject"'));
    assert.ok(card.indexOf('id="message"') < card.indexOf('id="connect"'));
    assert.match(card, /role="status" aria-live="polite"/);
});

async function operation(outcome) {
    const elements = new Map();
    const getElementById = id => {
        if (!elements.has(id)) elements.set(id, { dataset: {} });
        return elements.get(id);
    };
    let finish;
    const action = new Promise((resolve, reject) => { finish = { resolve, reject }; });
    const status = {ok:true, connected:true, mounted:true, valid:true, ready:true,
        services:['photo-manager','photo-manager-scan'], can_eject:true, can_connect:false};
    const response = data => ({ status: 200, json: async () => data });
    const ctx = vm.createContext({
        document:{getElementById}, confirm:()=>true, setInterval:()=>{},
        fetch:async url=>url.endsWith('/status')?response(status):action
    });
    vm.runInContext(code,ctx);
    await new Promise(setImmediate);
    const running = getElementById('eject').onclick();
    const message = getElementById('message');
    assert.match(message.textContent,/HDDを抜かずに/);
    assert.equal(message.dataset.pending,'true');
    assert.equal(message.hidden,false);
    assert.equal(getElementById('eject').disabled,true);
    if (outcome instanceof Error) finish.reject(outcome);
    else {
        if(outcome.ok) Object.assign(status,{mounted:false,valid:false,ready:false,services:[],can_eject:false,can_connect:true});
        finish.resolve(response(outcome));
    }
    await running;
    return message;
}
test('eject shows successful broker result after completion', async () => {
    const message = await operation({ok:true,message:'アンマウント完了。HDDを安全に取り外せます。'});
    assert.match(message.textContent,/安全に取り外せます/);
    assert.equal(message.dataset.pending,'false');
    assert.equal(message.dataset.error,'false');
});
test('eject failure and network failure warn not to unplug', async () => {
    for(const outcome of [{ok:false,message:'mount error'},new Error('network error')]) {
        const message = await operation(outcome);
        assert.match(message.textContent,/HDDを抜かないでください/);
        assert.equal(message.dataset.error,'true');
        assert.equal(message.dataset.pending,'false');
    }
});
