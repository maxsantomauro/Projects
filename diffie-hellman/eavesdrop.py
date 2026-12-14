"""The eavesdropper. You write the three functions marked YOUR TASK.

The eavesdropper has everything that crossed the wire: g, p, and both public
values, but neither private key. Against a small p, its only move is to guess
private keys until one fits.

You write the search two ways and time both. How you search changes the cost
by a constant factor; the size of p changes it exponentially. The timing table
shows which of the two matters.

Read first: why finding x from g^x mod p is hard, and the plain search,
    https://en.wikipedia.org/wiki/Discrete_logarithm#Algorithms
"""

# Recover_secret uses shared_secret from dh.py for its last step.
import dh


def brute_force_pow(g, p, public):
    """The private key behind `public`, found by trying every exponent with pow.

    In plain steps:
        for each x from 0 up to p - 1:
            if g to the power x, modulo p, equals public: return x
        return None

    YOUR TASK.
    """
    # Try every possible private key in order: 0, 1, 2, 3, ...
    for x in range(p):
        # Do the full math from scratch for this guess. A match means x is the key.
        if pow(g, x, p) == public:
            return x
    # Tried every number and nothing matched.
    return None


def brute_force_running(g, p, public):
    """The same answer as brute_force_pow, without calling pow at all.

    In plain steps:
        value = 1, which is g to the power 0
        for each x from 0 up to p - 1:
            if value equals public: return x
            value = value times g, modulo p, which is now g to the power x + 1
        return None

    Each step costs one multiplication and one remainder.

    YOUR TASK.
    """
    # Start at g to the power 0, which is always 1.
    value = 1
    for x in range(p):
        # Value is g to the power x, mod p. Check if it matches.
        if value == public:
            return x
        # Multiply by g once to get the next power instead of redoing pow.
        # This is why this version is faster.
        value = (value * g) % p
    # Tried every number and nothing matched.
    return None


def recover_secret(g, p, alice_public, bob_public, search=brute_force_running):
    """The shared secret Alice and Bob agreed, from public values only.

    In plain steps:
        a = search for Alice's private key, using her public value
        compute the secret the way Alice would, from Bob's public value and a

    `search` is one of the two functions above. Your dh.py already has the
    second step.

    YOUR TASK.
    """
    # Guess Alice's private key from her public value.
    a = search(g, p, alice_public)
    # Act like Alice: Bob's public value plus her private key gives the secret.
    return dh.shared_secret(bob_public, p, a)