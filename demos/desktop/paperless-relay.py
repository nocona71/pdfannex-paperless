"""Make Paperless-ngx available as localhost:8000, so the token does not cross a network in clear text."""
import socket
import threading


def pump(source, target):
    try:
        while data := source.recv(65536):
            target.sendall(data)
    except OSError:
        pass
    for end in (source, target):
        try:
            end.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


server = socket.create_server(("127.0.0.1", 8000))
while True:
    client, _ = server.accept()
    try:
        upstream = socket.create_connection(("paperless", 8000), 5)
    except OSError:
        client.close()
        continue
    for pair in ((client, upstream), (upstream, client)):
        threading.Thread(target=pump, args=pair, daemon=True).start()
