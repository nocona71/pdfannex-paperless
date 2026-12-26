import net from 'node:net';
import { randomBytes } from 'node:crypto';
import { spawn } from 'node:child_process';

const relay = [
  'import os, select, socket, sys',
  's = socket.create_connection(("127.0.0.1", 9222), timeout=10)',
  's.settimeout(None)',
  'while True:',
  '    ready, _, _ = select.select([0, s], [], [])',
  '    if 0 in ready:',
  '        data = os.read(0, 65536)',
  '        if not data: break',
  '        s.sendall(data)',
  '    if s in ready:',
  '        data = s.recv(65536)',
  '        if not data: break',
  '        sys.stdout.buffer.write(data)',
  '        sys.stdout.buffer.flush()',
].join('\n');

export async function connectDesktopBrowser({ compose, env, chromium }) {
  const connections = new Set();
  const authorization = `Bearer ${randomBytes(32).toString('hex')}`;
  const server = net.createServer((socket) => {
    let header = Buffer.alloc(0);
    socket.setTimeout(5000, () => socket.destroy());
    socket.on('error', (error) => console.error(`Desktop browser connection failed: ${error.message}`));
    const authenticate = (chunk) => {
      header = Buffer.concat([header, chunk]);
      const end = header.indexOf('\r\n\r\n');
      if (end < 0 && header.length <= 16384) return;
      const lines = end < 0 || end > 16384 ? [] : header.subarray(0, end).toString('latin1').split('\r\n');
      if (!lines.some((line) => line.toLowerCase().startsWith('authorization:')
          && line.slice(line.indexOf(':') + 1).trim() === authorization)) {
        socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
        return;
      }
      socket.removeListener('data', authenticate);
      socket.setTimeout(0);
      const child = spawn('docker', [...compose, 'exec', '-T', 'desktop', 'python3', '-u', '-c', relay], {
        env, stdio: ['pipe', 'pipe', 'pipe'],
      });
      connections.add(child);
      child.stderr.pipe(process.stderr);
      child.once('error', (error) => socket.destroy(error));
      child.once('close', () => { connections.delete(child); socket.destroy(); });
      socket.once('close', () => child.kill());
      child.stdin.on('error', () => socket.destroy());
      child.stdin.write(header);
      socket.pipe(child.stdin);
      child.stdout.pipe(socket);
    };
    socket.on('data', authenticate);
  });
  await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', resolve);
  });
  const port = server.address().port;
  const stop = async () => {
    for (const child of connections) child.kill();
    await new Promise((resolve) => server.close(resolve));
  };
  try {
    const response = await fetch(`http://127.0.0.1:${port}/json/version`, { headers: { authorization } });
    if (!response.ok) throw new Error(`Desktop Chromium debugging endpoint returned ${response.status}`);
    const version = await response.json();
    const url = new URL(version.webSocketDebuggerUrl);
    url.hostname = '127.0.0.1';
    url.port = String(port);
    const browser = await chromium.connectOverCDP(url.toString(), { headers: { authorization } });
    return { browser, stop };
  } catch (error) {
    await stop();
    throw error;
  }
}
