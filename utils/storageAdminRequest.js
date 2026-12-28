'use strict';
const net = require('node:net');
const socketPath = process.env.HDD_CONTROL_SOCKET || '/run/photo-manager-hdd/control.sock';
function sameOriginAction(req, res, next) {
    try {
        const origin = new URL(req.get('origin'));
        if (!['http:', 'https:'].includes(origin.protocol) ||
            origin.host !== req.get('host') || req.get('x-photo-storage-action') !== '1' ||
            req.body?.confirm !== true) throw Error('Forbidden');
        next();
    } catch { res.status(403).json({ ok: false, message: '操作を許可できません。' }); }
}
function callBroker(action) {
    if (!['status', 'eject', 'connect'].includes(action)) return Promise.reject(Error('Invalid action'));
    return new Promise((resolve, reject) => {
        const socket = net.createConnection(socketPath);
        socket.setEncoding('utf8');
        let data = '', settled = false;
        const finish = (error, value) => {
            if (settled) return;
            settled = true; socket.destroy(); error ? reject(error) : resolve(value);
        };
        socket.setTimeout(action === 'status' ? 25000 : 650000);
        socket.on('connect', () => socket.write(action + '\n'));
        socket.on('data', chunk => {
            data += chunk.toString('utf8');
            if (data.length > 32768) return finish(Error('Invalid response'));
            if (data.includes('\n')) {
                try { finish(null, JSON.parse(data.slice(0, data.indexOf('\n')))); }
                catch (e) { finish(e); }
            }
        });
        socket.on('end', () => finish(Error('Incomplete response')));
        socket.on('timeout', () => finish(Error('Operation timed out')));
        socket.on('error', error => finish(error));
    });
}
module.exports = { sameOriginAction, callBroker };
