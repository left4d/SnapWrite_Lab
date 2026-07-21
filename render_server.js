'use strict';

/** Resident MathJax SVG rendering service used by the Python renderer. */
const http = require('http');
const { mathjax } = require('mathjax-full/js/mathjax.js');
const { TeX } = require('mathjax-full/js/input/tex.js');
const { SVG } = require('mathjax-full/js/output/svg.js');
const { liteAdaptor } = require('mathjax-full/js/adaptors/liteAdaptor.js');
const { RegisterHTMLHandler } = require('mathjax-full/js/handlers/html.js');

const HOST = process.env.MATHJAX_HOST || '127.0.0.1';
const PORT = Number(process.env.MATHJAX_PORT || 3000);
const MAX_BODY_BYTES = Number(process.env.MATHJAX_MAX_BODY_BYTES || 1024 * 1024);

const adaptor = liteAdaptor();
RegisterHTMLHandler(adaptor);
const document = mathjax.document('', {
    InputJax: new TeX({ packages: { '[+]': ['base', 'ams'] } }),
    OutputJax: new SVG({ fontCache: 'none' }),
});

function send(res, status, contentType, body = '') {
    if (res.writableEnded) return;
    res.writeHead(status, {
        'Content-Type': `${contentType}; charset=utf-8`,
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type',
    });
    res.end(body);
}

function renderFormula(latex) {
    const node = document.convert(latex, { display: true });
    return adaptor.outerHTML(node);
}

const server = http.createServer((req, res) => {
    if (req.method === 'OPTIONS') {
        send(res, 204, 'text/plain');
        return;
    }
    if (req.method === 'GET') {
        send(res, 200, 'application/json', JSON.stringify({ status: 'ok' }));
        return;
    }
    if (req.method !== 'POST') {
        send(res, 405, 'text/plain', 'Method not allowed.');
        return;
    }

    const chunks = [];
    let received = 0;
    let rejected = false;

    req.on('data', (chunk) => {
        if (rejected) return;
        received += chunk.length;
        if (received > MAX_BODY_BYTES) {
            rejected = true;
            send(res, 413, 'text/plain', 'Request body too large.');
            return;
        }
        chunks.push(chunk);
    });

    req.on('end', () => {
        if (rejected || res.writableEnded) return;
        try {
            const latex = Buffer.concat(chunks).toString('utf8');
            if (!latex.trim()) {
                send(res, 400, 'text/plain', 'Formula is empty.');
                return;
            }
            send(res, 200, 'image/svg+xml', renderFormula(latex));
        } catch (error) {
            console.error('MathJax render error:', error);
            send(res, 500, 'text/plain', String(error));
        }
    });

    req.on('error', (error) => {
        console.error('HTTP request error:', error);
        send(res, 400, 'text/plain', String(error));
    });
});

server.on('error', (error) => {
    console.error('MathJax server error:', error);
    process.exitCode = 1;
});

server.listen(PORT, HOST, () => {
    console.log(`MathJax render service listening on http://${HOST}:${PORT}`);
});
