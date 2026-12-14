#!/usr/bin/env python3
"""Stage 2: point your dh.py and mitm.py at the class server. You write the two functions marked YOUR TASK.

    A   an honest handshake: agree a secret with the server and read its message.
    B   Ava and Ben talk through you: read what Ava sends Ben.

The connection and the message format are written for you, the way wire.py
was. PROTOCOL.md lists every message and every field, in order.

    python3 client.py OURTEAM        both challenges
    python3 client.py OURTEAM A      one of them
"""

import json
import socket
import sys

import dh          # yours, from Step 1
import mitm        # yours, from Step 3
import wire        # given: the toy cipher Alice and Bob used

# The class server. --server host:port uses a different one for one run.
SERVER = ("66.42.112.186", 8930)


def solve_a(conn, team):
    # Start Challenge A.
    conn.send({"msg": "hello", "challenge": "A", "team": team})

    # Read the group's numbers and the server's public value.
    params = conn.recv()
    g = int(params["g"])
    p = int(params["p"])

    server_message = conn.recv()
    server_public = int(server_message["public"])

    # Generate our key pair and send our public value.
    private = dh.generate_private(p)
    public = dh.public_from(g, p, private)
    conn.send({"msg": "public", "public": str(public)})

    # Calculate the shared secret and decrypt the message.
    secret = dh.shared_secret(server_public, p, private)
    encrypted = conn.recv()
    blob = bytes.fromhex(encrypted["blob"])

    return wire.decrypt(secret, blob)


def solve_b(conn, team):
    # Start Challenge B and create Mallory using the server's group.
    conn.send({"msg": "hello", "challenge": "B", "team": team})

    params = conn.recv()
    g = int(params["g"])
    p = int(params["p"])
    mallory = mitm.Mallory(g, p)

    # Handle two public values, followed by one encrypted message.
    for _ in range(3):
        incoming = conn.recv()
        kind = incoming["msg"]

        # Convert the JSON value into the type wire.py uses.
        if kind == "public":
            value = int(incoming["public"])
        elif kind == "text":
            value = bytes.fromhex(incoming["blob"])
        else:
            raise ServerError("Unexpected message: " + str(kind))

        message = wire.Message(
            kind=kind,
            sender=incoming["from"],
            receiver=incoming["to"],
            value=value,
        )

        # Mallory replaces public values or decrypts and re-encrypts text.
        forwarded = mallory.intercept(message)

        # Keep the sender and receiver unchanged.
        outgoing = {
            "msg": kind,
            "from": incoming["from"],
            "to": incoming["to"],
        }

        if kind == "public":
            outgoing["public"] = str(forwarded.value)
        else:
            outgoing["blob"] = forwarded.value.hex()

        conn.send(outgoing)

    # Confirm that Ben received exactly what Ava wrote.
    result = conn.recv()
    if result.get("msg") != "result" or result.get("ok") is not True:
        raise ServerError(result.get("detail", "Challenge B failed"))

    return mallory.read[-1][2]

# Everything below is given.

class ServerError(Exception):
    """The server refused something and said why."""


class Conn:
    """One connection, framed: a line of JSON out, a line of JSON in.

    TCP carries a stream of bytes with no message boundaries in it, so the two
    sides have to agree where one message ends. Here the rule is a newline, and
    socket.makefile turns the stream into something that can be read a line at
    a time.

        https://docs.python.org/3/library/socket.html
        https://docs.python.org/3/howto/sockets.html
    """

    def __init__(self, address, timeout=30):
        self.sock = socket.create_connection(address, timeout=timeout)
        self.stream = self.sock.makefile("rwb")

    def send(self, obj):
        """Send one dict as a line of JSON."""
        self.stream.write((json.dumps(obj) + "\n").encode())
        self.stream.flush()

    def recv(self):
        """The next line, as a dict. Raises ServerError if the server refused."""
        line = self.stream.readline()
        if not line:
            raise ServerError("the server closed the connection")
        obj = json.loads(line)
        if obj.get("msg") == "error":
            raise ServerError(obj.get("detail", "no reason given"))
        return obj

    def close(self):
        self.stream.close()
        self.sock.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def run(name, solve, address, team):
    print("== Challenge %s, team %s, server %s:%d ==" % (name, team, address[0], address[1]))
    try:
        with Conn(address) as conn:
            print("   recovered: %s" % solve(conn, team))
    except NotImplementedError as todo:
        print("   skipped: %s is not written yet" % todo)
    except ServerError as refused:
        print("   the server refused: %s" % refused)
    except OSError as broken:
        print("   could not talk to %s:%d (%s)." % (address[0], address[1], broken))
        print("   Is the address at the top of this file right, and is the server up?")
        print("   If the server is down, README.md, Stage 2, says what to do.")
    print()


USAGE = """usage: python3 client.py OURTEAM [A|B] [--server host:port]

  python3 client.py blue-3        both challenges
  python3 client.py blue-3 A      one of them"""


def main(argv):
    words = [a for a in argv[1:] if not a.startswith("--")]
    address = SERVER
    if "--server" in argv[1:-1]:
        host, _, port = argv[argv.index("--server") + 1].rpartition(":")
        address = (host, int(port))
        words = [w for w in words if w != "%s:%s" % (host, port)]
    if not words:
        print(USAGE)
        return 2

    team = words[0]
    which = words[1].upper() if len(words) > 1 else "AB"
    if "A" in which:
        run("A", solve_a, address, team)
    if "B" in which:
        run("B", solve_b, address, team)
    return 0


if __name__ == "__main__":
    # Use this team ID when no command-line arguments are provided.
    args = sys.argv if len(sys.argv) > 1 else [sys.argv[0], "group-1"]
    sys.exit(main(args))